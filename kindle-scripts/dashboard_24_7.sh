#!/bin/sh
# Name: Dashboard 24/7
# Author: dungaipro2025
# DontUseFBInk
# ============================================================
# dashboard_24_7.sh
# Che do treo ban 24/7:
#   - Khong chinh den man hinh (giu nguyen muc den anh da chon trong Library)
#   - Dung giao dien Kindle, tat screensaver, tu cap nhat moi 1 tieng
#   - BAM NUT NGUON 1 CAI de thoat va bat lai Library!
# ============================================================

LOG_FILE="/mnt/us/dashboard_24_7.log"
TMP_DIR="/tmp/kindle_dashboard"
WORKER="/tmp/kindle_dashboard_worker.sh"

mkdir -p "$TMP_DIR"
: > "$LOG_FILE"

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

# Tim thiet bi nut nguon trong /proc/bus/input/devices (PPW3: max77696-onkey)
PWR_DEV=$(awk '
    /^N: Name=/ { is_pwr = ($0 ~ /onkey|power|gpio-keys|bd718|max77696|mxckpd/i) }
    /^H: Handlers=/ && is_pwr {
        for (i=1; i<=NF; i++) {
            if ($i ~ /^event[0-9]+$/) { print "/dev/input/" $i; exit }
        }
    }
' /proc/bus/input/devices 2>/dev/null)

log "Worker khoi dong (FBINK=$FBINK, CURL=$CURL_BIN, PWR_DEV=$PWR_DEV)"

# Cho 2 giay roi tat GUI Kindle & tat screensaver (GIU NGUYEN muc den man hinh)
sleep 2
lipc-set-prop com.lab126.powerd preventScreenSaver 1 >> "$LOG_FILE" 2>&1
stop framework >> "$LOG_FILE" 2>&1 || true
stop lab126_gui >> "$LOG_FILE" 2>&1 || true
sleep 2

# Vong lap cap nhat anh chay nen
(
    COUNTER=0
    while true; do
        log "--- Chu ky cap nhat ---"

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

        lipc-set-prop com.lab126.cmd wirelessEnable 0 >> "$LOG_FILE" 2>&1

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
) &
LOOP_PID=$!
log "Vong lap chay voi PID=$LOOP_PID"

# Cho tin hieu bam nut nguon de thoat ve Library
if [ -n "$PWR_DEV" ] && [ -c "$PWR_DEV" ]; then
    log "Dang lang nghe nut nguon tren $PWR_DEV..."
    dd if="$PWR_DEV" bs=16 count=1 >/dev/null 2>&1
else
    log "Khong thay PWR_DEV, dung lipc-wait-event..."
    lipc-wait-event -m com.lab126.powerd goingToScreenSaver,outOfScreenSaver 2>/dev/null | head -n 1 >/dev/null
fi

log "Da nhan bam nut nguon! Dang tat Dashboard va bat lai Library..."

# Dung vong lap cap nhat & tat Wi-Fi neu dang bat
kill "$LOOP_PID" 2>/dev/null || true
pkill -P "$LOOP_PID" 2>/dev/null || true
lipc-set-prop com.lab126.cmd wirelessEnable 0 >> "$LOG_FILE" 2>&1

sleep 1
"$FBINK" -c -f -m -y 10 "Dang quay ve Library..." >/dev/null 2>&1

# Bat lai screensaver & giao dien Kindle
lipc-set-prop com.lab126.powerd preventScreenSaver 0 >> "$LOG_FILE" 2>&1
lipc-set-prop com.lab126.powerd wakeUp 1 >> "$LOG_FILE" 2>&1 || true
start framework >> "$LOG_FILE" 2>&1 || true
start lab126_gui >> "$LOG_FILE" 2>&1 || true

log "Da bat lai Library!"
EOF

chmod +x "$WORKER"
nohup sh "$WORKER" >/dev/null 2>&1 &
