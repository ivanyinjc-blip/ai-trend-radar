"""ProductHunt 真实采集器 (OpenCLI cookie,需登录态 Chrome)"""
from __future__ import annotations
import os, subprocess, json, logging
from .base import BaseCollector, RawPost
log = logging.getLogger("collectors")

class ProducthuntCollector(BaseCollector):
    slug = "producthunt"; display_name = "Product Hunt"; icon = "🦄"; color = "#da552f"
    def __init__(self, max_results=20, **kw):
        super().__init__(**kw)
        self.max_results = int(os.getenv("PH_MAX", max_results))
    def fetch(self) -> list[RawPost]:
        out = []
        # today 热榜
        try:
            cp = subprocess.run(
                ["opencli", "producthunt", "today", "--limit", str(self.max_results), "-f", "json"],
                capture_output=True, text=True, timeout=60,
            )
            for it in json.loads(cp.stdout) if cp.returncode == 0 else []:
                name = (it.get("name") or "").strip()
                if not name: continue
                # 标题: 产品名 + tagline
                tag = (it.get("tagline") or "").strip()
                title = f"{name} — {tag}" if tag else name
                out.append(RawPost(
                    platform_slug=self.slug,
                    external_id=str(it.get("rank", hash(it.get("url","")))),
                    title=title,
                    url=it.get("url") or "",
                    author_name=it.get("author") or "",
                    content_preview=tag or None,
                    like_count=0,  # PH 命令无 vote 数
                    comment_count=0,
                    share_count=0, view_count=0,
                    published_at="",
                    category="product",
                    note_type="product",
                ))
        except Exception as e:
            log.error(f"[producthunt/today] 失败: {e}")
        return out[:self.max_results]
