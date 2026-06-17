"""B 站 真实采集器 (OpenCLI cookie,需要登录态 Chrome)"""
from __future__ import annotations
import os, subprocess, json, logging
from .base import BaseCollector, RawPost
log = logging.getLogger("collectors")

class BilibiliCollector(BaseCollector):
    slug = "bilibili"; display_name = "哔哩哔哩"; icon = "📺"; color = "#00a1d6"
    def __init__(self, max_results=20, **kw):
        super().__init__(**kw)
        self.max_results = int(os.getenv("BILIBILI_MAX", max_results))
    def fetch(self) -> list[RawPost]:
        out = []
        # 1) hot 热门
        try:
            cp = subprocess.run(
                ["opencli", "bilibili", "hot", "--limit", str(self.max_results), "-f", "json"],
                capture_output=True, text=True, timeout=60,
            )
            for it in json.loads(cp.stdout) if cp.returncode == 0 else []:
                title = (it.get("title") or "").strip()
                if not title: continue
                out.append(RawPost(
                    platform_slug=self.slug,
                    external_id=str(it.get("bvid") or it.get("rank", hash(it.get("url","")))),
                    title=title,
                    url=it.get("url") or "",
                    author_name=it.get("author") or "",
                    content_preview=None,
                    like_count=it.get("play") or 0,
                    comment_count=it.get("danmaku") or 0,
                    share_count=0, view_count=it.get("play") or 0,
                    published_at="",
                    category="video",
                    note_type="video",
                ))
        except Exception as e:
            log.warning(f"[bilibili/hot] 失败: {e}")
        # 2) ranking 排行(全站)
        try:
            cp = subprocess.run(
                ["opencli", "bilibili", "ranking", "--limit", str(self.max_results), "-f", "json"],
                capture_output=True, text=True, timeout=60,
            )
            for it in json.loads(cp.stdout) if cp.returncode == 0 else []:
                title = (it.get("title") or "").strip()
                if not title: continue
                # 去重(bvid 已存在)
                bvid = it.get("bvid") or it.get("aid", "")
                if any(p.external_id == str(bvid) for p in out): continue
                out.append(RawPost(
                    platform_slug=self.slug,
                    external_id=str(bvid),
                    title=title,
                    url=it.get("url") or "",
                    author_name=it.get("author") or "",
                    content_preview=None,
                    like_count=it.get("score") or 0,
                    comment_count=0, share_count=0, view_count=0,
                    published_at="",
                    category="video",
                    note_type="video",
                ))
        except Exception as e:
            log.warning(f"[bilibili/ranking] 失败: {e}")
        return out[:self.max_results]
