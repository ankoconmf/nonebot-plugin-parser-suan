"""解析统计

每次解析都会记一条事件(平台 / 会话 / 成功与否 / 时间), 存进插件数据目录下的
SQLite 库, 查询时按天、时段、平台、会话聚合。

用标准库 ``sqlite3`` + ``asyncio.to_thread`` 落盘: 不额外引入依赖, 单次写入
只有一次 insert, 开销可以忽略; 查询都是走索引的小范围聚合。
"""

import asyncio
import sqlite3
from contextlib import closing
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any

from nonebot import logger

from .config import pconfig

STATS_FILENAME = "parse_stats.db"
"""统计数据库文件名"""

BUCKET_SECONDS = 15 * 60
"""聚合桶宽度(15 分钟), 需要整除所有时区偏移"""

_SCHEMA = (
    "CREATE TABLE IF NOT EXISTS parse_events ("
    "id INTEGER PRIMARY KEY, "
    "ts INTEGER NOT NULL, "
    "platform TEXT NOT NULL, "
    "target TEXT NOT NULL, "
    "success INTEGER NOT NULL)",
    "CREATE INDEX IF NOT EXISTS idx_parse_events_ts "
    "ON parse_events (ts, platform, success, target)",
    "CREATE INDEX IF NOT EXISTS idx_parse_events_target "
    "ON parse_events (target, ts, platform, success)",
)
_INSERT = "INSERT INTO parse_events (ts, platform, target, success) VALUES (?, ?, ?, ?)"


@dataclass(frozen=True, slots=True)
class ParseRecord:
    """一次解析事件"""

    id: int
    time: datetime
    """解析时间, 带本地时区"""
    platform: str
    target: str
    """会话标识"""
    success: bool

    @property
    def timestamp(self) -> int:
        return int(self.time.timestamp())


@dataclass(slots=True)
class StatsCount:
    """成功 / 失败次数"""

    success: int = 0
    failure: int = 0

    @property
    def total(self) -> int:
        return self.success + self.failure

    def add(self, success: int, failure: int) -> None:
        self.success += success
        self.failure += failure


@dataclass(slots=True)
class ParseStatsSummary:
    """统计查询结果

    - ``platforms`` / ``targets`` 按总次数降序
    - ``daily`` 按日期升序, 包含区间内没有记录的日期
    - ``hourly`` 为 0-23 时的分布, 包含没有记录的小时
    """

    days: int
    since: date
    until: date
    target: str | None
    total: StatsCount = field(default_factory=StatsCount)
    platforms: dict[str, StatsCount] = field(default_factory=dict)
    targets: dict[str, StatsCount] = field(default_factory=dict)
    daily: dict[date, StatsCount] = field(default_factory=dict)
    hourly: dict[int, StatsCount] = field(
        default_factory=lambda: {hour: StatsCount() for hour in range(24)}
    )

    @property
    def success_rate(self) -> float | None:
        """成功率(0-100), 无记录时为 None"""
        if not self.total.total:
            return None
        return round(self.total.success * 100 / self.total.total, 1)


def _sorted_counts(counts: dict[str, StatsCount]) -> dict[str, StatsCount]:
    return dict(sorted(counts.items(), key=lambda item: (-item[1].total, item[0])))


def _to_counts(rows: list[tuple[Any, ...]]) -> dict[str, StatsCount]:
    return _sorted_counts(
        {str(key): StatsCount(success, total - success) for key, success, total in rows}
    )


def _where(
    since: datetime | None,
    until: datetime | None,
    target: str | None,
    platform: str | None = None,
) -> tuple[str, list[int | str]]:
    clauses: list[str] = []
    params: list[int | str] = []
    if target is not None:
        clauses.append("target = ?")
        params.append(target)
    if since is not None:
        clauses.append("ts >= ?")
        params.append(int(since.timestamp()))
    if until is not None:
        clauses.append("ts < ?")
        params.append(int(until.timestamp()))
    if platform is not None:
        clauses.append("platform = ?")
        params.append(platform)
    return (f" WHERE {' AND '.join(clauses)}" if clauses else ""), params


