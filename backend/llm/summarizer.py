"""LLM 摘要 — Mock + OpenAI 兼容"""
from __future__ import annotations
import os, json, re, logging, requests
from dataclasses import dataclass
from typing import Optional
from .cache import LLMCache
log = logging.getLogger("llm")

@dataclass
class Summary:
    summary: str; tags: list; category: str; note_type: str
    cached: bool = False; provider: str = "mock"

class BaseSummarizer:
    name = "base"
    def __init__(self, cache=None):
        self.cache = cache or LLMCache()
        self.last_call_count = 0; self.last_cache_hit = 0
    def summarize(self, url, title, content_preview="", platform="unknown"):
        hit = self.cache.get(url, title)
        if hit:
            self.last_cache_hit += 1
            return Summary(cached=True, provider=self.name, **hit)
        result = self._call_llm(title, content_preview, platform)
        self.cache.put(url, title, result.summary, result.tags, result.category, result.note_type)
        self.last_call_count += 1
        return result
    def _call_llm(self, title, content, platform): ...

class MockSummarizer(BaseSummarizer):
    name = "mock"
    AI = {"ai","gpt","claude","llm","agent","openai","anthropic","cursor","copilot","rag",
          "sora","midjourney","suno","lovable","devin","windsurf","perplexity",
          "huggingface","mistral","llama","deepseek","qwen","kimi","gemini",
          "mcp","vibe","智能体","大模型","提示词","微调","aigc","生成式","训练","推理","上下文"}
    TUT = {"教程","tutorial","how to","guide","指南","入门","上手","实操","实战","demo","示例","step"}
    NEWS = {"发布","官宣","新闻","news","announce","突破","首次"}
    PROD = {"发布","launch","release","open","上线","introducing","beta","v1","v2","v3","v4","v5"}
    def _call_llm(self, title, content, platform):
        text = f"{title} {content}".lower()
        tags = [k for k in self.AI if k in text][:5]
        if any(h in text for h in self.TUT): cat, nt = "教程", "tutorial"
        elif any(h in text for h in self.NEWS) and any(h in text for h in self.PROD): cat, nt = "产品", "product"
        elif any(h in text for h in self.NEWS): cat, nt = "新闻", "news"
        elif tags: cat, nt = "AI", "discussion"
        else: cat, nt = "其他", "discussion"
        summary = (title or content or "无标题")[:100]
        if len(title) < 60 and content: summary += " | " + content[:80]
        return Summary(summary=summary.strip(), tags=tags or [platform],
                       category=cat, note_type=nt, provider=self.name)

class OpenAISummarizer(BaseSummarizer):
    name = "openai"
    def __init__(self, api_key=None, model=None, base_url=None, **kw):
        super().__init__(**kw)
        self.api_key = api_key or os.getenv("OPENAI_API_KEY") or os.getenv("DEEPSEEK_API_KEY")
        self.model = model or os.getenv("LLM_MODEL", "gpt-4o-mini")
        self.base_url = base_url or os.getenv("LLM_BASE_URL", "https://api.openai.com/v1")
    def _call_llm(self, title, content, platform):
        if not self.api_key:
            return MockSummarizer()._call_llm(title, content, platform)
        prompt = f"为以下 AI 内容生成 JSON: summary(30-80字), tags(3-5个), category(产品/教程/讨论/新闻), note_type(product/tutorial/discussion/news)。平台:{platform} 标题:{title} 预览:{content[:300]}"
        try:
            r = requests.post(f"{self.base_url}/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
                json={"model": self.model, "messages": [
                    {"role": "system", "content": "You are a precise JSON generator."},
                    {"role": "user", "content": prompt}], "temperature": 0.3, "max_tokens": 300},
                timeout=30)
            r.raise_for_status()
            text = r.json()["choices"][0]["message"]["content"].strip()
            m = re.search(r"\{.*\}", text, flags=re.S)
            if not m: raise ValueError("no JSON")
            obj = json.loads(m.group(0))
            return Summary(summary=obj.get("summary", title)[:200],
                           tags=[str(t).lower()[:30] for t in obj.get("tags", [])][:5],
                           category=obj.get("category", "其他"),
                           note_type=obj.get("note_type", "discussion"),
                           provider=self.name)
        except Exception as e:
            log.error(f"openai 失败,降级 mock: {e}")
            return MockSummarizer()._call_llm(title, content, platform)

_summarizer = None
def get_summarizer(provider=None):
    global _summarizer
    if _summarizer is not None: return _summarizer
    provider = provider or os.getenv("LLM_PROVIDER", "auto")
    if provider == "mock" or not (os.getenv("OPENAI_API_KEY") or os.getenv("DEEPSEEK_API_KEY")):
        _summarizer = MockSummarizer()
    else:
        _summarizer = OpenAISummarizer()
    return _summarizer
