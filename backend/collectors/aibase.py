"""AIbase 日报 真实采集器 (OpenCLI 公共)"""
from __future__ import annotations
import os, subprocess, json, logging
from .base import BaseCollector, RawPost
log = logging.getLogger("collectors")

class AibaseCollector(BaseCollector):
    slug = "aibase"; display_name = "AIbase"; icon = "🤖"; color = "#3b82f6"
    def __init__(self, max_results=30, **kw):
        super().__init__(**kw)
        self.max_results = int(os.getenv("AIBASE_MAX", max_results))
    def fetch(self) -> list[RawPost]:
        try:
            cp = subprocess.run(
                ["opencli", "aibase", "news", "--limit", str(self.max_results), "-f", "json"],
                capture_output=True, text=True, timeout=30,
            )
            items = json.loads(cp.stdout) if cp.returncode == 0 else []
        except Exception as e:
            log.error(f"[aibase] opencli 失败: {e}")
            raise
        out = []
        for it in items:
            title = (it.get("title") or "").strip()
            if not title: continue
            out.append(RawPost(
                platform_slug=self.slug,
                external_id=str(it.get("rank", hash(it.get("url","")))),
                title=title,
                url=it.get("url") or "",
                author_name="AIbase 日报",
                content_preview=title[:280],
                like_count=it.get("hot_value") or 0,
                comment_count=0, share_count=0, view_count=0,
                published_at=it.get("date") or "",
                category="news",
                note_type="news",
            ))
        return out
