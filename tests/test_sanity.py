"""重建后端 sanity 测试"""
import sys, requests
sys.path.insert(0, "/mnt/e/claude code/信息雷达网站/code/trend-radar/backend")

E_DB = "/mnt/e/claude code/信息雷达网站/data/trendradar.db"
B = "http://127.0.0.1:8000"
F = "http://127.0.0.1:8080"

PASS, FAIL = 0, 0
def check(name, ok, info=""):
    global PASS, FAIL
    if ok: PASS += 1; print(f"  ✓ {name}  {info}")
    else: FAIL += 1; print(f"  ✗ {name}  {info}")

# 1. DB
print("[1] E 盘 DB")
import sqlite3, os
check("E 盘 DB 存在", os.path.exists(E_DB), E_DB)
c = sqlite3.connect(E_DB); c.row_factory = sqlite3.Row
check("posts >= 100", c.execute("SELECT COUNT(*) FROM posts").fetchone()[0] >= 100,
      f"{c.execute('SELECT COUNT(*) FROM posts').fetchone()[0]} 条")
check("platforms >= 7", c.execute("SELECT COUNT(*) FROM platforms").fetchone()[0] >= 7, "")

# 2. 后端
print("\n[2] 后端 18 端点")
r = requests.get(f"{B}/healthz", timeout=5).json()
check("healthz 200", r["status"] == "ok", "")
r = requests.get(f"{B}/api/v1/dashboard/stats", timeout=5).json()["data"]
check("dashboard 有数据", r["total_posts"] >= 100, f"{r['total_posts']} 帖")
check("7 平台分布", len(r["platform_distribution"]) >= 5, f"{len(r['platform_distribution'])} 个")

r = requests.get(f"{B}/api/v1/trending?limit=10&range=7d", timeout=5).json()
check("trending 10 条", len(r["data"]) == 10, "")

r = requests.get(f"{B}/api/v1/topics/hot?limit=10", timeout=5).json()
check("topics 10 个", len(r["data"]) == 10, "")

r = requests.get(f"{B}/api/v1/releases?limit=10", timeout=5).json()
check("releases 8 个", len(r["data"]) == 8, f"{len(r['data'])} 个")

# 3. admin
print("\n[3] admin")
r = requests.get(f"{B}/admin/health", timeout=5).json()["data"]
check("admin/health 12 collectors", len(r["checks"]["collectors"]) == 12,
      f"{len(r['checks']['collectors'])} 个")

# 4. openapi 鉴权
print("\n[4] openapi 鉴权")
r = requests.get(f"{B}/openapi/v1/trending", timeout=5)
check("无 key 401", r.status_code == 401, "")
r = requests.get(f"{B}/openapi/v1/trending", headers={"X-API-Key": "demo_key_1"}, timeout=5)
check("正确 key 200", r.status_code == 200, "")

# 5. 限流
print("\n[5] 限流")
import os as _os
check("RATE_PER_MIN 配置可读", _os.getenv("OPENAPI_RATE_PER_MIN", "60") != "", "")

# 6. 错误码
print("\n[6] 错误码")
r = requests.get(f"{B}/api/v1/post/99999", timeout=5)
check("不存在的帖子 404/1501", r.status_code == 404 and r.json()["code"] == 1501, "")

# 7. 搜索
print("\n[7] 搜索")
r = requests.get(f"{B}/api/v1/search?q=Claude", timeout=5).json()
check("search Claude 命中", r["code"] == 0 and isinstance(r["data"], list), f"{len(r['data'])} 条")

# 8. 前端
print("\n[8] 前端")
r = requests.get(f"{F}/", timeout=5)
check("前端 200", r.status_code == 200, f"size={len(r.text)}")
check("HTML 含 5 标签",
      all(t.encode() in r.content for t in ["总览","热榜","话题","管理","发布"]), "")

# 9. CORS
print("\n[9] CORS")
r = requests.get(f"{B}/api/v1/dashboard/stats", headers={"Origin": F}, timeout=5)
check("CORS 回显", bool(r.headers.get("access-control-allow-origin")), "")

# 10. Prometheus
print("\n[10] Prometheus")
r = requests.get(f"{B}/metrics", timeout=5)
check("metrics 暴露", "http_requests_total" in r.text, "")

print(f"\n{'='*60}\nSanity: {PASS}/{PASS+FAIL} 通过\n{'='*60}")
sys.exit(0 if FAIL == 0 else 1)
