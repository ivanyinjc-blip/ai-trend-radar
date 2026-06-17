#!/bin/bash
PROJECT_DIR="/mnt/e/claude code/信息雷达网站/code/trend-radar"
export TR_DB_PATH="/mnt/e/claude code/信息雷达网站/data/trendradar.db"
export OPENAPI_RATE_PER_MIN="${OPENAPI_RATE_PER_MIN:-1000}"
echo "════════════════════════════════════════════"
echo " AI Trend Radar — 启动"
echo " 项目:  $PROJECT_DIR"
echo " 数据库: $TR_DB_PATH"
echo " 后端:   http://127.0.0.1:8000"
echo " 前端:   http://127.0.0.1:8080"
echo "════════════════════════════════════════════"
pkill -f "uvicorn main:app" 2>/dev/null
pkill -f "http.server 8080" 2>/dev/null
sleep 1
cd "$PROJECT_DIR/backend"
nohup python3 -m uvicorn main:app --host 0.0.0.0 --port 8000 --log-level warning \
  > "$PROJECT_DIR/logs/uvicorn.log" 2>&1 &
disown
echo "  ✓ 后端"
cd "$PROJECT_DIR/frontend"
nohup python3 -m http.server 8080 > "$PROJECT_DIR/logs/frontend.log" 2>&1 &
disown
echo "  ✓ 前端"
sleep 2
echo ""
echo "  healthz: $(curl -s http://127.0.0.1:8000/healthz)"
echo "  前端:    $(curl -s -o /dev/null -w 'status=%{http_code} size=%{size_download}B' http://127.0.0.1:8080/)"
echo ""
echo "  按 Ctrl+C 关闭窗口 = 停服务"
echo "  要彻底停:  pkill -f uvicorn; pkill -f http.server"
