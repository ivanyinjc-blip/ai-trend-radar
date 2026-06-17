"""LLM 二判:对灰色地带标题批量判断是否与 AI/科技/编程相关
- 用 mini 模型 (DeepSeek-V3 / gpt-4o-mini), 一次问多条
- 只对"灰色"标题调 (黑白名单都未命中)
- 缓存到 DB 避免重复问
"""
from __future__ import annotations
import os, json, time, sqlite3, hashlib, logging, requests
log = logging.getLogger("relevance_judge")

API_KEY = os.getenv("OPENAI_API_KEY") or os.getenv("DEEPSEEK_API_KEY", "")
ANTH_KEY = os.getenv("ANTHROPIC_AUTH_TOKEN", "")
BASE_URL = os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1")
ANTH_BASE = os.getenv("ANTHROPIC_BASE_URL", "https://api.anthropic.com")
MODEL = os.getenv("RELEVANCE_MODEL", "deepseek-chat")
ANTH_MODEL = os.getenv("RELEVANCE_ANTH_MODEL", "claude-haiku-4-5")

PROMPT = """你是一个内容相关性判断器。这个信息雷达只关注"AI / 科技 / 编程 / 数字工具 / 互联网产品"。

判断下面这批标题,每行一条,逐行输出 Y 或 N(Y=相关,N=无关):
- 无关:N 包含体育/娱乐八卦/明星/二次元动漫/游戏(非 AI/编程类)/纯美食旅游/萌宠/婆媳家庭/炒股楼市/纯高考应试
- 相关:Y 含 AI/大模型/GPT/Claude/编程/开发/开源/科技产品/互联网/数字工具/创业副业/AI 绘画/硬件/科技评测

输出格式:每行一个字符(顺序对应输入),最后一行写 count=X 写明有多少 Y。
例:
N
N
Y
N
Y
count=2

待判断:
{lines}
"""

class Judge:
    def __init__(self, db_path: str = None):
        self.db_path = db_path or os.getenv("TR_DB_PATH", "/tmp/trend-radar-real/trendradar.db")
        if not API_KEY:
            log.warning("RELEVANCE_JUDGE: 无 API_KEY (OPENAI_API_KEY/DEEPSEEK_API_KEY), LLM 二判将默认放行")
        self.cache = self._load_cache()

    def _load_cache(self) -> dict:
        c = sqlite3.connect(self.db_path, timeout=30)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("""CREATE TABLE IF NOT EXISTS relevance_cache (
            title TEXT PRIMARY KEY,
            result INTEGER,
            judged_at TEXT
        )""")
        c.commit()
        try:
            rows = c.execute("""SELECT title, result FROM relevance_cache""").fetchall()
        except sqlite3.OperationalError:
            rows = []
        cache = {r["title"]: r["result"] for r in rows}
        c.close()
        log.info(f"LLM 缓存: {len(cache)} 条")
        return cache

    def _save_cache(self, hits: list):
        if not hits: return
        c = sqlite3.connect(self.db_path, timeout=30)
        c.execute("PRAGMA journal_mode=WAL")
        # 建表(若不存在)
        c.execute("""CREATE TABLE IF NOT EXISTS relevance_cache (
            title TEXT PRIMARY KEY,
            result INTEGER,
            judged_at TEXT
        )""")
        c.executemany("INSERT OR REPLACE INTO relevance_cache (title, result, judged_at) VALUES (?,?,?)",
                      [(t, r, time.strftime("%Y-%m-%d %H:%M:%S")) for t, r in hits])
        c.commit()
        c.close()

    def _call_llm(self, titles: list) -> list:
        """返回 list[int],1=相关,0=无关"""
        if API_KEY:
            return self._call_openai(titles)
        elif ANTH_KEY:
            return self._call_anthropic(titles)
        else:
            log.warning("无 LLM API key,默认放行")
            return [1] * len(titles)

    def _call_openai(self, titles: list) -> list:
        lines = "\n".join(f"{i+1}. {t}" for i, t in enumerate(titles))
        try:
            r = requests.post(
                f"{BASE_URL}/chat/completions",
                headers={"Authorization": f"Bearer {API_KEY}"},
                json={
                    "model": MODEL,
                    "messages": [{"role": "user", "content": PROMPT.format(lines=lines)}],
                    "temperature": 0,
                    "max_tokens": 200,
                },
                timeout=30,
            )
            r.raise_for_status()
            txt = r.json()["choices"][0]["message"]["content"].strip()
            return self._parse(txt, len(titles))
        except Exception as e:
            log.error(f"OpenAI 兼容 LLM 调用失败: {e}")
            return [1] * len(titles)

    def _call_anthropic(self, titles: list) -> list:
        lines = "\n".join(f"{i+1}. {t}" for i, t in enumerate(titles))
        try:
            r = requests.post(
                f"{ANTH_BASE}/v1/messages",
                headers={
                    "x-api-key": ANTH_KEY,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                },
                json={
                    "model": ANTH_MODEL,
                    "max_tokens": 300,
                    "messages": [{"role": "user", "content": PROMPT.format(lines=lines)}],
                },
                timeout=30,
            )
            r.raise_for_status()
            data = r.json()
            txt = "".join(b.get("text","") for b in data.get("content", []) if b.get("type")=="text")
            return self._parse(txt, len(titles))
        except Exception as e:
            log.error(f"Anthropic 调用失败: {e}")
            return [1] * len(titles)

    def _parse(self, txt: str, n: int) -> list:
        results = []
        for line in txt.splitlines():
            line = line.strip().upper()
            if not line: continue
            if line.startswith("Y"): results.append(1)
            elif line.startswith("N"): results.append(0)
        if len(results) < n:
            results += [1] * (n - len(results))
        return results[:n]

    def judge(self, titles: list) -> list:
        """返回 list[bool],True=相关"""
        out = [True] * len(titles)
        to_query = []
        idx_map = []
        for i, t in enumerate(titles):
            if t in self.cache:
                out[i] = bool(self.cache[t])
            else:
                to_query.append(t)
                idx_map.append(i)
        if not to_query:
            return out
        # 批量问 (一次最多 20 条)
        BATCH = 20
        new_hits = []
        for s in range(0, len(to_query), BATCH):
            batch = to_query[s:s+BATCH]
            log.info(f"LLM 判 {len(batch)} 条 (cache miss)")
            res = self._call_llm(batch)
            for j, r in enumerate(batch):
                out[idx_map[s+j]] = bool(res[j])
                new_hits.append((r, int(res[j])))
        self._save_cache(new_hits)
        for t, r in zip(to_query, [out[i] for i in idx_map]):
            self.cache[t] = int(r)
        return out

if __name__ == "__main__":
    j = Judge()
    print(j.judge(["Claude 4 发布,性能提升 30%", "白鹿恋情曝光", "原神 5.0 新角色"]))
