"""统一字幕提取器
- 输入: 任意视频 URL 或 BV 号
- 输出: SRT 原文 + 格式化的 MD
- 支持平台:
  - B站 (opencli bilibili subtitle, 已登录 Chrome)
  - YouTube (opencli youtube transcript, 已登录 Chrome)
  - 抖音 (官方无字幕轨, 走 ASR 兜底, 暂提示)
  - 视频号 (完全封闭, 暂提示)
  - 其他 yt-dlp 通用兜底
"""
from __future__ import annotations
import os, re, json, time, subprocess, logging
from datetime import datetime
log = logging.getLogger("subtitle")

# ---- 平台识别 ----
PLATFORM_PATTERNS = [
    ("bilibili", r"bilibili\.com|b23\.tv|bv1[A-Za-z0-9]{9}|BV1[A-Za-z0-9]{9}"),
    ("youtube", r"youtube\.com|youtu\.be"),
    ("douyin", r"douyin\.com|iesdouyin\.com"),
    ("tiktok", r"tiktok\.com"),
    ("weixin_video", r"channels\.weixin\.qq\.com|video\.weixin\.qq\.com|mp\.weixin\.qq\.com"),
    ("xigua", r"ixigua\.com|xigua\.com"),
    ("kuaishou", r"kuaishou\.com|chenzhongtech\.com"),
    ("weibo", r"weibo\.com|weibo\.cn"),
]

def detect_platform(url: str) -> str:
    for slug, pat in PLATFORM_PATTERNS:
        if re.search(pat, url, re.IGNORECASE):
            return slug
    return "unknown"

def extract_bvid(url: str) -> str | None:
    """从 URL 或裸 BV 号中提取 bvid"""
    m = re.search(r"(BV1[A-Za-z0-9]{9})", url, re.IGNORECASE)
    if m: return m.group(1)
    # av 号也支持
    m = re.search(r"av(\d+)", url, re.IGNORECASE)
    if m: return f"av{m.group(1)}"
    return None

# ---- 字幕抓取 ----
def fetch_bilibili(bvid: str, lang: str = "zh-CN") -> dict:
    """B 站: opencli bilibili subtitle"""
    cp = subprocess.run(
        ["opencli", "bilibili", "subtitle", bvid, "--lang", lang, "-f", "json"],
        capture_output=True, text=True, timeout=120,
    )
    if cp.returncode != 0:
        raise RuntimeError(f"opencli bilibili 失败: {cp.stderr[:300]}")
    items = json.loads(cp.stdout) or []
    # 顺便拿视频元信息
    title, author, duration = fetch_bilibili_meta(bvid)
    return {
        "items": items,
        "raw_srt": items_to_srt(items),
        "title": title or bvid, "author": author or "B站用户", "duration": duration,
    }

def fetch_bilibili_meta(bvid: str) -> tuple:
    """拿 B 站视频元信息(标题/作者/时长)
    opencli 返回: [{field, value}, ...] 数组
    """
    try:
        cp = subprocess.run(
            ["opencli", "bilibili", "video", bvid, "-f", "json"],
            capture_output=True, text=True, timeout=30,
        )
        if cp.returncode == 0 and cp.stdout.strip():
            data = json.loads(cp.stdout)
            # opencli 格式: [{field, value}, ...]
            if isinstance(data, list) and data and isinstance(data[0], dict) and "field" in data[0]:
                meta = {it["field"]: it.get("value", "") for it in data}
                title = meta.get("title", "")
                author_raw = meta.get("author", "")
                # author 格式: "十万个挑战 (mid: 413486376)" → 取前半
                author = re.sub(r"\s*\(.*\)\s*$", "", author_raw)
                # duration 格式: "4m59s (299s)" → 解析为秒
                dur_str = meta.get("duration", "")
                m = re.search(r"\((\d+)s\)", dur_str)
                duration = int(m.group(1)) if m else 0
                return title, author, duration
            # 兼容 dict 格式
            if isinstance(data, list) and data: data = data[0]
            if isinstance(data, dict):
                return (data.get("title", ""), data.get("author", ""),
                        int(data.get("duration", 0)))
    except Exception as e:
        log.debug(f"bilibili meta 失败: {e}")
    return "", "", 0

