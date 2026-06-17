"""X / Twitter 真实采集器 (OpenCLI cookie,需登录态 Chrome)
注: X 反爬严,失败时保留已有数据
"""
from __future__ import annotations
import os, subprocess, json, logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from .base import BaseCollector, RawPost
log = logging.getLogger("collectors")

class TwitterCollector(BaseCollector):
    slug = "twitter"; display_name = "X / Twitter"; icon = "𝕏"; color = "#1da1f2"
    def __init__(self, max_results=30, **kw):
        super().__init__(**kw)
        self.max_results = int(os.getenv("TW_MAX", max_results))
        self.queries = [q.strip() for q in os.getenv(
            "TW_QUERIES", "AI,Claude,GPT"
        ).split(",") if q.strip()]
    def _parse_int(self, v):
        try: return int(str(v).replace(",", ""))
        except: return 0
    def _search_one(self, q, limit):
        try:
            cp = subprocess.run(
                ["opencli", "twitter", "search", q, "--limit", str(limit), "-f", "json"],
                capture_output=True, text=True, timeout=45,
            )
            if cp.returncode != 0:
                log.debug(f"[twitter/search] '{q}' rc={cp.returncode}")
                return []
            return json.loads(cp.stdout) if cp.stdout.strip() else []
        except Exception as e:
            log.debug(f"[twitter/search] '{q}' 失败: {e}")
            return []
    def _to_post(self, it, seen):
        tid = str(it.get("id") or hash(it.get("text","")))
        if tid in seen: return None
        seen.add(tid)
        text = (it.get("text") or "").strip()
        if not text: return None
        url = it.get("url") or f"https://x.com/i/status/{it.get('id')}"
        return RawPost(
            platform_slug=self.slug,
            external_id=tid,
            title=text[:200] + ("..." if len(text) > 200 else ""),
            url=url,
            author_name=it.get("author") or "",
            content_preview=text[:280],
            like_count=self._parse_int(it.get("likes")),
            comment_count=self._parse_int(it.get("replies")),
            share_count=self._parse_int(it.get("retweets")),
            view_count=self._parse_int(it.get("views")),
            published_at=it.get("created_at") or "",
            category="discussion",
            note_type="discussion",
        )
    def fetch(self) -> list[RawPost]:
        out = []
        seen = set()
        per_q = max(5, self.max_results // max(1, len(self.queries)))
        # 并发 search
        with ThreadPoolExecutor(max_workers=min(3, len(self.queries))) as ex:
            futures = {ex.submit(self._search_one, q, per_q): q for q in self.queries}
            for f in as_completed(futures, timeout=50):
                try:
                    items = f.result(timeout=5)
                except Exception:
                    continue
                for it in items:
                    p = self._to_post(it, seen)
                    if p: out.append(p)
                    if len(out) >= self.max_results: break
                if len(out) >= self.max_results: break
        # timeline 补充(只取一次)
        if len(out) < self.max_results:
            try:
                cp = subprocess.run(
                    ["opencli", "twitter", "timeline", "--limit", str(self.max_results - len(out)), "-f", "json"],
                    capture_output=True, text=True, timeout=45,
                )
                if cp.returncode == 0 and cp.stdout.strip():
                    for it in json.loads(cp.stdout):
                        p = self._to_post(it, seen)
                        if p: out.append(p)
            except Exception as e:
                log.debug(f"[twitter/timeline] 失败: {e}")
        if not out:
            raise RuntimeError("X 反爬,本次未获取到数据,保留旧数据")
        return out[:self.max_results]
