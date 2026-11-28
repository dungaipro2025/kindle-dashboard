#!/bin/sh
# Vòng lặp dashboard (bản nâng cấp cho PPW3 5.16.2.1.1):
#   bật Wi-Fi → tải PNG (curl -fSLk) → hiển thị bằng FBInk → tắt Wi-Fi → ngủ sâu RTC → lặp lại.
# Thoát: bấm nút nguồn 1 lần (dự phòng: giữ ~40 giây để khởi động lại).
# Không thay đổi đèn màn hình — giữ nguyên mức chỉnh trong Library.

DIR="${DASH_DIR:-/mnt/us/dashboard}"
LOG="$DIR/log.txt"
IMG="/tmp/dashboard.png"
. "$DIR/config.sh"

# Tìm FBInk (WinterBreak đặt ở /mnt/us/libkh/bin/fbink)
FBINK=""
for p in /mnt/us/libkh/bin/fbink /usr/bin/fbink /mnt/us/fbink; do
  if [ -x "$p" ]; then
    FBINK="$p"
    break
  fi
done

# Tìm curl
CURL_BIN=""
for c in /mnt/us/libkh/bin/curl /usr/bin/curl curl; do
  if command -v "$c" >/dev/null 2>&1; then
    CURL_BIN="$c"
    break
  fi
done

log() {
  echo "$(date '+%Y-%m-%d %H:%M:%S') $*" >> "$LOG"
  if [ -f "$LOG" ] && [ "$(wc -c < "$LOG")" -gt 200000 ]; then
    tail -n 300 "$LOG" > "$LOG.tmp" && mv "$LOG.tmp" "$LOG"
  fi
}

show_msg() {
  if [ -n "$FBINK" ]; then
    "$FBINK" -q -m -y 1 "$1" >/dev/null 2>&1
  else
    eips 1 1 "$1" >/dev/null 2>&1
  fi
}

wifi() {
  lipc-set-prop com.lab126.cmd wirelessEnable "$1" 2>/dev/null
  lipc-set-prop com.lab126.wifid enable "$1" 2>/dev/null
}

battery() {
  b=$(lipc-get-prop com.lab126.powerd battLevel 2>/dev/null)
  [ -n "$b" ] || b=$(lipc-get-prop com.lab126.powerd status 2>/dev/null | grep "Battery Level:" | cut -d: -f2 | tr -d '% ')
  echo "${b:-100}"
}

init() {
  log "=== Khởi động dashboard (FBINK=$FBINK, CURL=$CURL_BIN) ==="
  /etc/init.d/framework stop 2>/dev/null || {
    stop framework >/dev/null 2>&1 || initctl stop framework >/dev/null 2>&1
    stop lab126_gui >/dev/null 2>&1
  }
  initctl stop webreader >/dev/null 2>&1
  { echo powersave > /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor; } 2>/dev/null
  lipc-set-prop com.lab126.powerd preventScreenSaver 1 2>/dev/null
}

wait_net() {
  i=0
  while [ $i -lt 30 ]; do
    if ip route 2>/dev/null | grep -q "default"; then
      return 0
    fi
    sleep 1
    i=$((i + 1))
  done
  return 1
}

