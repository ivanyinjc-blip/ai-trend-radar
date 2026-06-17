"""dev.to 真实采集器 (公开 API)"""
from __future__ import annotations
import os, requests, logging
from .base import BaseCollector, RawPost
log = logging.getLogger("collectors")

class DevToCollector(BaseCollector):
    slug = "devto"; display_name = "DEV.to"; icon = "🟣"; color = "#0a0a0a"
    def __init__(self, max_results=30, **kw):
        super().__init__(**kw)
        self.max_results = int(os.getenv("DEVTO_MAX", max_results))
        self.api = "https://dev.to/api/articles"
    def fetch(self) -> list[RawPost]:
        tag = os.getenv("DEVTO_TAG", "ai")
        params = {"tag": tag, "top": 7, "per_page": min(self.max_results, 30)}
        try:
            r = requests.get(self.api, params=params, timeout=10)
            r.raise_for_status()
            items = r.json()
        except Exception as e:
            log.error(f"[devto] API 失败: {e}")
            raise
        out = []
        for a in items:
            u = a.get("user", {}) or {}
            tags_list = a.get("tag_list") or []
            cat = "tutorial" if "tutorial" in tags_list else "discussion"
            out.append(RawPost(
                platform_slug=self.slug,
                external_id=str(a["id"]),
                title=a.get("title") or "(no title)",
                url=a.get("url") or a.get("canonical_url") or "",
                author_name=u.get("name") or "",
                author_url=u.get("url") or None,
                cover_url=a.get("cover_image") or None,
                content_preview=(a.get("description") or "")[:280] or None,
                like_count=a.get("public_reactions_count") or 0,
                comment_count=a.get("comments_count") or 0,
                share_count=0,
                view_count=a.get("page_views_count") or 0,
                published_at=a.get("published_at") or "",
                category=cat,
                note_type=cat,
            ))
        return out
