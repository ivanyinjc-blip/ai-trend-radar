"""即刻 采集器 (dry-run 兜底)"""
from __future__ import annotations
import os, requests, logging
from .base import BaseCollector, RawPost
log = logging.getLogger("collectors")

SAMPLES = [
    ("Claude 4.5 Sonnet 发布", 2400, 380, "ai"),
    ("Anthropic 估值破千亿", 1900, 1200, "news"),
    ("Cursor 0.45 上线 Agent Mode", 1500, 920, "product"),
    ("OpenAI o3 数学奥赛夺冠", 2100, 1700, "ai"),
    ("Devin 接受 1000 项目实测", 1100, 880, "discussion"),
    ("Lovable 2.0 模板市场", 870, 420, "product"),
    ("Sora 2 演示翻车", 920, 1500, "discussion"),
    ("DeepSeek V4 训练完成", 1300, 750, "news"),
    ("Hugging Face SmolLM 2", 540, 320, "product"),
    ("Mistral 8x22B 开源", 760, 510, "product"),
    ("GPT-5 推迟到 Q3", 1800, 2200, "news"),
    ("Perplexity Shopping", 670, 290, "product"),
    ("Windsurf 重写完整项目", 540, 380, "tutorial"),
    ("国内首个 1M token 模型", 880, 670, "product"),
    ("MCP 协议正式发布", 1100, 560, "news"),
]

class JikeCollector(BaseCollector):
    slug = "jike"; display_name = "即刻"; icon = "⚡"; color = "#ffe411"
    def __init__(self, max_results=15, **kw):
        super().__init__(**kw)
        self.max_results = int(os.getenv("JIKE_MAX", max_results))
    def fetch(self) -> list[RawPost]:
        # 占位样本;生产接 RSS/API
        desc = ""  # dry-run 没有 description,留空
        return [RawPost(
            platform_slug=self.slug, external_id=f"jike-{i}",
            title=t, url=f"https://example.com/{self.slug}/{i}",
            author_name="即刻用户", content_preview=desc,
            like_count=likes, comment_count=cmts, share_count=likes//3, view_count=likes*5,
            published_at="2026-06-12T12:00:00Z", category=cat, note_type=cat,
        ) for i, (t, likes, cmts, cat) in enumerate(SAMPLES[:self.max_results])]
