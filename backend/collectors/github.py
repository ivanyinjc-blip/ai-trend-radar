"""GitHub Trending 真实采集"""
from __future__ import annotations
import os, requests
from datetime import datetime, timedelta
from .base import BaseCollector, RawPost

class GitHubTrendingCollector(BaseCollector):
    slug = "github"; display_name = "GitHub"; icon = "🐙"; color = "#24292e"
    API = "https://api.github.com/search/repositories"
    def __init__(self, token=None, language=None, since_days=7, max_results=25, **kw):
        super().__init__(**kw)
        self.token = token or os.getenv("GITHUB_TOKEN")
        self.language = language or os.getenv("GITHUB_LANG")
        self.since_days = int(os.getenv("GITHUB_SINCE_DAYS", since_days))
        self.max_results = int(os.getenv("GITHUB_MAX", max_results))
    def _h(self):
        h = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
             "User-Agent": "AI-Trend-Radar/0.1"}
        if self.token: h["Authorization"] = f"Bearer {self.token}"
        return h
    def fetch(self) -> list[RawPost]:
        since = (datetime.utcnow() - timedelta(days=self.since_days)).strftime("%Y-%m-%d")
        q = f"created:>{since}"
        if self.language: q += f" language:{self.language}"
        params = {"q": q, "sort": "stars", "order": "desc", "per_page": min(self.max_results, 50)}
        r = requests.get(self.API, params=params, headers=self._h(), timeout=self.timeout)
        if r.status_code == 403: raise RuntimeError(f"GitHub rate limit: {r.json().get('message', '')}")
        r.raise_for_status()
        posts = []
        for it in r.json().get("items", [])[:self.max_results]:
            heat = it.get("stargazers_count", 0) + it.get("forks_count", 0) * 2
            desc = (it.get("description") or "")[:280]
            lang = it.get("language") or "unknown"
            cat = "ai"
            if it.get("topics"):
                ts = " ".join(it["topics"]).lower()
                if "ai" in ts or "llm" in ts or "agent" in ts: cat = "ai"
                elif "tutorial" in ts: cat = "tutorial"
            posts.append(RawPost(
                platform_slug=self.slug, external_id=str(it["id"]),
                title=f"{it['full_name']} ⭐{it['stargazers_count']}",
                url=it["html_url"], author_name=it["owner"]["login"],
                author_url=it["owner"]["html_url"], cover_url=it["owner"]["avatar_url"],
                content_preview=f"{lang} | {desc}",
                like_count=it.get("stargazers_count", 0),
                comment_count=it.get("open_issues_count", 0),
                share_count=it.get("forks_count", 0),
                published_at=it.get("created_at", ""),
                category=cat, note_type="product",
                raw_metadata={"language": lang, "topics": it.get("topics", []), "description": desc}))
        return posts
