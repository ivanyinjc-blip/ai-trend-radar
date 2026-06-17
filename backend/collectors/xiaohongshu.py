"""小红书 真实采集器 (OpenCLI cookie,需登录态 Chrome)"""
from __future__ import annotations
import os, subprocess, json, logging
from .base import BaseCollector, RawPost
log = logging.getLogger("collectors")

class XiaohongshuCollector(BaseCollector):
    slug = "xiaohongshu"; display_name = "小红书"; icon = "📕"; color = "#ff2442"
    def __init__(self, max_results=20, **kw):
        super().__init__(**kw)
        self.max_results = int(os.getenv("XHS_MAX", max_results))
        self.keywords = [k.strip() for k in os.getenv(
            "XHS_KEYWORDS", "AI,大模型,GPT,Claude,Cursor,Copilot,Agent,提示词,Prompt"
        ).split(",") if k.strip()]
    def _parse_likes(self, s):
        if s is None: return 0
        s = str(s).replace(",", "").strip()
        if "万" in s:
            try: return int(float(s.replace("万","")) * 10000)
            except: return 0
        try: return int(float(s))
        except: return 0
    def fetch(self) -> list[RawPost]:
        out = []
        per_kw = max(3, self.max_results // max(1, len(self.keywords)))
        # 1) 关键词搜索
        for kw in self.keywords:
            try:
                cp = subprocess.run(
                    ["opencli", "xiaohongshu", "search", kw, "--limit", str(per_kw), "-f", "json"],
                    capture_output=True, text=True, timeout=60,
                )
                items = json.loads(cp.stdout) if cp.returncode == 0 else []
            except Exception as e:
                log.warning(f"[xhs/search] '{kw}' 失败: {e}")
                continue
            for it in items:
                title = (it.get("title") or "").strip()
                if not title: continue
                likes = self._parse_likes(it.get("likes"))
                out.append(RawPost(
                    platform_slug=self.slug,
                    external_id=str(it.get("rank", hash(it.get("url","")))),
                    title=title,
                    url=it.get("url") or "",
                    author_name=it.get("author") or "",
                    author_url=it.get("author_url") or None,
                    content_preview=None,
                    like_count=likes,
                    comment_count=0, share_count=0, view_count=0,
                    published_at=str(it.get("published_at") or ""),
                    category="discussion",
                    note_type="discussion",
                ))
            if len(out) >= self.max_results: break
        # 2) 推荐 feed(补充)
        if len(out) < self.max_results:
            try:
                cp = subprocess.run(
                    ["opencli", "xiaohongshu", "feed", "--limit", str(self.max_results - len(out)), "-f", "json"],
                    capture_output=True, text=True, timeout=60,
                )
                items = json.loads(cp.stdout) if cp.returncode == 0 else []
                for it in items:
                    title = (it.get("title") or "").strip()
                    if not title: continue
                    out.append(RawPost(
                        platform_slug=self.slug,
                        external_id=str(it.get("id", hash(it.get("url","")))),
                        title=title,
                        url=it.get("url") or "",
                        author_name=it.get("author") or "",
                        content_preview=None,
                        like_count=self._parse_likes(it.get("likes")),
                        comment_count=0, share_count=0, view_count=0,
                        published_at="",
                        category=it.get("type") or "normal",
                        note_type=it.get("type") or "normal",
                    ))
            except Exception as e:
                log.warning(f"[xhs/feed] 失败: {e}")
        return out[:self.max_results]
