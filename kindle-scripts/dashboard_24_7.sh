#!/bin/sh
# Name: Dashboard 24/7
# Author: dungaipro2025
# DontUseFBInk
# ============================================================
# dashboard_24_7.sh
# Che do treo ban 24/7: dung giao dien Kindle, giu man hinh luon hien
# va tu dong cap nhat anh moi moi 1 tieng.
#
# Cach thoat ve Kindle binh thuong bat ky luc nao:
#   Nhan giu nut nguon ~10 giay -> chon Restart (hoac giu 40 giay).
# ============================================================

IMAGE_URL="https://dungaipro2025.github.io/kindle-dashboard/output/dashboard.png"
LOG_FILE="/mnt/us/dashboard_24_7.log"
TMP_DIR="/tmp/kindle_dashboard"
IMG_FILE="${TMP_DIR}/dashboard.png"
WORKER="/tmp/kindle_dashboard_worker.sh"
REFRESH_INTERVAL=3600   # 3600 giay = 1 tieng
FULL_REFRESH_EVERY=10

mkdir -p "$TMP_DIR"
: > "$LOG_FILE"

# Tao script worker chay doc lap de khong bi chet khi stop framework
cat << 'EOF' > "$WORKER"
#!/bin/sh
trap '' HUP TERM

IMAGE_URL="https://dungaipro2025.github.io/kindle-dashboard/output/dashboard.png"
LOG_FILE="/mnt/us/dashboard_24_7.log"
TMP_DIR="/tmp/kindle_dashboard"
IMG_FILE="${TMP_DIR}/dashboard.png"
REFRESH_INTERVAL=3600
FULL_REFRESH_EVERY=10

log() { echo "[$(date '+%Y-%m-%d %H:%M:%S')] $1" >> "$LOG_FILE" 2>&1; }

FBINK=""
for p in /mnt/us/libkh/bin/fbink /usr/bin/fbink /mnt/us/fbink; do
    if [ -x "$p" ]; then
        FBINK="$p"
        break
    fi
done

CURL_BIN=""
for c in /mnt/us/libkh/bin/curl /usr/bin/curl curl; do
    if command -v "$c" >/dev/null 2>&1; then
        CURL_BIN="$c"
        break
    fi
done

log "Worker khoi dong (FBINK=$FBINK, CURL=$CURL_BIN)"

# Cho 2 giay roi tat GUI Kindle, tat screensaver & tat den nen tiet kiem pin
sleep 2
lipc-set-prop com.lab126.powerd preventScreenSaver 1 >> "$LOG_FILE" 2>&1
lipc-set-prop com.lab126.powerd flIntensity 0 >> "$LOG_FILE" 2>&1
stop framework >> "$LOG_FILE" 2>&1 || true
stop lab126_gui >> "$LOG_FILE" 2>&1 || true
sleep 2

COUNTER=0

while true; do
    log "--- Chu ky cap nhat ---"

    # 1. Bat Wi-Fi
    lipc-set-prop com.lab126.cmd wirelessEnable 1 >> "$LOG_FILE" 2>&1
    lipc-set-prop com.lab126.wifid enable 1 >> "$LOG_FILE" 2>&1

    i=0
    while [ $i -lt 15 ]; do
        if ip route 2>/dev/null | grep -q "default"; then
            break
        fi
        sleep 1
        i=$((i + 1))
    done

    # 2. Tai anh
    DL_OK=0
    if [ -n "$CURL_BIN" ]; then
        if "$CURL_BIN" -fSLk --connect-timeout 15 --max-time 30 \
            -H "Cache-Control: no-cache" \
            "$IMAGE_URL" -o "${IMG_FILE}.tmp" >> "$LOG_FILE" 2>&1; then
            mv "${IMG_FILE}.tmp" "$IMG_FILE"
            DL_OK=1
        fi
    fi

    if [ "$DL_OK" -eq 0 ]; then
        if wget -q "$IMAGE_URL" -O "${IMG_FILE}.tmp" >> "$LOG_FILE" 2>&1; then
            mv "${IMG_FILE}.tmp" "$IMG_FILE"
            DL_OK=1
        fi
    fi

    # 3. Tat Wi-Fi ngay de tiet kiem pin
    lipc-set-prop com.lab126.cmd wirelessEnable 0 >> "$LOG_FILE" 2>&1

    # 4. Ve len man hinh
    if [ "$DL_OK" -eq 1 ] && [ -s "$IMG_FILE" ]; then
        COUNTER=$((COUNTER + 1))
        if [ "$COUNTER" -ge "$FULL_REFRESH_EVERY" ]; then
            echo "" | "$FBINK" -c -f >/dev/null 2>&1
            sleep 1
            COUNTER=0
        fi
        "$FBINK" -c -f -g "file=${IMG_FILE},w=1072,h=1448" >> "$LOG_FILE" 2>&1
        log "Cap nhat OK ($(wc -c < "$IMG_FILE") bytes)"
    else
        log "Loi tai anh, thu lai sau ${REFRESH_INTERVAL}s"
    fi

    sleep "$REFRESH_INTERVAL"
done
EOF

chmod +x "$WORKER"
nohup sh "$WORKER" >/dev/null 2>&1 &
