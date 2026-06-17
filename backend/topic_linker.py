"""新帖子 → topic 自动关联 (基于关键词 + category 兜底)"""
from __future__ import annotations
import os, re, sqlite3, logging
log = logging.getLogger("topic_linker")

# 关键词 → topic slug (顺序很重要,先匹配先赢)
KEYWORD_RULES = [
    # AI Agent
    ("ai-agent", [r"agent", r"代理", r"\bbot\b", r"mcp", r"function call", r"tool use"]),
    # 大模型
    ("llm", [r"llm", r"大模型", r"大语言模型", r"gpt", r"claude", r"deepseek", r"kimi", r"通义", r"文心", r"混元", r"qwen", r"minimax", r"fable", r"mythos", r"gemini", r"llama", r"mistral", r"开源模型"]),
    # 编程开发
    ("coding", [r"编程", r"开发", r"\bcode\b", r"程序", r"copilot", r"cursor", r"windsurf", r"trae", r"devin", r"vscode", r"ide", r"程序员", r"工程师", r"前端", r"后端", r"python", r"rust", r"javascript"]),
    # 开源工具
    ("open-source", [r"开源", r"open[- ]source", r"github", r"huggingface", r"hugging face"]),
    # 产品设计
    ("product-design", [r"产品", r"设计", r"\bux\b", r"\bui\b", r"交互", r"用户体验", r"商业模式", r"\bpm\b"]),
    # 小红书运营
    ("xhs-marketing", [r"小红书", r"\bxhs\b", r"种草", r"运营", r"私域", r"流量", r"抖音", r"短视频", r"自媒体"]),
    # 自媒体创作
    ("creator", [r"自媒体", r"内容创作", r"博主", r"b站", r"bilibili", r"youtube", r"油管", r"中视频", r"百万粉丝"]),
    # AI 绘画
    ("ai-art", [r"绘画", r"ai art", r"midjourney", r"stable diffusion", r"\bsd\b", r"dall[·-]?e", r"sora", r"comfyui", r"stable diffusion", r"ai 生成图", r"ai 视频", r"runway", r"pika"]),
    # 硬件评测
    ("hardware", [r"硬件", r"芯片", r"\bgpu\b", r"nvidia", r"intel", r"amd", r"m4\b", r"m3\b", r"m2\b", r"macbook", r"iphone", r"ipad", r"评测", r"开箱", r"跑分"]),
    # 创业副业
    ("side-project", [r"创业", r"副业", r"独立开发", r"side project", r"indie", r"出海", r"saas", r"订阅", r"月入", r"套利"]),
]

# category 兜底映射
CATEGORY_FALLBACK = {
    "video": "creator",
    "tutorial": "coding",
    "research": "llm",
    "product": "product-design",
    "news": "llm",
    "discussion": "ai-agent",
}

def _slug_to_id(conn, slug):
    r = conn.execute("SELECT id FROM topics WHERE slug=?", (slug,)).fetchone()
    return r[0] if r else None

def link_new_posts(db_path: str, since_id: int = 0) -> int:
    """对 posts.id > since_id 的新帖子建立关联,返回已处理的最大 id"""
    c = sqlite3.connect(db_path, timeout=30)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("PRAGMA busy_timeout=5000")
    # 先预解析所有 topic id
    cur = c.execute("SELECT slug FROM topics")
    valid_slugs = {r["slug"] for r in cur.fetchall()}
    rules = [(s, [re.compile(p, re.IGNORECASE) for p in pats]) for s, pats in KEYWORD_RULES if s in valid_slugs]
    cat_fb = {k: v for k, v in CATEGORY_FALLBACK.items() if v in valid_slugs}

    new_max = since_id
    for p in c.execute("SELECT id, title, llm_tags, llm_category, note_type, category, summary FROM posts WHERE id > ?", (since_id,)).fetchall():
        new_max = max(new_max, p["id"])
        blob = " ".join([
            str(p["title"] or ""),
            str(p["llm_tags"] or ""),
            str(p["llm_category"] or ""),
            str(p["note_type"] or ""),
            str(p["category"] or ""),
            str(p["summary"] or "")[:300],
        ])
        matched = set()
        # 关键词
        for slug, patterns in rules:
            for pat in patterns:
                if pat.search(blob):
                    matched.add(slug)
                    break
        # category 兜底
        if not matched and p["category"] in cat_fb:
            matched.add(cat_fb[p["category"]])
        # note_type 兜底
        if not matched and p["note_type"] in ("product", "news", "video", "tutorial"):
            matched.add(cat_fb.get(p["category"], "product-design" if p["note_type"] == "product" else "llm"))
        # 写入
        for slug in matched:
            tid = _slug_to_id(c, slug)
            if tid:
                c.execute("INSERT OR IGNORE INTO post_topics (post_id, topic_id) VALUES (?, ?)", (p["id"], tid))
    c.commit()
    c.close()
    return new_max

if __name__ == "__main__":
    import sys
    db = sys.argv[1] if len(sys.argv) > 1 else os.getenv("TR_DB_PATH", "/tmp/trend-radar-real/trendradar.db")
    mx = link_new_posts(db, since_id=0)
    print(f"OK, max_id={mx}")
