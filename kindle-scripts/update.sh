#!/bin/sh
# Name: Kindle Dashboard
# Author: dungaipro2025
# DontUseFBInk
# ============================================================
# update.sh
# Script tự động cập nhật dashboard trên Kindle PPW3 (WinterBreak)
#
# Có thể chạy theo 2 cách:
#   1. Copy vào /mnt/us/documents/update.sh (hiện như Scriptlet ở Library, bấm để chạy tay)
#   2. Copy vào /mnt/us/extensions/dashboard/update.sh + chạy qua crontab
# ============================================================

# ── CẤU HÌNH ────────────────────────────────────────────────────────────────
GITHUB_USER="dungaipro2025"
REPO_NAME="kindle-dashboard"
IMAGE_URL="https://${GITHUB_USER}.github.io/${REPO_NAME}/output/dashboard.png"

# Tìm FBInk (WinterBreak đặt sẵn ở /mnt/us/libkh/bin/fbink)
FBINK=""
for p in /mnt/us/libkh/bin/fbink /usr/bin/fbink /mnt/us/fbink; do
    if [ -x "$p" ]; then
        FBINK="$p"
        break
    fi
done

if [ -z "$FBINK" ]; then
    exit 1
fi

TMP_DIR="/tmp/kindle_dashboard"
IMG_FILE="${TMP_DIR}/dashboard.png"
REFRESH_COUNTER_FILE="${TMP_DIR}/refresh_count"
FULL_REFRESH_EVERY=10

mkdir -p "$TMP_DIR"
log() { echo "[$(date '+%H:%M:%S')] $1" >> "${TMP_DIR}/dashboard.log" 2>&1; }

log "=== Bắt đầu cập nhật dashboard ==="

# ── BẬT WiFi ────────────────────────────────────────────────────────────────
log "Bật WiFi..."
lipc-set-prop com.lab126.wifid enable 1
sleep 8

# Kiểm tra kết nối
if ! wget -q --spider "http://www.gstatic.com/generate_204" 2>/dev/null; then
    log "CẢNH BÁO: Không có kết nối mạng."
    lipc-set-prop com.lab126.wifid enable 0
    exit 1
fi

# ── TẢI ẢNH ─────────────────────────────────────────────────────────────────
log "Tải ảnh dashboard từ GitHub Pages..."
if wget -q --timeout=15 --tries=2 \
    --header="Cache-Control: no-cache" \
    "$IMAGE_URL" -O "${IMG_FILE}.tmp"; then
    mv "${IMG_FILE}.tmp" "$IMG_FILE"
    log "Tải ảnh thành công: $(wc -c < "$IMG_FILE") bytes"
else
    log "LỖI: Không tải được ảnh."
    lipc-set-prop com.lab126.wifid enable 0
    exit 1
fi

# ── TẮT WiFi NGAY SAU KHI TẢI XONG ─────────────────────────────────────────
log "Tắt WiFi..."
lipc-set-prop com.lab126.wifid enable 0

# ── HIỂN THỊ ẢNH ─────────────────────────────────────────────────────────────
COUNTER=0
if [ -f "$REFRESH_COUNTER_FILE" ]; then
    COUNTER=$(cat "$REFRESH_COUNTER_FILE")
fi
COUNTER=$((COUNTER + 1))

if [ "$COUNTER" -ge "$FULL_REFRESH_EVERY" ]; then
    log "Full refresh xóa ghosting..."
    echo "" | "$FBINK" -c -f
    sleep 1
    COUNTER=0
fi

echo "$COUNTER" > "$REFRESH_COUNTER_FILE"

log "Hiển thị ảnh lên màn hình E-ink..."
"$FBINK" -c -f -g "file=${IMG_FILE},w=1072,h=1448"

log "=== Cập nhật hoàn tất ==="