def fetch_youtube(url: str, lang: str = "zh") -> dict:
    """YouTube: opencli youtube transcript
    注: opencli youtube transcript 已有, 返回 grouped / raw 两种模式
    """
    # 先尝试 raw 模式拿精确时间戳
    cp = subprocess.run(
        ["opencli", "youtube", "transcript", url, "--lang", lang, "--mode", "raw", "-f", "json"],
        capture_output=True, text=True, timeout=120,
    )
    if cp.returncode != 0:
        # 退化: 不指定语言
        cp = subprocess.run(
            ["opencli", "youtube", "transcript", url, "--mode", "raw", "-f", "json"],
            capture_output=True, text=True, timeout=120,
        )
    if cp.returncode != 0:
        raise RuntimeError(f"opencli youtube transcript 失败: {cp.stderr[:300]}")
    raw = cp.stdout.strip()
    # 解析 opencli 输出: 可能是 JSON 数组或带 segment 字段的对象
    items = _parse_youtube_transcript(raw)
    if not items:
        raise RuntimeError("YouTube 字幕解析为空")
    # 拿元信息
    title, author, duration = fetch_youtube_meta(url)
    return {
        "items": items,
        "raw_srt": items_to_srt(items),
        "title": title or "YouTube Video", "author": author or "YouTube",
        "duration": duration,
    }

def _parse_youtube_transcript(raw: str) -> list:
    """opencli youtube transcript 输出解析"""
    try:
        d = json.loads(raw)
    except Exception:
        log.error(f"youtube transcript 解析失败: {raw[:200]}")
        return []
    # 多种格式兼容
    if isinstance(d, list):
        return d
    if isinstance(d, dict):
        # 找 transcript 字段
        for key in ("transcript", "segments", "items", "data"):
            if key in d and isinstance(d[key], list):
                return d[key]
        # 整个 dict 当 items
        return [d]
    return []

def fetch_youtube_meta(url: str) -> tuple:
    """YouTube 视频元信息(同样适配 [{field, value}, ...] 格式)"""
    try:
        cp = subprocess.run(
            ["opencli", "youtube", "video", url, "-f", "json"],
            capture_output=True, text=True, timeout=30,
        )
        if cp.returncode == 0 and cp.stdout.strip():
            data = json.loads(cp.stdout)
            if isinstance(data, list) and data and isinstance(data[0], dict) and "field" in data[0]:
                meta = {it["field"]: it.get("value", "") for it in data}
                title = meta.get("title", "")
                author = meta.get("channel") or meta.get("uploader") or meta.get("author", "")
                # duration: "PT5M30S" 或 "5:30" 或秒数
                dur = meta.get("duration", 0)
                if isinstance(dur, str) and dur.startswith("PT"):
                    duration = parse_iso8601_duration(dur)
                else:
                    duration = int(dur) if str(dur).isdigit() else 0
                return title, author, duration
            if isinstance(data, list) and data: data = data[0]
            if isinstance(data, dict):
                return (
                    data.get("title", ""),
                    data.get("channel") or data.get("uploader") or data.get("author", ""),
                    int(data.get("duration") or data.get("lengthSeconds") or 0),
                )
    except Exception as e:
        log.debug(f"youtube meta 失败: {e}")
    return "", "", 0

