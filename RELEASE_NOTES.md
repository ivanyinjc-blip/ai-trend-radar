# v1.0.0 — First Stable Release

> 一个开箱即用的 AI / 科技趋势雷达 — 自动聚合 14 个国内外平台热榜,LLM 智能过滤,话题自动关联。
> A ready-to-run AI / tech trend radar — aggregates trending posts from 14 platforms, filters intelligently with LLM, and auto-links to topics.

---

## 🎉 v1.0.0 (2026-06-18) / 首个稳定版

---

## 中文

### 核心特性

**🛰️ 14 平台统一采集**
知乎 / 微博 / B 站 / 小红书 / 即刻 / GitHub / Hacker News / Product Hunt / Twitter / 36 氪 / AI Base / 抖音 / 视频号 / 西瓜,一次拿全当日热榜。

**🧠 三层智能过滤**
1. 黑名单(体育/娱乐/明星)
2. 白名单(AI / 编程 / 开源)
3. LLM 灰区二判(批处理,带缓存)

实测: 361 帖 → 298 通过 (82.5%),有效滤掉体育八卦噪音。

**📌 话题自动关联**
新帖入库即按关键词规则 + category fallback 自动挂到对应话题,不再"看完即焚"。223 个新关联,0 帖话题从 8 个降到 2 个。

**🎬 多平台字幕提取**
B 站 / YouTube / 抖音 / 视频号 / 西瓜 / 微博视频,支持 MD 预览 / SRT / 纯文本三种格式,可下载。

**🔍 字幕全文搜索**
在所有已提取字幕中找"完整句子出现过"。

**🤖 AI 视频摘要**
Claude Haiku 把长字幕浓缩成 100-200 字摘要 + 要点 + 标签。

**🎙️ Whisper ASR**
没字幕的视频也能转写(faster-whisper,本地,无云端成本)。

### 性能

| 测试 | 结果 |
|------|------|
| 100 并发 trending | ✅ 100% 成功,平均 ~280ms |
| 30s 持续高负载 | ✅ 24.4 req/s, 0 错误 |
| 60s 持续负载内存 | ✅ Δ=0KB,无泄漏 |
| 5 种边界 query | ✅ 0 错误 |
| 重复触发 scheduler ×10 | ✅ 10/10 成功 |
| DB 外键完整性 | ✅ 无孤儿 |

### 快速开始

```bash
git clone https://github.com/yourname/ai-trend-radar.git
cd ai-trend-radar
cd backend && pip install -r requirements.txt && cd ..
bash run.sh
# 浏览器打开 http://127.0.0.1:8080
```

### 已知限制

- OpenAPI rate-limit 表未启用(单实例部署不需要)
- Whisper 首次会下载 ~150MB 模型(用 `WHISPER_MODEL=base` 或 `tiny`)
- 部分平台(抖音 / 视频号)需自备 Cookie

---

## English

### Core Features

**🛰️ Unified collection from 14 platforms**
Zhihu, Weibo, Bilibili, Xiaohongshu, Jike, GitHub Trending, Hacker News, Product Hunt, Twitter, 36Kr, AIBase, Douyin, WeChat Channels, Xigua — all in one shot.

**🧠 Three-tier intelligent filtering**
1. **Blacklist** (sports / entertainment / celebrity gossip)
2. **Whitelist** (AI / programming / open source)
3. **LLM gray-area judgment** (batched, with cache)

In practice: 361 posts → 298 kept (82.5%), sports & celebrity noise filtered out.

**📌 Auto topic association**
New posts are auto-linked to topics on insert, by keyword rules + category fallback — nothing is read-and-forgotten. 223 new associations; 0-post topics dropped from 8 to 2.

**🎬 Multi-platform subtitle extraction**
Bilibili / YouTube / Douyin / WeChat Channels / Xigua / Weibo Video, with MD / SRT / raw text preview and download.

**🔍 Subtitle full-text search**
Find "where this exact sentence appeared" across all extracted subtitles.

**🤖 AI video summary**
Claude Haiku condenses long subtitles into 100-200 word summaries + key points + tags.

**🎙️ Whisper ASR**
Transcribe videos without subtitles (faster-whisper, local, no cloud cost).

### Performance

| Test | Result |
|------|--------|
| 100 concurrent trending | ✅ 100% success, avg ~280ms |
| 30s sustained load | ✅ 24.4 req/s, 0 errors |
| 60s memory leak test | ✅ Δ=0KB, no leak |
| 5 edge-case queries | ✅ 0 errors |
| Trigger scheduler ×10 | ✅ 10/10 success |
| DB foreign-key integrity | ✅ no orphans |

### Quick Start

```bash
git clone https://github.com/yourname/ai-trend-radar.git
cd ai-trend-radar
cd backend && pip install -r requirements.txt && cd ..
bash run.sh
# Open http://127.0.0.1:8080 in browser
```

### Known Limitations

- OpenAPI rate-limit table not enabled (unnecessary for single-instance deploy)
- Whisper first-run downloads ~150MB model (use `WHISPER_MODEL=base` or `tiny`)
- Some platforms (Douyin / WeChat Channels) require self-supplied cookies

### Tech Stack

- **Backend**: FastAPI + Uvicorn (async-friendly, auto OpenAPI docs)
- **Storage**: SQLite WAL (single-instance, zero-dep)
- **Scheduler**: APScheduler
- **Collection**: opencli (24.5K stars, unified CLI for 14 platforms)
- **Video**: yt-dlp (universal)
- **ASR**: faster-whisper (4x speed, low memory)
- **LLM**: OpenAI-compatible (DeepSeek / OpenAI / custom)
- **Frontend**: single HTML file (zero build)

### Acknowledgments

- [opencli](https://github.com/jackwener/opencli) — unified multi-platform CLI
- [yt-dlp](https://github.com/yt-dlp/yt-dlp) — universal video downloader
- [faster-whisper](https://github.com/SYSTRAN/faster-whisper) — fast local ASR
- [FastAPI](https://fastapi.tiangolo.com/) — best Python web framework

### License

MIT — free to use, modify, and redistribute.