fetch_and_show() {
  wifi 1
  if ! wait_net; then
    log "Không có mạng"
    wifi 0; sleep 10; wifi 1
    wait_net || { show_msg "Khong co Wi-Fi - se thu lai sau"; return 1; }
  fi

  rm -f "$IMG" "${IMG}.tmp"
  DL_OK=0
  URL_WITH_TS="${IMAGE_URL}?t=$(date +%s)"

  if [ -n "$CURL_BIN" ]; then
    if "$CURL_BIN" -fSLk --connect-timeout 15 --max-time 60 \
      -H "Cache-Control: no-cache" \
      -o "${IMG}.tmp" "$URL_WITH_TS" >> "$LOG" 2>&1; then
      mv "${IMG}.tmp" "$IMG"
      DL_OK=1
    else
      log "curl lỗi ($?)"
    fi
  fi

  if [ "$DL_OK" -eq 0 ]; then
    if wget -q "$URL_WITH_TS" -O "${IMG}.tmp" >> "$LOG" 2>&1; then
      mv "${IMG}.tmp" "$IMG"
      DL_OK=1
    fi
  fi

  if [ "$DL_OK" -eq 0 ] || [ ! -s "$IMG" ]; then
    log "Tải ảnh thất bại"
    show_msg "Tai anh that bai - se thu lai sau"
    return 1
  fi

  # Vẽ bằng FBInk (chuẩn xác & sắc nét hơn eips)
  if [ -n "$FBINK" ]; then
    if [ "${FULL_REFRESH:-1}" = 1 ]; then
      "$FBINK" -c -f -g "file=${IMG},w=1072,h=1448" >> "$LOG" 2>&1
    else
      "$FBINK" -c -g "file=${IMG},w=1072,h=1448" >> "$LOG" 2>&1
    fi
  else
    eips -c
    sleep 1
    eips -g "$IMG"
  fi

  b=$(battery)
  if [ -n "$FBINK" ]; then
    if [ "$b" -lt "${LOW_BATTERY:-15}" ] 2>/dev/null; then
      "$FBINK" -q -y 1 -x -24 "WiFi OK | PIN YEU ${b}%" >/dev/null 2>&1
    else
      "$FBINK" -q -y 1 -x -20 "WiFi OK | Pin ${b}%" >/dev/null 2>&1
    fi
  elif [ "$b" -lt "${LOW_BATTERY:-15}" ] 2>/dev/null; then
    show_msg "PIN YEU ${b}% - HAY SAC"
  fi
  log "Đã cập nhật ($(wc -c < "$IMG") bytes, pin ${b}%)"
  return 0
}

sleep_secs() {
  mins=${INTERVAL_MIN:-30}
  [ "$mins" -ge 5 ] 2>/dev/null || mins=5
  h=$(date +%H | sed 's/^0//'); h=${h:-0}
  ns=${NIGHT_START:-23}; ne=${NIGHT_END:-6}
  if [ "$ns" != "$ne" ]; then
    night=0
    if [ "$ns" -gt "$ne" ]; then { [ "$h" -ge "$ns" ] || [ "$h" -lt "$ne" ]; } && night=1
    else { [ "$h" -ge "$ns" ] && [ "$h" -lt "$ne" ]; } && night=1; fi
    if [ $night -eq 1 ]; then
      left=$(( (ne - h + 24) % 24 ))
      [ $left -eq 0 ] && left=24
      until_end=$(( left * 3600 - $(date +%M | sed 's/^0//;s/^$/0/') * 60 ))
      nim=${NIGHT_INTERVAL_MIN:-0}
      if [ "$nim" -ge 5 ] 2>/dev/null && [ $(( nim * 60 )) -lt $until_end ]; then
        echo $(( nim * 60 ))
      else
        echo $until_end
      fi
      return
    fi
  fi
  echo $(( mins * 60 ))
}

go_to_sleep() {
  secs=$1
  [ "${WIFI_OFF_WHILE_SLEEP:-1}" = 1 ] && wifi 0
  log "Ngủ sâu RTC ${secs}s"
  sleep 5
  [ -n "$DASH_ONCE" ] && exit 0
  RTC=/sys/class/rtc/rtc1
  [ -d "$RTC" ] || RTC=/sys/class/rtc/rtc0
  wake_at=$(( $(date +%s) + secs ))
  if { echo 0 > "$RTC/wakealarm" &&
       echo "+${secs}" > "$RTC/wakealarm" &&
       echo mem > /sys/power/state; } 2>/dev/null; then
    if [ "$(date +%s)" -lt $(( wake_at - 60 )) ]; then
      exit_dashboard
    fi
  else
    sleep "$secs"
  fi
}

exit_dashboard() {
  log "Bấm nút nguồn → thoát dashboard, bật lại giao diện Kindle"
  echo 0 > "$RTC/wakealarm" 2>/dev/null
  show_msg "Dang thoat dashboard, cho chut..."
  lipc-set-prop com.lab126.powerd preventScreenSaver 0 2>/dev/null
  wifi 1
  /etc/init.d/framework start 2>/dev/null || {
    start lab126_gui >/dev/null 2>&1
    start framework >/dev/null 2>&1 || initctl start framework >/dev/null 2>&1
  }
  exit 0
}

init
while true; do
  if fetch_and_show; then
    go_to_sleep "$(sleep_secs)"
  else
    go_to_sleep 300
  fi
done
