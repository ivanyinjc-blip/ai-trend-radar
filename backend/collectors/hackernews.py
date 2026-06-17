"""Hacker News 真实采集器 (OpenCLI 公共)"""
from __future__ import annotations
import os, subprocess, json, logging
from .base import BaseCollector, RawPost
log = logging.getLogger("collectors")

class HackerNewsCollector(BaseCollector):
    slug = "hackernews"; display_name = "Hacker News"; icon = "🟠"; color = "#ff6600"
    def __init__(self, max_results=30, **kw):
        super().__init__(**kw)
        self.max_results = int(os.getenv("HN_MAX", max_results))
        self.view = os.getenv("HN_VIEW", "top")  # top / new / best / ask / show
    def fetch(self) -> list[RawPost]:
        try:
            cp = subprocess.run(
                ["opencli", "hackernews", self.view, "--limit", str(self.max_results), "-f", "json"],
                capture_output=True, text=True, timeout=30,
            )
            items = json.loads(cp.stdout) if cp.returncode == 0 else []
        except Exception as e:
            log.error(f"[hackernews] opencli 失败: {e}")
            raise
        out = []
        for h in items:
            url = h.get("url") or f"https://news.ycombinator.com/item?id={h.get('id')}"
            out.append(RawPost(
                platform_slug=self.slug,
                external_id=str(h.get("id")),
                title=h.get("title") or "(no title)",
                url=url,
                author_name=h.get("author") or "",
                content_preview=None,
                like_count=h.get("score") or 0,
                comment_count=h.get("comments") or 0,
                share_count=0, view_count=0,
                published_at=h.get("created_at") or "",
                category="discussion",
                note_type="discussion",
            ))
        return out
