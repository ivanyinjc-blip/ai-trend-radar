"""BaseCollector + RawPost"""
from __future__ import annotations
import abc, time, logging
from dataclasses import dataclass, field
from typing import Optional
log = logging.getLogger("collectors")

@dataclass
class RawPost:
    platform_slug: str
    external_id: str
    title: str
    url: str
    author_name: str
    author_url: Optional[str] = None
    cover_url: Optional[str] = None
    content_preview: Optional[str] = None
    like_count: int = 0
    comment_count: int = 0
    share_count: int = 0
    view_count: int = 0
    published_at: str = ""
    category: Optional[str] = None
    note_type: Optional[str] = None
    raw_metadata: dict = field(default_factory=dict)

class BaseCollector(abc.ABC):
    slug = "base"; display_name = "Base"; icon = "📡"; color = "#888"; enabled = True
    def __init__(self, timeout: float = 15.0):
        self.timeout = timeout
        self.last_run_at = None; self.last_error = None; self.last_post_count = 0
    @abc.abstractmethod
    def fetch(self) -> list[RawPost]: ...
    def collect(self) -> list[RawPost]:
        t0 = time.time()
        try:
            posts = self.fetch()
            self.last_run_at = time.time(); self.last_post_count = len(posts); self.last_error = None
            log.info(f"[{self.slug}] 抓取 {len(posts)} 条 {(time.time()-t0)*1000:.0f}ms")
            return posts
        except Exception as e:
            self.last_run_at = time.time(); self.last_error = f"{type(e).__name__}: {e}"
            log.error(f"[{self.slug}] 失败: {self.last_error}")
            return []
    def health(self) -> dict:
        return {"slug": self.slug, "name": self.display_name, "enabled": self.enabled,
                "last_run_at": self.last_run_at, "last_post_count": self.last_post_count,
                "last_error": self.last_error}
