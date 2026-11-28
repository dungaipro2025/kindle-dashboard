#!/bin/sh
# ============================================================
# setup_cron.sh
# Script cài đặt crontab trên Kindle để chạy update tự động
#
# Chạy một lần sau khi jailbreak thành công:
#   sh /mnt/us/extensions/dashboard/setup_cron.sh
# ============================================================

SCRIPT="/mnt/us/extensions/dashboard/update.sh"
LOG="/tmp/kindle_dashboard/cron.log"

# Đảm bảo script có quyền thực thi
chmod +x "$SCRIPT"

# ── CÀI CRONTAB ──────────────────────────────────────────────────────────────
# Chạy mỗi 1 tiếng vào các phút 00, từ 06:00 đến 23:00
# Ngoài khoảng đó (ban đêm) chạy mỗi 4 tiếng
(crontab -l 2>/dev/null | grep -v "kindle_dashboard"; \
echo "# Kindle Dashboard - ban ngay (moi 1 tieng, 06:00-22:00)"; \
echo "0 6-22 * * * $SCRIPT >> $LOG 2>&1"; \
echo "# Kindle Dashboard - ban dem (moi 4 tieng: 02:00)"; \
echo "0 2 * * * $SCRIPT >> $LOG 2>&1"; \
) | crontab -

echo "✅ Crontab đã cài đặt:"
crontab -l | grep -A2 "Kindle Dashboard"

echo ""
echo "📋 Để kiểm tra, chạy thử ngay:"
echo "   sh $SCRIPT"
echo ""
echo "📄 Log xem tại: $LOG"
