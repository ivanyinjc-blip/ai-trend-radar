"""Whisper ASR 引擎 - 视频号/抖音等无字幕的兜底
- 输入: 视频/音频文件 (mp4/mp3/wav/m4a/...)
- 输出: SRT 字幕
- 策略: ffmpeg 抽音 → faster-whisper 转写 → SRT
"""
from __future__ import annotations
import os, re, json, time, subprocess, tempfile, logging
from datetime import datetime
log = logging.getLogger("asr")

# faster-whisper: 比 openai-whisper 快 4x, 内存低
# 模型: tiny(39M) | base(74M) | small(244M) | medium(769M) | large-v3(1.5G)
DEFAULT_MODEL = os.getenv("WHISPER_MODEL", "base")
DEFAULT_DEVICE = os.getenv("WHISPER_DEVICE", "cpu")
DEFAULT_COMPUTE = os.getenv("WHISPER_COMPUTE", "int8")  # cpu int8 最快

_whisper_model = None
_whisper_checked = False
_whisper_available = False

def is_available() -> bool:
    """检查 faster-whisper 是否可用 (延迟 import)"""
    global _whisper_checked, _whisper_available
    if _whisper_checked:
        return _whisper_available
    _whisper_checked = True
    try:
        import faster_whisper  # noqa
        _whisper_available = True
    except ImportError:
        _whisper_available = False
        log.warning("faster-whisper 未安装, ASR 不可用。安装: pip install faster-whisper")
    return _whisper_available

def _get_model():
    """懒加载,首次调时下载"""
    if not is_available():
        raise ImportError(
            "faster-whisper 未安装,无法进行 ASR。\n"
            "请运行: pip install faster-whisper\n"
            "(首次会下载 ~150MB 模型,需 1-2 分钟)"
        )
    global _whisper_model
    if _whisper_model is None:
        from faster_whisper import WhisperModel
        log.info(f"加载 Whisper 模型: {DEFAULT_MODEL}")
            _whisper_model = WhisperModel(DEFAULT_MODEL, device=DEFAULT_DEVICE, compute_type=DEFAULT_COMPUTE)
            log.info("Whisper 模型就绪")
        except ImportError:
            log.error("faster-whisper 未安装, pip install faster-whisper")
            raise
    return _whisper_model

def extract_audio(video_path: str, out_path: str = None) -> str:
    """ffmpeg 抽音频 (16kHz mono wav)"""
    if not out_path:
        base = os.path.splitext(os.path.basename(video_path))[0]
        out_path = os.path.join(tempfile.gettempdir(), f"{base}_16k.wav")
    cmd = [
        "ffmpeg", "-y", "-i", video_path,
        "-vn", "-ar", "16000", "-ac", "1", "-f", "wav",
        out_path
    ]
    cp = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    if cp.returncode != 0:
        raise RuntimeError(f"ffmpeg 抽音失败: {cp.stderr[:300]}")
    if not os.path.exists(out_path):
        raise RuntimeError(f"输出文件不存在: {out_path}")
    return out_path

def transcribe_file(audio_path: str, lang: str = "zh", beam_size: int = 5) -> list:
    """返回 items 列表 [{from, to, content}]"""
    model = _get_model()
    segments, info = model.transcribe(
        audio_path, language=lang if lang else None,
        beam_size=beam_size, vad_filter=True,
    )
    items = []
    for seg in segments:
        items.append({
            "from": round(seg.start, 2),
            "to": round(seg.end, 2),
            "content": seg.text.strip(),
        })
    log.info(f"ASR 完成: {len(items)} 段, lang={info.language}, prob={info.language_probability:.2f}")
    return items

def transcribe_video(video_path: str, lang: str = "zh") -> dict:
    """主入口: 视频/音频 → 字幕"""
    if not os.path.exists(video_path):
        raise FileNotFoundError(f"文件不存在: {video_path}")
    log.info(f"开始 ASR: {video_path} (size={os.path.getsize(video_path)} bytes)")
    t0 = time.time()
    # 1. 抽音
    audio = extract_audio(video_path)
    log.info(f"  抽音完成 ({time.time()-t0:.1f}s): {audio}")
    # 2. 转写
    items = transcribe_file(audio, lang=lang)
    cost = time.time() - t0
    log.info(f"ASR 全部完成: {cost:.1f}s, {len(items)} 段")
    # 3. 清理
    try: os.remove(audio)
    except: pass
    # 4. 算时长
    duration = items[-1]["to"] if items else 0
    return {
        "items": items,
        "raw_srt": items_to_srt(items),
        "duration": duration,
        "cost_sec": round(cost, 1),
    }

def items_to_srt(items: list) -> str:
    out = []
    for i, it in enumerate(items, 1):
        s = fmt_srt_time(it.get("from", 0))
        e = fmt_srt_time(it.get("to", 0))
        c = (it.get("content") or "").strip()
        out.append(f"{i}\n{s} --> {e}\n{c}\n")
    return "\n".join(out)

def fmt_srt_time(sec) -> str:
    sec = float(sec or 0)
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = int(sec % 60)
    ms = int((sec - int(sec)) * 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
