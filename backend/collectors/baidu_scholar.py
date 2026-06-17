"""百度学术 真实采集器 (OpenCLI 公共)"""
from __future__ import annotations
import os, subprocess, json, logging
from .base import BaseCollector, RawPost
log = logging.getLogger("collectors")

class BaiduScholarCollector(BaseCollector):
    slug = "baidus"; display_name = "百度学术"; icon = "🎓"; color = "#3056d3"
    def __init__(self, max_results=20, **kw):
        super().__init__(**kw)
        self.max_results = int(os.getenv("BAIDUS_MAX", max_results))
        self.queries = [q.strip() for q in os.getenv(
            "BAIDUS_QUERIES", "大模型推理加速,大模型训练,Agent框架,RAG检索增强,多模态大模型"
        ).split(",") if q.strip()]
    def fetch(self) -> list[RawPost]:
        out = []
        per_q = max(3, self.max_results // max(1, len(self.queries)))
        for q in self.queries:
            try:
                cp = subprocess.run(
                    ["opencli", "baidu-scholar", "search", q, "--limit", str(per_q), "-f", "json"],
                    capture_output=True, text=True, timeout=30,
                )
                items = json.loads(cp.stdout) if cp.returncode == 0 else []
            except Exception as e:
                log.warning(f"[baidus] query='{q}' 失败: {e}")
                continue
            for it in items:
                authors = it.get("authors", [])
                author = authors[1] if isinstance(authors, list) and len(authors) > 1 else (
                         authors[0] if authors else "")
                out.append(RawPost(
                    platform_slug=self.slug,
                    external_id=str(it.get("rank", hash(it.get("url","")))),
                    title=it.get("title") or "(no title)",
                    url=it.get("url") or "",
                    author_name=str(author)[:80],
                    content_preview=(it.get("journal") or "")[:280] or None,
                    like_count=int(it.get("cited") or 0),
                    comment_count=0, share_count=0, view_count=0,
                    published_at=(it.get("year") or "") + "-01-01" if it.get("year") else "",
                    category="research",
                    note_type="research",
                ))
            if len(out) >= self.max_results:
                break
        return out[:self.max_results]
