"""知乎 真实采集器 (OpenCLI cookie,需要登录态 Chrome)"""
from __future__ import annotations
import os, subprocess, json, logging
from .base import BaseCollector, RawPost
log = logging.getLogger("collectors")

class ZhihuCollector(BaseCollector):
    slug = "zhihu"; display_name = "知乎热榜"; icon = "💡"; color = "#056de8"
    def __init__(self, max_results=20, **kw):
        super().__init__(**kw)
        self.max_results = int(os.getenv("ZHIHU_MAX", max_results))
    def _parse_heat(self, s):
        # "1471 万热度" -> 14710000
        if not s: return 0
        s = str(s).replace("热度", "").replace(",", "").strip()
        try:
            if "万" in s: return int(float(s.replace("万","")) * 10000)
            if "亿" in s: return int(float(s.replace("亿","")) * 100000000)
            return int(float(s))
        except: return 0
    def fetch(self) -> list[RawPost]:
        try:
            cp = subprocess.run(
                ["opencli", "zhihu", "hot", "--limit", str(self.max_results), "-f", "json"],
                capture_output=True, text=True, timeout=60,
            )
            items = json.loads(cp.stdout) if cp.returncode == 0 else []
        except Exception as e:
            log.error(f"[zhihu] opencli 失败: {e}")
            raise
        out = []
        for it in items:
            title = (it.get("title") or "").strip()
            if not title: continue
            heat = self._parse_heat(it.get("heat", ""))
            answers = it.get("answers") or 0
            out.append(RawPost(
                platform_slug=self.slug,
                external_id=str(it.get("rank", hash(it.get("url","")))),
                title=title,
                url=it.get("url") or "",
                author_name="知乎用户",
                content_preview=None,
                like_count=heat,  # 热度当 like
                comment_count=answers,
                share_count=0, view_count=0,
                published_at="",
                category="discussion",
                note_type="discussion",
            ))
        return out
