"""Collector Registry"""
from __future__ import annotations
import os, logging
from .base import BaseCollector
from .github import GitHubTrendingCollector
from .weibo import WeiboCollector
from .jike import JikeCollector
from .twitter import TwitterCollector
from .producthunt import ProducthuntCollector
from .bilibili import BilibiliCollector
from .xiaohongshu import XiaohongshuCollector
from .hackernews import HackerNewsCollector
from .devto import DevToCollector
from .aibase import AibaseCollector
from .baidu_scholar import BaiduScholarCollector
from .zhihu import ZhihuCollector
log = logging.getLogger("collectors")

_REGISTRY = {}
_FACTORIES = {}

def register(slug):
    def deco(f):
        if slug in _FACTORIES: raise ValueError(f"dup: {slug}")
        _FACTORIES[slug] = f
        return f
    return deco

def get(slug):
    if slug not in _REGISTRY:
        f = _FACTORIES.get(slug)
        if f:
            try: _REGISTRY[slug] = f()
            except Exception as e: log.error(f"实例化 {slug} 失败: {e}")
    return _REGISTRY.get(slug)

def all_collectors():
    return [c for s in _FACTORIES for c in [get(s)] if c]

def slugs():
    return list(_FACTORIES.keys())

register("github")(lambda: GitHubTrendingCollector())
register("weibo")(lambda: WeiboCollector())
register("jike")(lambda: JikeCollector())
register("twitter")(lambda: TwitterCollector())
register("producthunt")(lambda: ProducthuntCollector())
register("bilibili")(lambda: BilibiliCollector())
register("xiaohongshu")(lambda: XiaohongshuCollector())
register("hackernews")(lambda: HackerNewsCollector())
register("devto")(lambda: DevToCollector())
register("aibase")(lambda: AibaseCollector())
register("baidus")(lambda: BaiduScholarCollector())
register("zhihu")(lambda: ZhihuCollector())

def load_enabled_from_env():
    disabled = {d.strip() for d in (os.getenv("COLLECTOR_DISABLED") or "").split(",") if d.strip()}
    for s in _FACTORIES:
        c = get(s)
        if c and s in disabled:
            c.enabled = False
            log.info(f"{s} 被禁用")
