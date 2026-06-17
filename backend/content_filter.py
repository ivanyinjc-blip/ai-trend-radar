"""内容过滤器:不相关类别(体育/娱乐/游戏/...)直接拒绝入库
策略:黑名单关键词 (高置信, 立刻拒绝) + AI 二次判定 (待定, 不在本期)
"""
from __future__ import annotations
import re, logging
log = logging.getLogger("content_filter")

# 强黑名单 (任一命中就拒)
HARD_DENY = [
    # 娱乐 / 明星 / 影视
    r"明星八卦", r"娱乐头条", r"狗仔", r"绯闻", r"离婚", r"出轨", r"塌房",
    r"饭圈", r"应援", r"粉圈", r"爱豆", r"偶像练习生", r"选秀",
    r"综艺", r"真人秀", r"明星", r"演员", r"歌手", r"出道", r"演唱会", r"粉丝见面",
    r"韩剧", r"日剧", r"美剧", r"国产剧", r"综艺大", r"选秀节", r"偶像剧",
    # 体育 (除电竞/AI 应用)
    r"世界杯", r"欧冠", r"nba 总决赛", r"cba 总决赛", r"英超", r"西甲", r"意甲", r"德甲", r"法甲",
    r"中超", r"奥运会", r"亚运会", r"残奥会", r"全运会", r"全明星", r"季后赛",
    r"篮球比赛", r"足球比赛", r"比赛直播", r"中超", r"国脚",
    # 游戏 (除 AI / coding 类)
    r"\b原神\b", r"\b崩铁\b", r"崩坏[：:]", r"星穹铁道", r"\b王者(荣耀)?\b", r"英雄联盟", r"\blol\b", r"dota2",
    r"和平精英", r"刺激战场", r"cf手游", r"梦幻西游", r"大话西游", r"阴阳师", r"\bff14\b", r"ffxiv",
    r"原神[抽卡角色]", r"鸣潮", r"绝区零", r"少女前线", r"碧蓝档案", r"蔚蓝档案",
    r"mc 红石", r"我的世界红石", r"原神玩家", r"原神up", r"原神主播",
    # 二次元/动画/纯娱乐
    r"动漫", r"番剧", r"新番", r"\banime\b", r"二次元", r"cosplay", r"cos 圈",
    r"\bjojo\b", r"\bnaruto\b", r"海贼王", r"龙珠超", r"咒术回战", r"鬼灭之刃", r"进击的巨人",
    r"\bjojo 黑帮摇", r"jojo立", r"jojo 梗", r"\bjojo 梗\b", r"jojo 替身", r"jojo 不灭钻",
    # 美食 / 旅游 / 萌宠 (除非是 AI 制作)
    r"美食探店", r"网红餐厅", r"小吃摊", r"深夜食堂", r"开箱美食", r"吃播",
    r"vlog 旅", r"vlog 美食", r"民宿", r"景点打卡", r"网红景点", r"环球旅行",
    r"猫猫", r"狗狗日常", r"萌宠", r"宠物日常", r"猫狗",
    # 情感 / 婆媳 / 家庭
    r"婆媳", r"婚姻", r"相亲", r"彩礼", r"出轨", r"小三", r"渣男", r"绿茶",
    r"高考加油", r"高考数学", r"高考英语", r"高考语文", r"高考冲刺",
    # 财经/股票 (非 AI 投研)
    r"a 股", r"a股", r"炒股", r"散户", r"涨停", r"跌停", r"k线", r"看盘",
    r"房价", r"二手房", r"新房", r"中介",
]

# 仅在非科技平台生效 (B站/知乎/小红书 热榜) - GitHub/AIbase/HN 永不拒
NONSENSE_PLATFORMS = {"bilibili", "weibo", "xiaohongshu", "zhihu"}

# 但保留白名单:即使命中黑名单,标题含这些就放行
WHITELIST = [
    r"\bai\b", r"大模型", r"llm", r"gpt", r"claude", r"deepseek", r"qwen",
    r"stable diffusion", r"midjourney", r"sora", r"agent", r"copilot", r"cursor",
    r"编程", r"开发", r"开源", r"github", r"hugging", r"transformer", r"diffusion",
    r"神经网络", r"机器学习", r"深度学习", r"显卡", r"gpu", r"评测",
    r"\bcode\b", r"\bcoding\b", r"程序员", r"算法",
]

_HARD_RE = [re.compile(p, re.IGNORECASE) for p in HARD_DENY]
_WHITE_RE = [re.compile(p, re.IGNORECASE) for p in WHITELIST]

def is_relevant(title: str, platform: str) -> bool:
    """True = 放行入库; False = 拒绝"""
    if platform not in NONSENSE_PLATFORMS:
        return True
    t = (title or "").strip()
    if not t:
        return False
    # 白名单先放
    for p in _WHITE_RE:
        if p.search(t): return True
    # 黑名单命中就拒
    for p in _HARD_RE:
        if p.search(t): return False
    # 都没命中 → 放行 (让 LLM 二判)
    return True

def reason(title: str, platform: str) -> str:
    if platform not in NONSENSE_PLATFORMS: return "tech-platform-passthrough"
    for p in _WHITE_RE:
        if p.search(title or ""): return f"whitelist:{p.pattern}"
    for p in _HARD_RE:
        if p.search(title or ""): return f"deny:{p.pattern}"
    return "pass-default"

# --- LLM 兜底 ---
_LLM_JUDGE = None
_LLM_ENABLED = True
def _get_judge():
    global _LLM_JUDGE
    if _LLM_JUDGE is None:
        try:
            from relevance_judge import Judge
            _LLM_JUDGE = Judge()
        except Exception as e:
            log.error(f"LLM 加载失败: {e}")
            _LLM_JUDGE = False
    return _LLM_JUDGE if _LLM_JUDGE else None

def is_relevant_with_llm(title: str, platform: str) -> bool:
    """三层判断:黑名单→拒 / 白名单→放 / 灰色→LLM"""
    if platform not in NONSENSE_PLATFORMS:
        return True
    t = (title or "").strip()
    if not t: return False
    for p in _WHITE_RE:
        if p.search(t): return True
    for p in _HARD_RE:
        if p.search(t): return False
    # 灰色地带,问 LLM
    j = _get_judge()
    if not j:
        return True  # 无 LLM 默认放
    res = j.judge([t])
    return bool(res[0]) if res else True

def is_relevant_batch(titles: list, platform: str) -> list:
    """批量判断 (避免逐条调 LLM)"""
    if platform not in NONSENSE_PLATFORMS:
        return [True] * len(titles)
    # 先过规则
    out = []
    gray = []
    gray_idx = []
    for i, t in enumerate(titles):
        t = (t or "").strip()
        if not t:
            out.append(False); continue
        whitelisted = False; denied = False
        for p in _WHITE_RE:
            if p.search(t): whitelisted = True; break
        if whitelisted:
            out.append(True); continue
        for p in _HARD_RE:
            if p.search(t): denied = True; break
        if denied:
            out.append(False); continue
        # 灰色
        out.append(None)  # 暂定
        gray.append(t)
        gray_idx.append(i)
    # 灰色批量调 LLM
    if gray:
        j = _get_judge()
        if j:
            res = j.judge(gray)
            for k, i in enumerate(gray_idx):
                out[i] = bool(res[k])
        else:
            for i in gray_idx:
                out[i] = True
    return out
