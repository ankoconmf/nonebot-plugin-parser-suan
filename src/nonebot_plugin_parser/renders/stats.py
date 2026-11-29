"""解析统计图渲染

把 :class:`~nonebot_plugin_parser.stats.ParseStatsSummary` 转成模板数据, 交给
``nonebot_plugin_htmlrender`` 截图成图片; 没有安装 htmlrender 时退回纯文本。
"""

from collections.abc import Mapping
from datetime import datetime, timedelta, timezone
from math import ceil
from pathlib import Path
from typing import Any, Literal

from nonebot import get_driver

from ..config import pconfig
from ..stats import ParseStatsSummary, StatsCount
from . import resources

TEMPLATES_DIR = Path(__file__).parent / "templates"
"""模板目录"""

STATS_TEMPLATE = "stats.html.jinja2"
"""统计图模板名"""

MAX_CHART_BARS = 31
"""趋势图最多柱子数, 超过则按天合并"""
MAX_PLATFORM_ROWS = 12
"""平台排行最多展示条数"""

CHINA_TIMEZONE = timezone(timedelta(hours=8))

HTML_ESCAPES = str.maketrans({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"})


def _escape(value: str) -> str:
    return value.translate(HTML_ESCAPES)


def get_auto_theme(hour: int | None = None) -> str:
    """北京时间 19:00-06:59 使用夜间主题"""
    current_hour = datetime.now(CHINA_TIMEZONE).hour if hour is None else hour
    return "dark" if current_hour >= 19 or current_hour < 7 else "light"


def get_footer_brand() -> str:
    """页脚署名: 取 NoneBot 配置的 NICKNAME 第一个昵称拼接 '<昵称>解析'"""
    try:
        nicknames = get_driver().config.nickname
    except Exception:
        return "解析"
    nickname = next((n.strip() for n in nicknames if n and n.strip()), "")
    return f"{nickname}解析" if nickname else "解析"


def _percent(value: int, maximum: int) -> float:
    return round(value * 100 / maximum, 2) if maximum else 0.0


def _rate(count: StatsCount) -> float | None:
    """成功率(0-100), 无记录时为 None"""
    return round(count.success * 100 / count.total, 1) if count.total else None


def _rate_level(rate: float | None) -> str:
    """成功率分档, 模板据此上色"""
    if rate is None:
        return "none"
    if rate >= 99:
        return "high"
    if rate >= 90:
        return "mid"
    return "low"


def _count(count: StatsCount, peak: int = 0) -> dict[str, Any]:
    rate = _rate(count)
    return {
        "total": count.total,
        "success": count.success,
        "failure": count.failure,
        "rate": rate,
        "rate_level": _rate_level(rate),
        "total_pct": _percent(count.total, peak),
        "success_pct": _percent(count.success, peak),
        "failure_pct": _percent(count.failure, peak),
    }


def _bucket_label(start: Any, end: Any, *, first: bool) -> str:
    """柱状图轴标签; 统一用 MM-DD, 避免和柱子上方的次数混淆"""
    return start.strftime("%m-%d")


def _chart(summary: ParseStatsSummary) -> dict[str, Any]:
    """把每日数据合并为不超过 MAX_CHART_BARS 根柱子"""
    days = list(summary.daily.items())
    if not days:
        return {"unit": "每日", "bucket_days": 1, "bars": [], "peak": 0}

    size = max(1, ceil(len(days) / MAX_CHART_BARS))
    buckets: list[tuple[Any, Any, StatsCount]] = []
    for index in range(0, len(days), size):
        chunk = days[index : index + size]
        count = StatsCount()
        for _, item in chunk:
            count.add(item.success, item.failure)
        buckets.append((chunk[0][0], chunk[-1][0], count))

    peak = max((count.total for *_, count in buckets), default=0)
    label_every = max(1, ceil(len(buckets) / 8))
    return {
        "unit": "每日" if size == 1 else f"每柱 {size} 天",
        "bucket_days": size,
        "peak": peak,
        "bars": [
            {
                "start": start.isoformat(),
                "end": end.isoformat(),
                "label": _bucket_label(start, end, first=index == 0)
                if index % label_every == 0
                else "",
                **_count(count, peak),
            }
            for index, (start, end, count) in enumerate(buckets)
        ],
    }


def _hourly(summary: ParseStatsSummary) -> list[dict[str, Any]]:
    peak = max((count.total for count in summary.hourly.values()), default=0)
    return [
        {"hour": hour, "label": f"{hour}", **_count(count, peak)}
        for hour, count in sorted(summary.hourly.items())
    ]


def _ranking(
    counts: Mapping[str, StatsCount],
    names: Mapping[str, str],
    limit: int,
    *,
    logos: bool = False,
) -> list[dict[str, Any]]:
    items: list[tuple[str | None, str, StatsCount]] = [
        (key, names.get(key, key) or "(未知)", count)
        for key, count in list(counts.items())[:limit]
    ]
    if rest := list(counts.values())[limit:]:
        other = StatsCount()
        for count in rest:
            other.add(count.success, count.failure)
        items.append((None, f"其他 {len(rest)} 项", other))

    peak = max((count.total for *_, count in items), default=0)
    rows: list[dict[str, Any]] = []
    for key, name, count in items:
        logo = None
        if logos and key:
            logo_path = resources.find_platform_logo(key)
            logo = logo_path.as_uri() if logo_path is not None else None
        rows.append(
            {"id": key, "name": _escape(name), "logo": logo, **_count(count, peak)}
        )
    return rows


def build_stats_data(
    summary: ParseStatsSummary,
    *,
    platform_names: Mapping[str, str] | None = None,
    theme: str | None = None,
    scope_label: str | None = None,
) -> dict[str, Any]:
    """生成统计图模板数据"""
    names = platform_names or {}
    peak_day, peak = max(
        summary.daily.items(),
        key=lambda item: item[1].total,
        default=(None, StatsCount()),
    )
    is_global = summary.target is None
    font = pconfig.custom_font or resources.DEFAULT_FONT_PATH
    return {
        "font": font.as_uri() if font.exists() else None,
        "theme": theme or get_auto_theme(),
        "font_weight": pconfig.custom_font_weight,
        "footer_brand": get_footer_brand(),
        "stats": {
            "title": "解析统计",
            "days": summary.days,
            "since": summary.since.isoformat(),
            "until": summary.until.isoformat(),
            "scope": {
                "global": is_global,
                "label": "全部会话" if is_global else "当前会话",
                "target": _escape(scope_label)
                if scope_label
                else (_escape(summary.target) if summary.target else ""),
            },
            "empty": summary.total.total == 0,
            "total": _count(summary.total),
            "average": round(summary.total.total / summary.days, 1),
            "peak": {
                "date": peak_day.isoformat(),
                "total": peak.total,
            }
            if peak_day is not None and peak.total
            else None,
            "chart": _chart(summary),
            "hourly": _hourly(summary),
            "platforms": _ranking(
                summary.platforms, names, MAX_PLATFORM_ROWS, logos=True
            ),
            "targets": _ranking(summary.targets, {}, pconfig.stats_top_targets)
            if is_global
            else [],
        },
    }


def build_stats_text(
    summary: ParseStatsSummary,
    *,
    platform_names: Mapping[str, str] | None = None,
) -> str:
    """纯文本统计(未安装 htmlrender 时的兜底)"""
    names = platform_names or {}
    scope = "全部会话" if summary.target is None else "当前会话"
    lines = [
        f"解析统计 · 最近 {summary.days} 天({summary.since} ~ {summary.until}, {scope})",
        f"总计 {summary.total.total} 次 | 成功 {summary.total.success} | 失败 {summary.total.failure}"
        + (
            f" | 成功率 {summary.success_rate}%"
            if summary.success_rate is not None
            else ""
        ),
        f"日均 {round(summary.total.total / summary.days, 1)} 次",
    ]

    if summary.total.total == 0:
        lines.append("暂无解析记录")
        return "\n".join(lines)

    if (peak := max(summary.daily.items(), key=lambda item: item[1].total)) and peak[1].total:
        lines.append(f"最高单日 {peak[0]} {peak[1].total} 次")

    if summary.platforms:
        lines.append("平台排行:")
        for index, (name, count) in enumerate(
            list(summary.platforms.items())[:MAX_PLATFORM_ROWS], start=1
        ):
            display = names.get(name, name)
            rate = f"{_rate(count)}%" if count.total else "-"
            lines.append(f"  {index}. {display} {count.total} 次(成功率 {rate})")

    if summary.targets:
        lines.append("会话排行:")
        for index, (target, count) in enumerate(
            list(summary.targets.items())[: pconfig.stats_top_targets], start=1
        ):
            lines.append(f"  {index}. {target} {count.total} 次")

    busiest = max(summary.hourly.items(), key=lambda item: item[1].total)
    if busiest[1].total:
        lines.append(f"最活跃时段 {busiest[0]}:00 - {busiest[0]}:59")
    return "\n".join(lines)


async def render_stats_image(
    summary: ParseStatsSummary,
    *,
    platform_names: Mapping[str, str] | None = None,
    theme: str | None = None,
    scope_label: str | None = None,
) -> bytes:
    """把统计结果渲染成图片(需要 ``nonebot_plugin_htmlrender``)"""
    from nonebot import require

    require("nonebot_plugin_htmlrender")
    from nonebot_plugin_htmlrender import get_new_page, template_to_html

    data = build_stats_data(
        summary,
        platform_names=platform_names,
        theme=theme,
        scope_label=scope_label,
    )
    html = await template_to_html(str(TEMPLATES_DIR), STATS_TEMPLATE, **data)
    async with get_new_page(2, viewport={"width": 760, "height": 120}) as page:
        await page.goto(f"file://{TEMPLATES_DIR}")
        await page.set_content(html, wait_until="networkidle")
        return await page.screenshot(
            full_page=True,
            type="png",
            omit_background=True,
        )


async def render_stats(
    summary: ParseStatsSummary,
    *,
    platform_names: Mapping[str, str] | None = None,
    scope_label: str | None = None,
) -> tuple[Literal["image", "text"], bytes | str]:
    """优先出图, 渲染失败或缺依赖时退回文本"""
    from ..utils import is_module_available

    if is_module_available("nonebot_plugin_htmlrender"):
        try:
            image = await render_stats_image(
                summary, platform_names=platform_names, scope_label=scope_label
            )
            return "image", image
        except Exception as e:
            from nonebot import logger

            logger.opt(exception=True).warning(f"解析统计图渲染失败, 退回文本: {e!r}")
    return "text", build_stats_text(summary, platform_names=platform_names)
