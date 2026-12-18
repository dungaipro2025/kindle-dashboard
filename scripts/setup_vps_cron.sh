#!/usr/bin/env bash
# Cài cron job trên Linux VPS để tự động đồng bộ Antigravity Quota mỗi 30 phút.
# Yêu cầu trên VPS:
#   1. Đã cài & đăng nhập `agy` (`curl -fsSL https://antigravity.google/cli/install.sh | bash`)
#   2. Có Python 3.8+ (chỉ dùng thư viện chuẩn, không cần pip install)
#   3. Đặt GITHUB_TOKEN trong ~/.kindle-dashboard.env (khuyến nghị) hoặc cấu hình git credential sẵn.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
SYNC_SCRIPT="$REPO_ROOT/scripts/sync_quota.py"
LOG_FILE="$REPO_ROOT/scripts/sync_quota.log"
PYTHON_BIN="$(command -v python3 || command -v python)"

if [ -z "$PYTHON_BIN" ]; then
  echo "Không tìm thấy python3 trên máy." >&2
  exit 1
fi

chmod +x "$SYNC_SCRIPT"

CRON_LINE="*/30 * * * * cd \"$REPO_ROOT\" && PATH=\"\$HOME/.local/bin:/usr/local/bin:/usr/bin:/bin\" \"$PYTHON_BIN\" \"$SYNC_SCRIPT\" >> \"$LOG_FILE\" 2>&1"
TAG="# kindle-dashboard-quota-sync"

TMP_CRON="$(mktemp)"
crontab -l 2>/dev/null | grep -v "$TAG" | grep -v "$SYNC_SCRIPT" > "$TMP_CRON" || true
echo "$CRON_LINE $TAG" >> "$TMP_CRON"
crontab "$TMP_CRON"
rm -f "$TMP_CRON"

echo "✅ Đã cài cron đồng bộ quota mỗi 30 phút:"
echo "   $CRON_LINE"
echo ""
echo "Gợi ý: tạo ~/.kindle-dashboard.env chứa:"
echo "  GITHUB_TOKEN=github_pat_..."
echo "  GITHUB_REPO=dungaipro2025/kindle-dashboard"
