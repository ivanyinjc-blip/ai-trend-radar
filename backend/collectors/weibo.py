"""微博热搜 + 36kr/toutiao 真实数据(OpenCLI 公共策略)"""
from __future__ import annotations
import os, subprocess, json, logging
from .base import BaseCollector, RawPost
log = logging.getLogger("collectors")

class WeiboCollector(BaseCollector):
    slug = "weibo"; display_name = "微博/36kr/头条"; icon = "🔥"; color = "#e6162d"
    def __init__(self, max_results=20, **kw):
        super().__init__(**kw)
        self.max_results = int(os.getenv("WEIBO_MAX", max_results))
    def fetch(self) -> list[RawPost]:
        out = []
        # 36kr 热榜
        try:
            cp = subprocess.run(
                ["opencli", "36kr", "hot", "--limit", str(min(self.max_results, 30)), "-f", "json"],
                capture_output=True, text=True, timeout=30,
            )
            for it in json.loads(cp.stdout) if cp.returncode == 0 else []:
                title = (it.get("title") or "").strip()
                if not title: continue
                out.append(RawPost(
                    platform_slug=self.slug,
                    external_id=f"36kr-{it.get('rank', len(out))}",
                    title=title,
                    url=it.get("url") or "",
                    author_name="36氪",
                    content_preview=None,
                    like_count=0, comment_count=0, share_count=0, view_count=0,
                    published_at="",
                    category="news",
                    note_type="news",
                ))
        except Exception as e:
            log.warning(f"[weibo/36kr] 失败: {e}")
        # 头条热榜
        try:
            cp = subprocess.run(
                ["opencli", "toutiao", "hot", "--limit", str(min(self.max_results, 30)), "-f", "json"],
                capture_output=True, text=True, timeout=30,
            )
            for it in json.loads(cp.stdout) if cp.returncode == 0 else []:
                title = (it.get("title") or it.get("query") or "").strip()
                if not title: continue
                out.append(RawPost(
                    platform_slug=self.slug,
                    external_id=f"toutiao-{it.get('group_id', it.get('rank', len(out)))}",
                    title=title,
                    url=it.get("url") or "",
                    author_name="今日头条",
                    content_preview=None,
                    like_count=it.get("hot_value") or 0,
                    comment_count=0, share_count=0, view_count=0,
                    published_at="",
                    category="news",
                    note_type="news",
                ))
        except Exception as e:
            log.warning(f"[weibo/toutiao] 失败: {e}")
        return out[:self.max_results]
