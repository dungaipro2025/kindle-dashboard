#!/bin/sh
# Name: Kindle Dashboard
# Author: dungaipro2025
# DontUseFBInk
# ============================================================
# update.sh — Test tai & hien thi dashboard 20 giay roi ve Library
# Log chi tiet luu tai: /mnt/us/dashboard.log
# ============================================================

IMAGE_URL="https://dungaipro2025.github.io/kindle-dashboard/output/dashboard.png"
LOG_FILE="/mnt/us/dashboard.log"
TMP_DIR="/tmp/kindle_dashboard"
IMG_FILE="${TMP_DIR}/dashboard.png"

mkdir -p "$TMP_DIR"
: > "$LOG_FILE"
log() { echo "[$(date '+%H:%M:%S')] $1" >> "$LOG_FILE" 2>&1; }

# Tim FBInk
FBINK=""
for p in /mnt/us/libkh/bin/fbink /usr/bin/fbink /mnt/us/fbink; do
    if [ -x "$p" ]; then
        FBINK="$p"
        break
    fi
done

if [ -z "$FBINK" ]; then
    log "LOI: Khong tim thay fbink"
    exit 1
fi

msg() {
    "$FBINK" -c -f -m -y 10 "$1" >/dev/null 2>&1
    log "$1"
}

log "=== Bat dau test Kindle Dashboard ==="
log "FBINK=$FBINK"
log "CURL=$(command -v curl 2>/dev/null) | WGET=$(command -v wget 2>/dev/null)"

# 1. Bat Wi-Fi
msg "1/3 Dang bat Wi-Fi..."
lipc-set-prop com.lab126.cmd wirelessEnable 1 >> "$LOG_FILE" 2>&1
lipc-set-prop com.lab126.wifid enable 1 >> "$LOG_FILE" 2>&1

# Cho Wi-Fi co ket noi (toi da 15 giay)
i=0
while [ $i -lt 15 ]; do
    if ip route 2>/dev/null | grep -q "default"; then
        break
    fi
    sleep 1
    i=$((i + 1))
done
log "Wi-Fi wait: ${i}s"

# 2. Tai anh
msg "2/3 Dang tai dashboard.png..."
DL_OK=0

# Thu curl truoc (ho tro HTTPS tot hon wget cua BusyBox)
CURL_BIN=""
for c in /mnt/us/libkh/bin/curl /usr/bin/curl curl; do
    if command -v "$c" >/dev/null 2>&1; then
        CURL_BIN="$c"
        break
    fi
done

if [ -n "$CURL_BIN" ]; then
    log "Dung curl: $CURL_BIN"
    if "$CURL_BIN" -fSLk --connect-timeout 15 --max-time 30 \
        -H "Cache-Control: no-cache" \
        "$IMAGE_URL" -o "${IMG_FILE}.tmp" >> "$LOG_FILE" 2>&1; then
        mv "${IMG_FILE}.tmp" "$IMG_FILE"
        DL_OK=1
    else
        log "curl that bai, ma loi=$?"
    fi
fi

# Fallback sang wget neu curl that bai
if [ "$DL_OK" -eq 0 ]; then
    log "Thu wget..."
    if wget -q "$IMAGE_URL" -O "${IMG_FILE}.tmp" >> "$LOG_FILE" 2>&1; then
        mv "${IMG_FILE}.tmp" "$IMG_FILE"
        DL_OK=1
    else
        log "wget that bai, ma loi=$?"
    fi
fi

# Tat Wi-Fi sau khi tai
lipc-set-prop com.lab126.cmd wirelessEnable 0 >> "$LOG_FILE" 2>&1

if [ "$DL_OK" -eq 0 ] || [ ! -s "$IMG_FILE" ]; then
    msg "LOI TAI ANH! Xem /mnt/us/dashboard.log"
    sleep 5
    exit 1
fi

SIZE=$(wc -c < "$IMG_FILE")
log "Tai thanh cong: ${SIZE} bytes"

# 3. Hien thi anh len man hinh
"$FBINK" -c -f -g "file=${IMG_FILE},w=1072,h=1448" >> "$LOG_FILE" 2>&1
log "Da ve anh len man hinh. Giu 20 giay..."

# Giu man hinh 20 giay de xem (neu thoat ngay, giao dien Kindle se ve de len)
sleep 20
log "=== Ket thuc test ==="
