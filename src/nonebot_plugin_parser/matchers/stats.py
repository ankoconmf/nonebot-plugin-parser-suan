"""解析统计指令

- ``解析统计 [天数]``: 查看当前会话的解析统计
- ``全局解析统计 [天数]``: 查看全部会话的解析统计与会话排行(仅超级用户)

两个指令都不需要 @机器人, 直接发指令即可 (权限校验仍然生效)。
"""

from nonebot import on_command
from nonebot.adapters import Message
from nonebot.matcher import Matcher
from nonebot.params import CommandArg
from nonebot.permission import SUPERUSER
from nonebot_plugin_uninfo import ADMIN, Session, UniSession

from ..helper import UniHelper, UniMessage
from ..config import pconfig
from ..stats import platform_names, query_stats
from ..renders.stats import render_stats
from .filter import get_group_key

DEFAULT_STATS_DAYS = 7
"""不填天数时默认统计最近 7 天"""


async def send_stats(
    matcher: Matcher,
    days_text: str,
    target: str | None,
    scope_label: str | None = None,
) -> None:
    """查询并发送统计

    :param target: 会话标识; 为 None 时统计全部会话
    :param scope_label: 会话展示名, 只影响图片上的文字
    """
    if not pconfig.stats_enabled:
        await matcher.finish("解析统计已在配置中关闭")

    max_days = pconfig.stats_max_days
    days = DEFAULT_STATS_DAYS
    if text := days_text.strip():
        if not text.isdigit():
            await matcher.finish(f"用法: 解析统计 [天数], 天数需为 1-{max_days} 的整数")
        days = int(text)

    if not 1 <= days <= max_days:
        await matcher.finish(f"天数需在 1-{max_days} 之间")

    summary = await query_stats(days, target)
    kind, payload = await render_stats(
        summary, platform_names=platform_names(), scope_label=scope_label
    )
    if kind == "image":
        assert isinstance(payload, bytes)
        await UniMessage(UniHelper.img_seg(payload)).send(reply_to=True)
    else:
        await UniMessage(str(payload)).send(reply_to=True)


def session_label(session: Session) -> str:
    """会话展示名: 群聊显示群号, 私聊显示用户号"""
    if session.scene.is_private:
        return f"私聊 {session.user.id}"
    return f"群 {session.scene.id}"


@on_command(
    "解析统计",
    permission=SUPERUSER | ADMIN(),
    priority=3,
    block=True,
).handle()
async def _(
    matcher: Matcher,
    session: Session | None = UniSession(),
    args: Message = CommandArg(),
):
    """查看当前会话的解析统计(不需要 @机器人)"""
    if session is None:
        await matcher.finish("无法获取当前会话信息, 请稍后再试")
    await send_stats(
        matcher,
        args.extract_plain_text(),
        get_group_key(session),
        session_label(session),
    )


@on_command(
    "全局解析统计",
    permission=SUPERUSER,
    priority=3,
    block=True,
).handle()
async def _(
    matcher: Matcher,
    args: Message = CommandArg(),
):
    """查看全部会话的解析统计与会话排行(不需要 @机器人)"""
    await send_stats(matcher, args.extract_plain_text(), None)
