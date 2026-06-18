# 更新日志

## [v1.0.0] — 2026-06-18

🎉 **首个稳定版**。小而美,聚焦"对从业者真正有用的 AI / 科技内容"。

### ✨ 新增

- **14 个平台采集器**: 知乎 / 微博 / B 站 / 小红书 / 即刻 / GitHub Trending / Hacker News / Product Hunt / Twitter / 36 氪 / AI Base / 抖音 / 视频号 / 西瓜
- **三层智能过滤** (`content_filter.py`):
  1. 黑名单:体育/娱乐/明星/游戏等高噪音品类
  2. 白名单:含 AI/LLM/编程关键词的标题
  3. LLM 灰区二判:用 OpenAI 兼容接口批判断,带 SQLite 缓存
- **话题自动关联** (`topic_linker.py`): 关键词规则 + category fallback,新帖入库 5 分钟内自动挂到对应话题
- **多平台字幕提取** (`subtitle_extractor.py`): B 站 / YouTube / 抖音 / 视频号 / 西瓜 / 微博视频
- **Whisper ASR** (`asr_engine.py`): faster-whisper,模型可选 tiny → large-v3
- **AI 视频摘要** (`video_summarizer.py`): Claude Haiku 批处理,返回 summary / key_points / tags
- **字幕全文搜索** (`/api/v1/subtitle/search`): 在所有已提取字幕中找"完整句子出现过"
- **FastAPI 后端** + 单文件静态前端 (无构建步骤)
- **APScheduler 定时任务**: 30min 全量采集 + 5min 话题关联

### 🧪 性能与稳定性 (三轮压力测试结果)

| 测试项 | 结果 |
|--------|------|
| 100 并发 `/trending` | ✅ 100% 成功,平均 ~280ms |
| 100 并发 `/topics` | ✅ 100% 成功 |
| 100 并发 `/healthz` | ✅ 100% 成功 |
| 30s 持续 trending 高负载 | ✅ 24.4 req/s, 0 错误, 最长 2956ms |
| 60s 持续负载内存 | ✅ RSS 20MB → 20MB, Δ=0KB (无泄漏) |
| 大 limit 边界 (50/100/200/1000) | ✅ 全部 cap 在 50 |
| 不存在 platform | ✅ 0 结果,无 500 |
| 5 种边界 query (长串/中文/emoji) | ✅ 0 错误 |
| 重复触发 scheduler ×10 | ✅ 10/10 成功 |
| DB 外键完整性 | ✅ 无孤儿 |
| 错误响应格式 | ✅ `{code:1501, message:"..."}` |

### 🐛 修复的关键 bug

1. **trending 响应 4s 慢** — 移除内嵌 LLM 调用,改用 `is_filtered=1` 列预过滤,响应降到 ~500ms
2. **trending 显示与 DB top-20 不一致** — trending SQL 增加 `WHERE p.is_filtered=1`,加 `is_filtered` 列并回填 361 帖 (298 pass / 63 reject)
3. **知乎 60 帖标题/摘要错位** — 改 `raw_summary = title[:200]` 在 upsert 时写入 + APScheduler `max_instances=1, coalesce=True` 防止并发覆盖

### 📊 已知限制

- OpenAPI rate-limit 表 (`api_keys`) 未启用 (单实例部署时不需要)
- Whisper 首次加载会下载 ~150MB 模型,推荐用 `WHISPER_MODEL=base` 或 `tiny` 减小体积
- 部分平台 (抖音 / 视频号) 字幕提取依赖 `yt-dlp` + Cookie,需自备

### 📦 部署

- 单实例后端 ~68MB RSS 常驻
- 数据库: SQLite WAL,1 万帖 / 月增长下无需维护
- 推荐: 4 vCPU / 2GB RAM (开 Whisper 时建议 4GB)