def parse_iso8601_duration(s: str) -> int:
    """PT5M30S -> 330"""
    m = re.search(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", s)
    if not m: return 0
    h = int(m.group(1) or 0); mi = int(m.group(2) or 0); se = int(m.group(3) or 0)
    return h * 3600 + mi * 60 + se

def fetch_ytdlp(url: str) -> dict:
    """yt-dlp 通用兜底: 拉 srt 字幕"""
    import tempfile
    tmp = tempfile.mkdtemp(prefix="ytdlp_")
    try:
        cp = subprocess.run(
            ["yt-dlp", "--skip-download", "--write-auto-subs", "--write-subs",
             "--sub-langs", "zh-Hans,zh-CN,zh,en,en-US,en-GB",
             "--sub-format", "vtt/srt/best",
             "--convert-subs", "srt",
             "-o", os.path.join(tmp, "%(id)s.%(ext)s"),
             url],
            capture_output=True, text=True, timeout=180,
        )
        # 找生成的 srt
        srt_files = [f for f in os.listdir(tmp) if f.endswith(".srt")]
        if not srt_files:
            raise RuntimeError(f"yt-dlp 未能下载到字幕: {cp.stderr[:300]}")
        srt_path = os.path.join(tmp, srt_files[0])
        with open(srt_path, "r", encoding="utf-8", errors="ignore") as f:
            raw = f.read()
        items = srt_to_items(raw)
        # 拿视频元信息
        title, author, duration = "", "", 0
        try:
            cp2 = subprocess.run(
                ["yt-dlp", "-j", url],
                capture_output=True, text=True, timeout=30,
            )
            if cp2.returncode == 0 and cp2.stdout.strip().splitlines():
                info = json.loads(cp2.stdout.strip().splitlines()[-1])
                title = info.get("title", "")
                author = info.get("uploader") or info.get("channel", "")
                duration = int(info.get("duration") or 0)
        except Exception:
            pass
        return {
            "items": items,
            "raw_srt": raw,
            "title": title or url, "author": author or "Unknown",
            "duration": duration,
        }
    finally:
        # 不删 tmp 调试用,定时清理
        pass

def srt_to_items(srt_text: str) -> list:
    """SRT 原文 -> items 列表"""
    items = []
    blocks = re.split(r"\n\s*\n", srt_text.strip())
    for b in blocks:
        lines = b.strip().split("\n")
        if len(lines) < 2: continue
        # 第一行 index, 第二行时间
        time_line = None
        for ln in lines:
            if "-->" in ln:
                time_line = ln
                break
        if not time_line: continue
        m = re.match(r"([\d:,\.]+)\s*-->\s*([\d:,\.]+)", time_line)
        if not m: continue
        start = srt_time_to_sec(m.group(1))
        end = srt_time_to_sec(m.group(2))
        # 内容: 时间行之后的全部
        idx = lines.index(time_line) + 1
        content = "\n".join(lines[idx:]).strip()
        items.append({"from": start, "to": end, "content": content})
    return items

def srt_time_to_sec(s: str) -> float:
    """00:00:02,359 -> 2.359"""
    s = s.replace(",", ".").strip()
    parts = s.split(":")
    if len(parts) == 3:
        h, m, sec = parts
    elif len(parts) == 2:
        h, m, sec = 0, parts[0], parts[1]
    else:
        return 0.0
    try:
        return int(h) * 3600 + int(m) * 60 + float(sec)
    except Exception:
        return 0.0

def parse_time(v) -> float:
    """opencli 字幕时间字段可能是 "2.36s" / 2.36 / 2360ms"""
    if v is None: return 0.0
    if isinstance(v, (int, float)): return float(v)
    s = str(v).strip().lower().replace("s","").replace("ms","").strip()
    try: return float(s)
    except: return 0.0

def items_to_srt(items: list) -> str:
    """opencli json -> srt 文本"""
    out = []
    for i, it in enumerate(items, 1):
        s = fmt_srt_time(it.get("from"))
        e = fmt_srt_time(it.get("to"))
        c = (it.get("content") or "").strip()
        out.append(f"{i}\n{s} --> {e}\n{c}\n")
    return "\n".join(out)

def fmt_srt_time(sec) -> str:
    sec = parse_time(sec)
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = int(sec % 60)
    ms = int((sec - int(sec)) * 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

def fmt_md_time(sec) -> str:
    sec = parse_time(sec)
    h = int(sec // 3600)
    m = int(sec // 60) % 60
    s = int(sec) % 60
    return f"{h:02d}:{m:02d}:{s:02d}"

# ---- 格式化 Markdown ----
def to_markdown(items: list, meta: dict) -> str:
    """SRT items -> 美化 MD"""
    title = meta.get("title", "未命名视频")
    author = meta.get("author", "未知作者")
    platform = meta.get("platform", "未知")
    url = meta.get("url", "")
    duration = meta.get("duration", 0)
    dur_str = fmt_md_time(duration) if duration else "未知"
    fetched = datetime.now().strftime("%Y-%m-%d %H:%M")
    n = len(items)

    lines = [
        f"# {title}",
        "",
        f"> **平台**: {platform}  ",
        f"> **作者**: {author}  ",
        f"> **时长**: {dur_str}  ",
        f"> **字幕条数**: {n}  ",
        f"> **提取时间**: {fetched}  ",
        f"> **来源**: {url}",
        "",
        "---",
        "",
        "## 📝 字幕正文",
        "",
    ]
    if n == 0:
        lines.append("_该视频暂无字幕_")
        return "\n".join(lines)

    # 段落聚合 (按时间窗口分组, 每 60s 或 8 条一段)
    SEG = 8
    for i in range(0, n, SEG):
        seg = items[i:i+SEG]
        first = seg[0]
        last = seg[-1]
        t_start = fmt_md_time(first.get("from", 0))
        t_end = fmt_md_time(last.get("to", 0))
        lines.append(f"### {t_start} - {t_end}")
        lines.append("")
        for it in seg:
            content = (it.get("content") or "").strip()
            if not content: continue
            t = fmt_md_time(it.get("from", 0))
            # 短句直接接, 长句换行
            lines.append(f"- **{t}** {content}")
        lines.append("")
    return "\n".join(lines)

# ---- 主入口 ----
def extract(url: str, lang: str = "zh-CN") -> dict:
    """统一入口 - 任意视频 URL"""
    platform = detect_platform(url)
    log.info(f"subtitle extract: url={url[:60]} platform={platform} lang={lang}")
    try:
        if platform == "bilibili":
            bvid = extract_bvid(url) or url
            info = fetch_bilibili(bvid, lang)
            meta = {"title": info["title"], "author": info["author"],
                    "platform": "B站", "url": url, "duration": info["duration"]}
            md = to_markdown(info["items"], meta)
            return {"ok": True, "platform": "bilibili", "bvid": bvid,
                    "items": info["items"], "raw_srt": info["raw_srt"],
                    "markdown": md, "meta": meta}

        elif platform == "youtube":
            try:
                info = fetch_youtube(url, lang=lang.split("-")[0] if lang else "zh")
            except Exception as e1:
                log.warning(f"opencli youtube 失败, 退化 yt-dlp: {e1}")
                info = fetch_ytdlp(url)
            meta = {"title": info["title"], "author": info["author"],
                    "platform": "YouTube", "url": url, "duration": info["duration"]}
            md = to_markdown(info["items"], meta)
            return {"ok": True, "platform": "youtube",
                    "items": info["items"], "raw_srt": info["raw_srt"],
                    "markdown": md, "meta": meta}

        elif platform in ("douyin", "tiktok"):
            # 官方无字幕轨, 用 yt-dlp 试 (TikTok 国际版可能自动字幕)
            try:
                info = fetch_ytdlp(url)
            except Exception as e:
                return {"ok": False, "platform": platform, "url": url,
                        "error": f"抖音/TikTok 官方无字幕轨,且 yt-dlp 兜底失败: {e}"}
            meta = {"title": info["title"], "author": info["author"],
                    "platform": "抖音" if platform == "douyin" else "TikTok",
                    "url": url, "duration": info["duration"]}
            md = to_markdown(info["items"], meta)
            return {"ok": True, "platform": platform,
                    "items": info["items"], "raw_srt": info["raw_srt"],
                    "markdown": md, "meta": meta}

        elif platform == "weixin_video":
            return {"ok": False, "platform": platform, "url": url,
                    "error": "视频号 API 封闭,无法直接抓字幕。\n"
                             "替代方案: 在手机端录屏 → 提取音频 → 上传 Whisper ASR。\n"
                             "我们下一版将集成 Whisper,支持上传音视频自动转字幕。"}

        elif platform in ("xigua", "kuaishou", "weibo"):
            # 尝试 yt-dlp 通用兜底
            try:
                info = fetch_ytdlp(url)
                meta = {"title": info["title"], "author": info["author"],
                        "platform": {"xigua":"西瓜","kuaishou":"快手","weibo":"微博"}.get(platform, platform),
                        "url": url, "duration": info["duration"]}
                md = to_markdown(info["items"], meta)
                return {"ok": True, "platform": platform,
                        "items": info["items"], "raw_srt": info["raw_srt"],
                        "markdown": md, "meta": meta}
            except Exception as e:
                return {"ok": False, "platform": platform, "url": url,
                        "error": f"yt-dlp 兜底失败 (该平台可能不支持): {e}"}

        else:
            # 未识别平台,通用 yt-dlp 试
            try:
                info = fetch_ytdlp(url)
                meta = {"title": info["title"], "author": info["author"],
                        "platform": "未知", "url": url, "duration": info["duration"]}
                md = to_markdown(info["items"], meta)
                return {"ok": True, "platform": "unknown",
                        "items": info["items"], "raw_srt": info["raw_srt"],
                        "markdown": md, "meta": meta}
            except Exception as e:
                return {"ok": False, "platform": "unknown", "url": url,
                        "error": f"无法识别平台, yt-dlp 兜底失败: {e}"}
    except Exception as e:
        log.error(f"extract 异常: {e}")
        return {"ok": False, "platform": platform, "url": url, "error": str(e)}

