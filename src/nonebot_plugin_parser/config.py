from pathlib import Path

from nonebot import logger, require, get_driver, get_plugin_config
from apilmoji import ELK_SH_CDN, EmojiStyle
from pydantic import BaseModel
from bilibili_api.video import VideoCodecs, VideoQuality

from .constants import CommentSort, RenderType, PlatformEnum

require("nonebot_plugin_localstore")
import nonebot_plugin_localstore as _store

_cache_dir: Path = _store.get_plugin_cache_dir()
_config_dir: Path = _store.get_plugin_config_dir()
_data_dir: Path = _store.get_plugin_data_dir()


class Config(BaseModel):
    parser_bili_ck: str | None = None
    """bilibili cookies"""
    parser_ytb_ck: str | None = None
    """youtube cookies"""
    parser_xhs_ck: str | None = None
    """小红书 cookies"""
    parser_pixiv_ck: str | None = None
    """pixiv cookies(PHPSESSID 等), 用于解析 R18 作品"""
    parser_pixiv_refresh_token: str | None = None
    """pixiv refresh_token, 用于走 app API 解析 R18 作品(推荐)"""
    parser_pixiv_skip_r18: bool = True
    """是否屏蔽 R18 作品(不解析)"""
    parser_proxy: str | None = None
    """代理"""
    parser_instagram_ck: str | None = None
    """Instagram cookies(sessionid=xxx; ..., 浏览器导出), 用于解析需要登录的内容(快拍等)"""
    parser_instagram_proxy: str | None = None
    """Instagram 请求代理（可选，覆盖全局 proxy）"""
    parser_x_ck: str | None = None
    """X(Twitter) cookies(auth_token=xxx; ct0=xxx; ..., 浏览器导出), 用于 AI 翻译(Grok)等功能"""
    parser_need_upload: bool = False
    """是否需要上传音频文件"""
    parser_use_base64: bool = False
    """是否使用 base64 编码发送图片，音频，视频"""
    parser_max_size: int = 90
    """资源最大大小 默认 100 单位 MB"""
    parser_duration_maximum: int = 480
    """视频/音频最大时长"""
    parser_max_retries: int = 3
    """下载失败最大重试次数(每次重试会轮换备用下载线路, 支持断点续传)"""
    parser_max_comments: int = 5
    """评论区展示条数(0 为关闭评论区, 目前仅抖音支持)"""
    parser_max_comment_images: int = 6
    """评论区图片(含大表情)展示上限(0 为不展示, 只保留文字标注)"""
    parser_comment_sort: CommentSort = CommentSort.like
    """评论区排序: like=按点赞降序, hot=抖音自己的热门顺序"""
    parser_append_url: bool = False
    """是否在解析结果中附加原始URL"""
    parser_disabled_platforms: list[PlatformEnum] = []
    """禁止的解析器"""
    parser_bili_video_codes: list[VideoCodecs] = [
        VideoCodecs.AVC,
        VideoCodecs.AV1,
        VideoCodecs.HEV,
    ]
    """B站视频编码"""
    parser_bili_video_quality: VideoQuality = VideoQuality._1080P
    """B站视频分辨率"""
    parser_render_type: RenderType = RenderType.htmlrender
    """Renderer 类型"""
    parser_custom_font: str | None = None
    """自定义字体"""
    parser_custom_font_weight: int = 700
    """字体粗细程度"""
    parser_need_forward_contents: bool = True
    """是否需要转发媒体内容"""
    parser_emoji_cdn: str = ELK_SH_CDN
    """Pilmoji 表情 CDN"""
    parser_emoji_style: EmojiStyle = EmojiStyle.FACEBOOK
    """Pilmoji 表情样式"""
    parser_browser_path: str | None = None
    """浏览器(Chrome/Edge/Chromium)可执行文件路径, 留空则自动探测 (抖音图文/实况图解析需要)"""
    parser_headless: bool = True
    """浏览器是否使用无头模式"""
    parser_stats_enabled: bool = True
    """是否记录解析统计(每次解析记录一条, 存于插件数据目录的 parse_stats.db)"""
    parser_stats_max_days: int = 365
    """解析统计指令可查询的最大天数"""
    parser_stats_top_targets: int = 10
    """全局解析统计中展示的会话排行条数"""

    @property
    def nickname(self) -> str:
        """机器人昵称"""
        return _nickname

    @property
    def cache_dir(self) -> Path:
        """插件缓存目录"""
        return _cache_dir

    @property
    def config_dir(self) -> Path:
        """插件配置目录"""
        return _config_dir

    @property
    def data_dir(self) -> Path:
        """插件数据目录"""
        return _data_dir

    @property
    def max_size(self) -> int:
        """资源最大大小"""
        return self.parser_max_size

    @property
    def duration_maximum(self) -> int:
        """视频/音频最大时长"""
        return self.parser_duration_maximum

    @property
    def max_retries(self) -> int:
        """下载失败最大重试次数"""
        return max(self.parser_max_retries, 0)

    @property
    def max_comments(self) -> int:
        """评论区展示条数(0 为关闭)"""
        return max(self.parser_max_comments, 0)

    @property
    def max_comment_images(self) -> int:
        """评论区图片展示上限(0 为不展示)"""
        return max(self.parser_max_comment_images, 0)

    @property
    def comment_sort(self) -> CommentSort:
        """评论区排序 (配置写错时回退到点赞降序)"""
        try:
            return CommentSort(self.parser_comment_sort)
        except ValueError:
            return CommentSort.like

    @property
    def disabled_platforms(self) -> list[PlatformEnum]:
        """禁止的解析器"""
        return self.parser_disabled_platforms

    @property
    def bili_video_codes(self) -> list[VideoCodecs]:
        """B站视频编码"""
        return self.parser_bili_video_codes

    @property
    def bili_video_quality(self) -> VideoQuality:
        """B站视频分辨率"""
        return self.parser_bili_video_quality

    @property
    def render_type(self) -> RenderType:
        """Renderer 类型"""
        return self.parser_render_type

    @property
    def bili_ck(self) -> str | None:
        """bilibili cookies"""
        return self.parser_bili_ck

    @property
    def ytb_ck(self) -> str | None:
        """youtube cookies"""
        return self.parser_ytb_ck

    @property
    def xhs_ck(self) -> str | None:
        """小红书 cookies"""
        return self.parser_xhs_ck

    @property
    def pixiv_ck(self) -> str | None:
        """pixiv cookies"""
        return self.parser_pixiv_ck

    @property
    def pixiv_refresh_token(self) -> str | None:
        """pixiv refresh_token"""
        return self.parser_pixiv_refresh_token

    @property
    def pixiv_skip_r18(self) -> bool:
        """是否屏蔽 R18 作品"""
        return self.parser_pixiv_skip_r18

    @property
    def proxy(self) -> str | None:
        """代理"""
        return self.parser_proxy

    @property
    def instagram_ck(self) -> str | None:
        """Instagram cookies"""
        return self.parser_instagram_ck

    @property
    def instagram_proxy(self) -> str | None:
        """Instagram 请求代理（可选）"""
        return self.parser_instagram_proxy

    @property
    def x_ck(self) -> str | None:
        """X(Twitter) cookies"""
        return self.parser_x_ck

    @property
    def need_upload(self) -> bool:
        """是否需要上传音频文件"""
        return self.parser_need_upload

    @property
    def use_base64(self) -> bool:
        """是否使用 base64 编码发送图片，音频，视频"""
        return self.parser_use_base64

    @property
    def append_url(self) -> bool:
        """是否在解析结果中附加原始URL"""
        return self.parser_append_url

    @property
    def custom_font(self) -> Path | None:
        """自定义字体"""
        if self.parser_custom_font:
            font_path = self.config_dir / self.parser_custom_font
            if font_path.exists():
                return font_path

            # 尝试从旧路径迁移字体文件
            old_path = self.data_dir / self.parser_custom_font
            if old_path.exists():
                try:
                    old_path.rename(font_path)
                    logger.info(f"字体文件 {old_path} 成功迁移到 {font_path}")
                except OSError:
                    logger.error(f"字体文件迁移失败, 请手动将其移动到 {font_path}")
                    return old_path

                return font_path

    @property
    def custom_font_weight(self) -> int:
        """字体粗细程度"""
        return self.parser_custom_font_weight

    @property
    def need_forward_contents(self) -> bool:
        """是否需要转发媒体内容"""
        return self.parser_need_forward_contents

    @property
    def emoji_cdn(self) -> str:
        """Pilmoji 表情 CDN"""
        return self.parser_emoji_cdn

    @property
    def emoji_style(self) -> EmojiStyle:
        """Pilmoji 表情样式"""
        return self.parser_emoji_style

    @property
    def browser_path(self) -> str | None:
        """浏览器可执行文件路径"""
        return self.parser_browser_path

    @property
    def headless(self) -> bool:
        """浏览器是否使用无头模式"""
        return self.parser_headless

    @property
    def stats_enabled(self) -> bool:
        """是否记录解析统计"""
        return self.parser_stats_enabled

    @property
    def stats_max_days(self) -> int:
        """解析统计可查询的最大天数"""
        return max(self.parser_stats_max_days, 1)

    @property
    def stats_top_targets(self) -> int:
        """全局解析统计展示的会话排行条数"""
        return max(self.parser_stats_top_targets, 1)


pconfig: Config = get_plugin_config(Config)
"""插件配置"""
gconfig = get_driver().config
"""全局配置"""
_nickname: str = next(iter(gconfig.nickname), "nonebot-plugin-parser")
"""机器人昵称"""