class ParseStats:
    """解析统计"""

    def __init__(self, path: Path | None = None) -> None:
        self._path = path
        self._lock: asyncio.Lock | None = None
        self._lock_loop: asyncio.AbstractEventLoop | None = None

    @property
    def db_path(self) -> Path:
        return self._path or pconfig.data_dir / STATS_FILENAME

    def _get_lock(self) -> asyncio.Lock:
        # asyncio.Lock 绑定首次使用的事件循环; 独立运行/重载时循环可能变化
        loop = asyncio.get_running_loop()
        if self._lock is None or self._lock_loop is not loop:
            self._lock = asyncio.Lock()
            self._lock_loop = loop
        return self._lock

    # ---------------------------------------------------------------- 写入

    def _record_sync(self, row: tuple[int, str, str, int]) -> None:
        path = self.db_path
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path, timeout=10)) as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute("PRAGMA synchronous=NORMAL")
            for statement in _SCHEMA:
                connection.execute(statement)
            connection.execute(_INSERT, row)
            connection.commit()

    async def record(
        self,
        platform: str,
        target: str = "",
        *,
        success: bool,
        at: datetime | None = None,
    ) -> None:
        """记录一次解析

        :param platform: 平台名(``PlatformEnum`` 的值)
        :param target: 会话标识, 空字符串表示不归属任何会话
        :param success: 解析是否成功(渲染/发送失败不计入)
        :param at: 解析时间, 默认当前时间; 无时区的时间视为本地时间
        """
        if not pconfig.stats_enabled:
            return

        timestamp = int((at or datetime.now()).timestamp())
        row = (timestamp, str(platform), target, int(success))
        try:
            async with self._get_lock():
                await asyncio.to_thread(self._record_sync, row)
        except Exception as e:
            logger.opt(exception=True).warning(f"记录解析统计失败: {e!r}")

    # ---------------------------------------------------------------- 查询

    def _records_sync(
        self,
        since: datetime | None,
        until: datetime | None,
        target: str | None,
        platform: str | None,
        limit: int | None,
    ) -> list[tuple[int, int, str, str, int]]:
        where, params = _where(since, until, target, platform)
        sql = (
            "SELECT id, ts, platform, target, success FROM parse_events"
            f"{where} ORDER BY ts, id"
        )
        if limit is not None:
            sql += " LIMIT ?"
            params.append(limit)
        with closing(sqlite3.connect(self.db_path, timeout=10)) as connection:
            return connection.execute(sql, params).fetchall()

    async def records(
        self,
        since: datetime | None = None,
        until: datetime | None = None,
        *,
        target: str | None = None,
        platform: str | None = None,
        limit: int | None = None,
    ) -> list[ParseRecord]:
        """按时间升序返回 ``[since, until)`` 内的原始解析记录"""
        if not self.db_path.exists():
            return []
        rows = await asyncio.to_thread(
            self._records_sync, since, until, target, platform, limit
        )
        return [
            ParseRecord(
                id=row_id,
                time=datetime.fromtimestamp(ts).astimezone(),
                platform=row_platform,
                target=row_target,
                success=bool(success),
            )
            for row_id, ts, row_platform, row_target, success in rows
        ]

    def _query_sync(
        self,
        where: str,
        params: list[int | str],
    ) -> tuple[list[tuple[Any, ...]], list[tuple[Any, ...]], list[tuple[Any, ...]]]:
        tail = f" FROM parse_events{where} GROUP BY 1"
        aggregate = "SUM(success), COUNT(*)"
        with closing(sqlite3.connect(self.db_path, timeout=10)) as connection:
            buckets = connection.execute(
                f"SELECT ts / {BUCKET_SECONDS}, {aggregate}{tail}", params
            ).fetchall()
            platforms = connection.execute(
                f"SELECT platform, {aggregate}{tail}", params
            ).fetchall()
            targets = connection.execute(
                f"SELECT target, {aggregate}{tail}", params
            ).fetchall()
        return buckets, platforms, targets

    async def query(self, days: int = 7, target: str | None = None) -> ParseStatsSummary:
        """查询最近 ``days`` 天(含今天)的统计; ``target`` 为空时统计全部会话"""
        if days < 1:
            raise ValueError("统计天数必须大于 0")

        until = date.today()
        since = until - timedelta(days=days - 1)
        summary = ParseStatsSummary(
            days=days,
            since=since,
            until=until,
            target=target,
            daily={since + timedelta(days=i): StatsCount() for i in range(days)},
        )
        if not self.db_path.exists():
            return summary

        where, params = _where(
            datetime.combine(since, time.min),
            datetime.combine(until + timedelta(days=1), time.min),
            target,
        )
        buckets, platforms, targets = await asyncio.to_thread(
            self._query_sync, where, params
        )

        for bucket, success, total in buckets:
            moment = datetime.fromtimestamp(bucket * BUCKET_SECONDS)
            failure = total - success
            summary.total.add(success, failure)
            summary.hourly[moment.hour].add(success, failure)
            if (count := summary.daily.get(moment.date())) is not None:
                count.add(success, failure)

        summary.platforms = _to_counts(platforms)
        if target is None:
            # target 为空时, 不作为会话参与排行
            summary.targets = _to_counts([row for row in targets if row[0]])
        elif summary.total.total:
            summary.targets = {
                target: StatsCount(summary.total.success, summary.total.failure)
            }
        return summary

    def _prune_sync(self, before: int) -> int:
        path = self.db_path
        with closing(sqlite3.connect(path, timeout=10)) as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            for statement in _SCHEMA:
                connection.execute(statement)
            cursor = connection.execute(
                "DELETE FROM parse_events WHERE ts < ?", (before,)
            )
            connection.commit()
            return cursor.rowcount

    async def prune(self, days: int) -> int:
        """删除 ``days`` 天前的记录, 返回删除条数"""
        if days < 1:
            raise ValueError("保留天数必须大于 0")
        if not self.db_path.exists():
            return 0
        cutoff = int((datetime.now() - timedelta(days=days)).timestamp())
        try:
            return await asyncio.to_thread(self._prune_sync, cutoff)
        except Exception as e:
            logger.opt(exception=True).warning(f"清理过期解析统计失败: {e!r}")
            return 0


STATS = ParseStats()
"""全局解析统计实例"""


async def query_stats(days: int = 7, target: str | None = None) -> ParseStatsSummary:
    """查询解析统计"""
    return await STATS.query(days, target)


async def query_records(
    since: datetime | None = None,
    until: datetime | None = None,
    *,
    target: str | None = None,
    platform: str | None = None,
    limit: int | None = None,
) -> list[ParseRecord]:
    """查询原始解析记录"""
    return await STATS.records(
        since, until, target=target, platform=platform, limit=limit
    )


def platform_names() -> dict[str, str]:
    """平台名 -> 平台显示名"""
    from .parsers import BaseParser

    return {
        str(parser_cls.platform.name): parser_cls.platform.display_name
        for parser_cls in BaseParser.get_all_subclass()
    }
