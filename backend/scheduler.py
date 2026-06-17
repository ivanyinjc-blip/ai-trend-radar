"""APScheduler 定时任务调度器"""
from __future__ import annotations
import os, time, json, logging, threading
from datetime import datetime
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger
log = logging.getLogger("scheduler")

_scheduler = None
_lock = threading.Lock()
_history = []  # 最近 50 条

def _record(ok, summary):
    _history.insert(0, {"time": datetime.utcnow().isoformat()[:19], "ok": ok, "summary": summary})
    while len(_history) > 50: _history.pop()

def collect_all_job():
    """全部采集器跑一轮"""
    from collectors.runner import run_all
    from collectors.registry import all_collectors
    log.info("调度: 全部采集器开始")
    t0 = time.time()
    slugs = [c.slug for c in all_collectors() if c.enabled]
    results = []
    for slug in slugs:
        try:
            r = run_all(slug) if False else None  # 单个走 run
            from collectors.runner import run
            r = run(slug)
            if r.get("ok"):
                results.append(f"{slug}=✓{r.get('fetched',0)}")
            else:
                results.append(f"{slug}=✗{r.get('error','?')[:30]}")
        except Exception as e:
            results.append(f"{slug}=ERR")
    summary = f"采集 {len(slugs)} 平台 · {int((time.time()-t0)*1000)}ms · " + " ".join(results[:5])
    _record(True, summary)
    log.info(summary)

def enrich_job(limit=30):
    """摘要补全"""
    from llm.batch import enrich_posts
    log.info("调度: 摘要补全")
    try:
        r = enrich_posts(limit=limit)
        summary = f"摘要 {r.get('processed',0)} 条 · ok={r.get('ok',0)} fail={r.get('fail',0)}"
        _record(True, summary)
        log.info(summary)
    except Exception as e:
        _record(False, f"摘要失败: {e}")
        log.error(f"摘要失败: {e}")

# 记录上次处理的 post id,只关联新增
_topic_link_state = {"since_id": 0}

def link_topics_job():
    """新帖子自动关联到 topics (基于关键词+category 兜底)"""
    from topic_linker import link_new_posts
    import os as _os
    db = _os.getenv("TR_DB_PATH", "/tmp/trend-radar-real/trendradar.db")
    try:
        mx = link_new_posts(db, since_id=_topic_link_state["since_id"])
        prev = _topic_link_state["since_id"]
        if mx > prev:
            _topic_link_state["since_id"] = mx
            summary = f"话题关联: since_id {prev}→{mx}"
        else:
            summary = f"话题关联: 无新帖 (since_id={prev})"
        _record(True, summary)
        log.info(summary)
    except Exception as e:
        _record(False, f"话题关联失败: {e}")
        log.error(f"话题关联失败: {e}")

def get_scheduler():
    global _scheduler
    if _scheduler is None:
        _scheduler = BackgroundScheduler(daemon=True, timezone="UTC")
    return _scheduler

def start():
    with _lock:
        s = get_scheduler()
        if s.running:
            return {"ok": True, "msg": "已在运行"}
        # 移除已有 jobs 避免重复
        for j in list(s.get_jobs()):
            s.remove_job(j.id)
        # 30 分钟一次全量采集 (max_instances=1 防止并发覆盖)
        s.add_job(collect_all_job, IntervalTrigger(minutes=30),
                  id="collect_all", name="全量采集",
                  replace_existing=True, max_instances=1, coalesce=True)
        # 10 分钟一次摘要补全(10 条)
        s.add_job(lambda: enrich_job(10), IntervalTrigger(minutes=10),
                  id="enrich", name="摘要补全",
                  replace_existing=True, max_instances=1, coalesce=True)
        # 5 分钟一次话题关联 (紧跟采集)
        s.add_job(link_topics_job, IntervalTrigger(minutes=5),
                  id="link_topics", name="话题关联",
                  replace_existing=True, max_instances=1, coalesce=True)
        s.start()
        log.info("调度器已启动")
        return {"ok": True, "msg": "已启动"}

def stop():
    with _lock:
        s = get_scheduler()
        if not s.running:
            return {"ok": True, "msg": "已停止"}
        s.shutdown(wait=False)
        log.info("调度器已停止")
        return {"ok": True, "msg": "已停止"}

def status():
    s = get_scheduler()
    jobs = []
    for j in s.get_jobs():
        jobs.append({
            "id": j.id, "name": j.name,
            "trigger": str(j.trigger),
            "next_run": j.next_run_time.isoformat()[:19] if j.next_run_time else None,
        })
    return {
        "running": s.running,
        "jobs_count": len(jobs),
        "jobs": jobs,
        "next_run": jobs[0]["next_run"] if jobs else None,
        "history": _history[:20],
    }

def trigger_now():
    """立即跑一次"""
    threading.Thread(target=collect_all_job, daemon=True).start()
    return {"ok": True, "msg": "已触发"}
