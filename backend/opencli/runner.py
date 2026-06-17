"""OpenCLIRunner"""
from __future__ import annotations
import os, json, shutil, subprocess, time, logging
from dataclasses import dataclass
from typing import Optional
from collectors.base import RawPost
log = logging.getLogger("opencli")

@dataclass
class OpenCLIResult:
    ok: bool; posts: list; elapsed_ms: float
    error: Optional[str] = None; raw_output: str = ""

class OpenCLIRunner:
    DEFAULT_BIN = "opencli"
    DEFAULT_TIMEOUT = 60.0
    def __init__(self, bin_path=None, timeout=DEFAULT_TIMEOUT):
        self.bin_path = bin_path or os.getenv("OPENCLI_BIN", self.DEFAULT_BIN)
        self.timeout = float(os.getenv("OPENCLI_TIMEOUT", timeout))
        self.last_result = None
    @property
    def available(self):
        return shutil.which(self.bin_path) is not None
    def run(self, site, command="trending", extra_args=None, timeout=None):
        t0 = time.time()
        timeout = timeout or self.timeout
        if not self.available:
            return OpenCLIResult(False, [], 0, error=f"opencli binary not found: {self.bin_path}")
        args = [self.bin_path, site, command, "--json"]
        if extra_args: args.extend(extra_args)
        try:
            proc = subprocess.run(args, capture_output=True, text=True, timeout=timeout,
                env={**os.environ, "FORCE_COLOR": "0", "CI": "1"})
            elapsed = (time.time() - t0) * 1000
            out = proc.stdout or ""
            if proc.returncode != 0:
                err = f"exit={proc.returncode} stderr={proc.stderr[:200]}"
                self.last_result = OpenCLIResult(False, [], elapsed, err, out)
                return self.last_result
            posts = self._parse_output(site, out)
            self.last_result = OpenCLIResult(True, posts, elapsed, None, out)
            return self.last_result
        except subprocess.TimeoutExpired:
            elapsed = (time.time() - t0) * 1000
            err = f"timeout after {timeout}s"
            self.last_result = OpenCLIResult(False, [], elapsed, err, "")
            return self.last_result
        except Exception as e:
            elapsed = (time.time() - t0) * 1000
            err = f"{type(e).__name__}: {e}"
            self.last_result = OpenCLIResult(False, [], elapsed, err, "")
            return self.last_result
    def _parse_output(self, site, out):
        items = []; out = out.strip()
        if not out: return []
        if out.startswith("["):
            try: items = json.loads(out)
            except: pass
        elif out.startswith("{"):
            try:
                obj = json.loads(out)
                for k in ("items","data","posts","results","list"):
                    if k in obj and isinstance(obj[k], list): items = obj[k]; break
            except: pass
        if not items:
            for line in out.splitlines():
                line = line.strip()
                if not line: continue
                try: items.append(json.loads(line))
                except: continue
        posts = []
        for it in items:
            try: posts.append(self._item_to_post(site, it))
            except Exception as e: log.debug(f"skip bad item: {e}")
        return posts
    def _item_to_post(self, site, it):
        return RawPost(
            platform_slug=site,
            external_id=str(it.get("id") or it.get("note_id") or it.get("aweme_id")
                             or it.get("bvid") or it.get("url") or ""),
            title=it.get("title") or it.get("desc") or it.get("content") or it.get("name") or "",
            url=it.get("url") or it.get("link") or it.get("share_url") or "",
            author_name=(it.get("author") or {}).get("name") if isinstance(it.get("author"), dict)
                        else it.get("author") or it.get("user") or it.get("nickname") or "",
            author_url=it.get("author_url"),
            cover_url=it.get("cover") or it.get("thumbnail") or it.get("pic"),
            content_preview=(it.get("desc") or it.get("content") or "")[:280],
            like_count=int(it.get("likes") or it.get("liked_count") or it.get("like_count") or 0),
            comment_count=int(it.get("comments") or it.get("comment_count") or 0),
            share_count=int(it.get("shares") or it.get("share_count") or 0),
            view_count=int(it.get("views") or it.get("view_count") or 0),
            published_at=it.get("published_at") or it.get("time") or it.get("create_time") or "",
            category=it.get("category") or site,
            note_type=it.get("note_type") or "post",
            raw_metadata={"source": "opencli", "site": site, "raw": it})

_runner = None
def get_runner():
    global _runner
    if _runner is None: _runner = OpenCLIRunner()
    return _runner
