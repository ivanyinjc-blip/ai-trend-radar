"""视频字幕摘要 - LLM 总结字幕成 100-200 字摘要
- 输入: subtitle items 或 raw_srt
- 输出: {summary, key_points, tags}
- 用 Claude Haiku (便宜快) 或 DeepSeek
"""
from __future__ import annotations
import os, json, re, logging, requests
log = logging.getLogger("video_summary")

API_KEY = os.getenv("OPENAI_API_KEY") or os.getenv("DEEPSEEK_API_KEY", "")
ANTH_KEY = os.getenv("ANTHROPIC_AUTH_TOKEN", "")
BASE_URL = os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1")
ANTH_BASE = os.getenv("ANTHROPIC_BASE_URL", "https://api.anthropic.com")
MODEL = os.getenv("SUMMARY_MODEL", "deepseek-chat")
ANTH_MODEL = os.getenv("SUMMARY_ANTH_MODEL", "claude-haiku-4-5")

PROMPT = """你是视频内容分析师。阅读下面的视频字幕,生成一段精炼摘要。

直接输出 JSON(不要任何额外文字/解释/markdown 代码块):
{{"summary": "100-200字中文摘要", "key_points": ["要点1","要点2","要点3"], "tags": ["标签1","标签2"]}}

要求:
- summary 100-200 字中文
- key_points 3-5 个
- tags 3-5 个 (技术/产品/教程/新闻/AI/编程/产品设计 等)

字幕内容:
{content}

只输出 JSON,不要其他文字。"""

def _truncate(s: str, n: int = 6000) -> str:
    """截断到前 n 字符 (避免超 token)"""
    return s[:n] + ("..." if len(s) > n else "")

def summarize_srt(srt_text: str, title: str = "") -> dict:
    """SRT → 摘要"""
    content = _truncate(srt_text)
    if title: content = f"视频标题: {title}\n\n字幕:\n{content}"
    if ANTH_KEY:
        return _call_anthropic(content)
    elif API_KEY:
        return _call_openai(content)
    else:
        return _mock_summary(content)

def _call_anthropic(content: str) -> dict:
    try:
        r = requests.post(
            f"{ANTH_BASE}/v1/messages",
            headers={"x-api-key": ANTH_KEY, "anthropic-version": "2023-06-01",
                     "content-type": "application/json"},
            json={"model": ANTH_MODEL, "max_tokens": 800,
                  "messages": [{"role": "user", "content": PROMPT.format(content=content)}]},
            timeout=60,
        )
        r.raise_for_status()
        data = r.json()
        txt = "".join(b.get("text","") for b in data.get("content",[]) if b.get("type")=="text")
        return _parse_json(txt)
    except Exception as e:
        log.error(f"Anthropic summary 失败: {e}")
        return _mock_summary(content)

def _call_openai(content: str) -> dict:
    try:
        r = requests.post(
            f"{BASE_URL}/chat/completions",
            headers={"Authorization": f"Bearer {API_KEY}"},
            json={"model": MODEL, "temperature": 0.3, "max_tokens": 800,
                  "messages": [{"role": "user", "content": PROMPT.format(content=content)}]},
            timeout=60,
        )
        r.raise_for_status()
        txt = r.json()["choices"][0]["message"]["content"].strip()
        return _parse_json(txt)
    except Exception as e:
        log.error(f"OpenAI summary 失败: {e}")
        return _mock_summary(content)

def _parse_json(txt: str) -> dict:
    """从 LLM 输出中提取 JSON,多种 fallback"""
    if not txt:
        return {"summary": "", "key_points": [], "tags": []}
    m = re.search(r"\{[^{}]*\"summary\"[^{}]*\}", txt, flags=re.S)
    if not m:
        m = re.search(r"\{.*?\}", txt, flags=re.S)
    if m:
        try:
            return json.loads(m.group(0))
        except Exception:
            pass
    sm = re.search(r'"summary"\s*:\s*"([^"]+)"', txt)
    if sm:
        kp_m = re.search(r'"key_points"\s*:\s*\[([^\]]*)\]', txt)
        tg_m = re.search(r'"tags"\s*:\s*\[([^\]]*)\]', txt)
        return {
            "summary": sm.group(1),
            "key_points": [s.strip().strip('"') for s in kp_m.group(1).split(",") if s.strip()] if kp_m else [],
            "tags": [s.strip().strip('"') for s in tg_m.group(1).split(",") if s.strip()] if tg_m else [],
        }
    return {"summary": txt[:500], "key_points": [], "tags": []}

def _mock_summary(content: str) -> dict:
    """无 API key 时的 fallback"""
    return {
        "summary": (content[:200] + "...") if len(content) > 200 else content,
        "key_points": [],
        "tags": [],
        "_mock": True,
    }
