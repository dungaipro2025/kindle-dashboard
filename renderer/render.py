"""
render.py — Dashboard E-ink 1072x1448 cho Kindle PPW3
Kết hợp:
  - Header địa điểm (+ chừa góc trên phải cho Kindle in Pin & Wi-Fi trực tiếp)
  - Giờ / Thứ Ngày Dương / Âm Lịch + Thời tiết & AQI (Open-Meteo TP.HCM)
  - AI Quota (Antigravity) phong cách số % lớn + thanh tiến trình pill (giống Ảnh 1)
  - Việc cần làm (checkbox bo tròn + badge Quá hạn)
  - Lịch hôm nay
  - Câu tục ngữ / danh ngôn Việt Nam ở cuối trang
"""
import os
import datetime
import pytz
from PIL import Image, ImageDraw, ImageFont

from calendar_fetcher import (
    get_today_events,
    get_tasks,
    has_real_calendar_data,
    has_real_tasks_data,
)
from quota_fetcher import get_agy_quota
from weather_fetcher import get_weather
from lunar_vi import get_lunar_today

WIDTH = 1072
HEIGHT = 1448
TIMEZONE = pytz.timezone('Asia/Ho_Chi_Minh')

# Grayscale E-ink
BG = 255
FG = 0
GRAY_DARK = 45
GRAY_MID = 115
GRAY_LIGHT = 220
BORDER = 150

FONT_DIR = os.path.join(os.path.dirname(__file__), '..', 'assets', 'fonts')
FONT_REGULAR = os.path.join(FONT_DIR, 'NotoSans-Regular.ttf')
FONT_BOLD = os.path.join(FONT_DIR, 'NotoSans-Bold.ttf')

DAYS_VI = ['THỨ HAI', 'THỨ BA', 'THỨ TƯ', 'THỨ NĂM', 'THỨ SÁU', 'THỨ BẢY', 'CHỦ NHẬT']

PROVERBS_VI = [
    '“Học thầy không tày học bạn.” — Tục ngữ Việt Nam',
    '“Đi một ngày đàng, học một sàng khôn.” — Tục ngữ Việt Nam',
    '“Có công mài sắt, có ngày nên kim.” — Tục ngữ Việt Nam',
    '“Một cây làm chẳng nên non, ba cây chụm lại nên hòn núi cao.” — Ca dao',
    '“Chớ thấy sóng cả mà ngã tay chèo.” — Tục ngữ Việt Nam',
    '“Biết người biết ta, trăm trận trăm thắng.” — Tục ngữ',
    '“Việc hôm nay chớ để ngày mai.” — Danh ngôn',
]


def load_fonts():
    try:
        return {
            'top':        ImageFont.truetype(FONT_BOLD, 28),
            'clock':      ImageFont.truetype(FONT_BOLD, 88),
            'date_sub':   ImageFont.truetype(FONT_BOLD, 30),
            'lunar':      ImageFont.truetype(FONT_REGULAR, 27),
            'temp':       ImageFont.truetype(FONT_BOLD, 74),
            'weather':    ImageFont.truetype(FONT_REGULAR, 27),
            'aqi':        ImageFont.truetype(FONT_BOLD, 26),
            'quota_hdr':  ImageFont.truetype(FONT_BOLD, 30),
            'quota_big':  ImageFont.truetype(FONT_BOLD, 126),
            'quota_lbl':  ImageFont.truetype(FONT_BOLD, 32),
            'quota_sub':  ImageFont.truetype(FONT_REGULAR, 26),
            'quota_sm_n': ImageFont.truetype(FONT_BOLD, 29),
            'quota_sm_p': ImageFont.truetype(FONT_BOLD, 34),
            'card_title': ImageFont.truetype(FONT_BOLD, 32),
            'card_sub':   ImageFont.truetype(FONT_REGULAR, 23),
            'bucket_lbl': ImageFont.truetype(FONT_BOLD, 28),
            'bucket_pct': ImageFont.truetype(FONT_BOLD, 36),
            'bucket_sub': ImageFont.truetype(FONT_REGULAR, 24),
            'section':    ImageFont.truetype(FONT_BOLD, 30),
            'section_r':  ImageFont.truetype(FONT_REGULAR, 26),
            'item':       ImageFont.truetype(FONT_REGULAR, 33),
            'item_time':  ImageFont.truetype(FONT_BOLD, 32),
            'badge':      ImageFont.truetype(FONT_BOLD, 22),
            'quote':      ImageFont.truetype(FONT_REGULAR, 27),
            'footer':     ImageFont.truetype(FONT_REGULAR, 23),
        }
    except Exception as e:
        print(f"[font] Lỗi tải font: {e}")
        d = ImageFont.load_default()
        return {k: d for k in [
            'top', 'clock', 'date_sub', 'lunar', 'temp', 'weather', 'aqi',
            'quota_hdr', 'quota_big', 'quota_lbl', 'quota_sub', 'quota_sm_n',
            'quota_sm_p', 'card_title', 'card_sub', 'bucket_lbl', 'bucket_pct',
            'bucket_sub', 'section', 'section_r', 'item', 'item_time', 'badge',
            'quote', 'footer'
        ]}


def truncate_text(text, font, max_width, draw):
    if draw.textlength(text, font=font) <= max_width:
        return text
    while len(text) > 1 and draw.textlength(text + '…', font=font) > max_width:
        text = text[:-1]
    return text + '…'


def draw_pill_bar(draw, x, y, w, h, percent, show_ticks=False):
    """Vẽ thanh tiến trình bo tròn kiểu Ảnh 1."""
    r = h // 2
    draw.rounded_rectangle([(x, y), (x + w, y + h)], radius=r, fill=BG, outline=FG, width=3)
    pct = max(0, min(100, percent))
    fill_w = int(w * pct / 100)
    if fill_w > h:
        draw.rounded_rectangle([(x + 2, y + 2), (x + fill_w - 2, y + h - 2)], radius=max(2, r - 2), fill=GRAY_DARK)
    elif fill_w > 6:
        draw.rounded_rectangle([(x + 2, y + 2), (x + fill_w, y + h - 2)], radius=4, fill=GRAY_DARK)

    if show_ticks:
        for frac in (0.25, 0.50, 0.75):
            tx = int(x + w * frac)
            draw.line([(tx, y + 4), (tx, y + h - 4)], fill=GRAY_MID, width=2)


def draw_badge(draw, x, y, text, font, fill=GRAY_DARK, text_fill=BG, pad_x=14, pad_y=6):
    tw = draw.textlength(text, font=font)
    bbox = font.getbbox(text)
    th = bbox[3] - bbox[1]
    bw = int(tw + pad_x * 2)
    bh = int(th + pad_y * 2)
    draw.rounded_rectangle([(x, y), (x + bw, y + bh)], radius=bh // 2, fill=fill)
    draw.text((x + pad_x, y + pad_y - bbox[1]), text, font=font, fill=text_fill)
    return bw, bh


def _status_colors(status):
    """Màu badge E-ink theo trạng thái quota."""
    if status == 'Sắp hết':
        return FG, BG
    if status == 'Cân đối':
        return GRAY_MID, BG
    return GRAY_LIGHT, FG


def draw_expanded_quota(draw, fonts, quota, y_start, y_limit, margin):
    """Vẽ khối AI Quota mở rộng chi tiết khi chưa nối Lịch & Việc cần làm."""
    y = y_start
    content_w = WIDTH - 2 * margin

    # Tiêu đề + Plan badge + Thời gian đồng bộ
    q_title = quota.get('title', 'Antigravity Quota').upper()
    draw.text((margin, y), q_title, font=fonts['quota_hdr'], fill=FG)
    title_w = draw.textlength(q_title, font=fonts['quota_hdr'])

    plan_tier = (quota.get('plan_tier') or '').strip()
    if plan_tier:
        draw_badge(
            draw, margin + title_w + 16, y + 1,
            plan_tier.upper(), fonts['badge'],
            fill=GRAY_DARK, text_fill=BG, pad_x=12, pad_y=5,
        )

    if quota.get('is_mock'):
        qt_str = 'chưa nối dữ liệu thực'
    else:
        q_time = quota.get('updated_at') or ''
        q_date = quota.get('updated_date') or ''
        qt_str = f"đồng bộ lúc {q_time}" + (f" · {q_date}" if q_date else "")
    qt_w = draw.textlength(qt_str, font=fonts['section_r'])
    draw.text((WIDTH - margin - qt_w, y + 4), qt_str, font=fonts['section_r'], fill=GRAY_MID)
    y += 46

    # Hero block: số % lớn + tóm tắt bên phải + thanh tiến trình lớn
    main_q = quota['main']
    pct_str = f"{main_q['percent']}%"
    draw.text((margin, y - 10), pct_str, font=fonts['quota_big'], fill=FG)
    pct_w = draw.textlength(pct_str, font=fonts['quota_big'])

    info_x = max(margin + 320, int(margin + pct_w + 34))
    label_txt = main_q.get('label', 'TRUNG BÌNH TUẦN')
    draw.text((info_x, y + 6), label_txt, font=fonts['quota_lbl'], fill=FG)

    status_txt = main_q.get('status', '')
    if status_txt:
        lbl_w = draw.textlength(label_txt, font=fonts['quota_lbl'])
        b_fill, b_txt = _status_colors(status_txt)
        badge_x = info_x + lbl_w + 16
        if badge_x + 130 <= WIDTH - margin:
            draw_badge(draw, badge_x, y + 6, status_txt, fonts['badge'], fill=b_fill, text_fill=b_txt, pad_x=12, pad_y=5)
        else:
            draw.text((info_x, y + 44), status_txt, font=fonts['quota_sub'], fill=GRAY_DARK)

    sub_y = y + 48
    if main_q.get('remain_str'):
        rem_txt = truncate_text(main_q['remain_str'], fonts['quota_sub'], WIDTH - margin - info_x, draw)
        draw.text((info_x, sub_y), rem_txt, font=fonts['quota_sub'], fill=GRAY_DARK)
        sub_y += 34
    if main_q.get('reset_str'):
        rst_txt = truncate_text(f"Gần nhất: {main_q['reset_str']}", fonts['quota_sub'], WIDTH - margin - info_x, draw)
        draw.text((info_x, sub_y), rst_txt, font=fonts['quota_sub'], fill=GRAY_MID)

    y += 152
    draw_pill_bar(draw, margin, y, content_w, 36, main_q['percent'], show_ticks=True)
    y += 56

    credits = quota.get('credits')
    bottom_reserve = 56 if credits else 12
    avail_h = y_limit - bottom_reserve - y

    groups = quota.get('groups') or []
    if groups:
        max_groups = min(len(groups), 4)
        groups_to_draw = groups[:max_groups]
        gap = 24 if len(groups_to_draw) <= 2 else 16
        total_buckets = sum(len(g.get('buckets', [])) for g in groups_to_draw)
        # Tính chiều cao card cân đối với khoảng trống hiện có
        n_groups = len(groups_to_draw)
        max_card_h = (avail_h - gap * (n_groups - 1)) // n_groups

        for g in groups_to_draw:
            buckets = g.get('buckets', [])[:3]
            n_b = max(1, len(buckets))
            has_models = bool(g.get('models'))
            header_h = 84 if has_models else 54
            pad_bottom = 18
            bucket_slot = min(132, max(88, (max_card_h - header_h - pad_bottom) // n_b))
            card_h = min(max_card_h, header_h + pad_bottom + n_b * bucket_slot)

            # Khung card bo tròn
            draw.rounded_rectangle(
                [(margin, y), (WIDTH - margin, y + card_h)],
                radius=18,
                fill=BG,
                outline=BORDER,
                width=2,
            )

            pad_x = 26
            inner_w = content_w - 2 * pad_x
            cy = y + 16
            draw.text((margin + pad_x, cy), g.get('name', 'Models'), font=fonts['card_title'], fill=FG)

            # Badge nhỏ tóm tắt số hạn mức ở góc phải card
            b_cnt_str = f"{len(buckets)} hạn mức"
            bc_w = draw.textlength(b_cnt_str, font=fonts['card_sub'])
            draw.text((WIDTH - margin - pad_x - bc_w, cy + 6), b_cnt_str, font=fonts['card_sub'], fill=GRAY_MID)

            cy += 38
            if has_models:
                models_txt = truncate_text(g['models'], fonts['card_sub'], inner_w, draw)
                draw.text((margin + pad_x, cy), models_txt, font=fonts['card_sub'], fill=GRAY_MID)
                cy += 32
            else:
                cy += 4

            draw.line([(margin + pad_x, cy), (WIDTH - margin - pad_x, cy)], fill=GRAY_LIGHT, width=2)
            cy += 14

            for b_idx, b in enumerate(buckets):
                win_lbl = b.get('window_label') or b.get('name') or 'Hạn mức'
                draw.text((margin + pad_x, cy), win_lbl, font=fonts['bucket_lbl'], fill=FG)

                b_status = b.get('status', '')
                if b_status:
                    wl_w = draw.textlength(win_lbl, font=fonts['bucket_lbl'])
                    bf, bt = _status_colors(b_status)
                    draw_badge(draw, margin + pad_x + wl_w + 14, cy + 2, b_status, fonts['badge'], fill=bf, text_fill=bt, pad_x=10, pad_y=4)

                bp_str = f"{b['percent']}%"
                bp_w = draw.textlength(bp_str, font=fonts['bucket_pct'])
                draw.text((WIDTH - margin - pad_x - bp_w, cy - 4), bp_str, font=fonts['bucket_pct'], fill=FG)

                bar_y = cy + 38
                draw_pill_bar(draw, margin + pad_x, bar_y, inner_w, 24, b['percent'], show_ticks=True)

                sub_info = b.get('sub_info', '')
                if sub_info:
                    sub_txt = truncate_text(sub_info, fonts['bucket_sub'], inner_w, draw)
                    draw.text((margin + pad_x, bar_y + 30), sub_txt, font=fonts['bucket_sub'], fill=GRAY_DARK)

                cy += bucket_slot
                if b_idx < len(buckets) - 1 and bucket_slot >= 110:
                    draw.line([(margin + pad_x, cy - 10), (WIDTH - margin - pad_x, cy - 10)], fill=GRAY_LIGHT, width=1)

            y += card_h + gap
    else:
        # Fallback danh sách phẳng sub_pools (hỗ trợ tối đa 6-8 pool)
        pools = quota.get('sub_pools', [])[:8]
        if pools:
            row_h = min(118, max(78, avail_h // len(pools)))
            for sp in pools:
                draw.text((margin, y), sp['name'], font=fonts['quota_sm_n'], fill=FG)
                sp_pct = f"{sp['percent']}%"
                sp_w = draw.textlength(sp_pct, font=fonts['quota_sm_p'])
                draw.text((WIDTH - margin - sp_w, y - 4), sp_pct, font=fonts['quota_sm_p'], fill=FG)
                draw_pill_bar(draw, margin, y + 38, content_w, 22, sp['percent'], show_ticks=True)
                if sp.get('sub_info'):
                    sub_txt = truncate_text(sp['sub_info'], fonts['bucket_sub'], content_w, draw)
                    draw.text((margin, y + 66), sub_txt, font=fonts['bucket_sub'], fill=GRAY_DARK)
                y += row_h

    if credits:
        c_str = truncate_text(f"AI Credits: {credits}", fonts['section_r'], content_w, draw)
        draw.text((margin, y_limit - 40), c_str, font=fonts['section_r'], fill=GRAY_DARK)


def render_dashboard():
    now = datetime.datetime.now(TIMEZONE)
    lunar = get_lunar_today(now)
    weather = get_weather()
    quota = get_agy_quota()
    show_cal_tasks = (
        has_real_calendar_data()
        or has_real_tasks_data()
        or os.environ.get('FORCE_SHOW_CALENDAR', '') == '1'
    )
    tasks = get_tasks() if show_cal_tasks else []
    events = get_today_events() if show_cal_tasks else []

    img = Image.new('L', (WIDTH, HEIGHT), color=BG)
    draw = ImageDraw.Draw(img)
    fonts = load_fonts()

    M = 46  # Lề trái/phải rộng thoáng

    # ── 1. TOP BAR (góc phải để trống cho Kindle FBInk in WiFi & Pin) ────────
    city_label = weather['city'].upper()
    draw.text((M, 24), city_label, font=fonts['top'], fill=GRAY_DARK)
    draw.line([(M, 66), (WIDTH - M, 66)], fill=BORDER, width=2)

    # ── 2. KHỐI NGÀY GIỜ + ÂM LỊCH (TRÁI) & THỜI TIẾT + AQI (PHẢI) ─────────
    y_top = 82
    col_mid = 540

    # Trái: Giờ + Thứ Ngày + Âm lịch
    draw.text((M, y_top - 8), now.strftime('%H:%M'), font=fonts['clock'], fill=FG)
    date_line = f"{DAYS_VI[now.weekday()]}, {now.strftime('%d/%m/%Y')}"
    draw.text((M, y_top + 92), date_line, font=fonts['date_sub'], fill=FG)
    leap_txt = " (Nhuận)" if lunar['leap'] else ""
    lunar_line = f"Âm lịch: {lunar['day']:02d}/{lunar['month']:02d}{leap_txt} · {lunar['can_chi_year']}"
    draw.text((M, y_top + 132), lunar_line, font=fonts['lunar'], fill=GRAY_DARK)

    # Vạch dọc ngăn cách
    draw.line([(col_mid - 20, y_top + 6), (col_mid - 20, y_top + 170)], fill=BORDER, width=2)

    # Phải: Nhiệt độ lớn + Tình trạng + Độ ẩm + AQI
    temp_str = f"{weather['temp']}°C"
    draw.text((col_mid, y_top - 4), temp_str, font=fonts['temp'], fill=FG)
    w_desc = f"{weather['condition']} · Ẩm {weather['humidity']}%"
    draw.text((col_mid, y_top + 84), w_desc, font=fonts['weather'], fill=FG)
    range_str = f"Thấp {weather['temp_min']}° · Cao {weather['temp_max']}°"
    draw.text((col_mid, y_top + 120), range_str, font=fonts['weather'], fill=GRAY_DARK)

    if weather['aqi'] is not None:
        aqi_txt = f"AQI {weather['aqi']} · {weather['aqi_label']}"
        draw_badge(draw, col_mid, y_top + 156, aqi_txt, fonts['aqi'], fill=GRAY_LIGHT, text_fill=FG, pad_x=14, pad_y=5)

    y = y_top + 206
    draw.line([(M, y), (WIDTH - M, y)], fill=FG, width=3)
    y += 20

    if not show_cal_tasks:
        draw_expanded_quota(draw, fonts, quota, y, HEIGHT - 116, M)
    else:
        # ── 3. KHỐI AI QUOTA (ANTIGRAVITY — BỐ CỤC GỌN KHI CÓ LỊCH & VIỆC) ──
        q_title = quota.get('title', 'Antigravity Quota').upper()
        draw.text((M, y), q_title, font=fonts['quota_hdr'], fill=FG)
        q_time = quota.get('updated_at') or now.strftime('%H:%M')
        qt_str = f"số liệu lúc {q_time}"
        qt_w = draw.textlength(qt_str, font=fonts['section_r'])
        draw.text((WIDTH - M - qt_w, y + 4), qt_str, font=fonts['section_r'], fill=GRAY_MID)
        y += 42

        main_q = quota['main']
        pct_str = f"{main_q['percent']}%"
        draw.text((M, y - 10), pct_str, font=fonts['quota_big'], fill=FG)

        # Thông tin bên phải số % lớn
        info_x = M + 350
        draw.text((info_x, y + 8), main_q.get('label', 'TUẦN NÀY'), font=fonts['quota_lbl'], fill=FG)
        draw.text((info_x, y + 46), main_q.get('status', ''), font=fonts['quota_lbl'], fill=GRAY_DARK)
        if main_q.get('reset_str'):
            draw.text((info_x, y + 86), main_q['reset_str'], font=fonts['quota_sub'], fill=GRAY_MID)
        if main_q.get('remain_str'):
            draw.text((info_x, y + 118), main_q['remain_str'], font=fonts['quota_sub'], fill=GRAY_MID)

        y += 156
        draw_pill_bar(draw, M, y, WIDTH - 2 * M, 34, main_q['percent'], show_ticks=True)
        y += 42

        # Thanh phụ (2 cột)
        sub_pools = quota.get('sub_pools', [])[:2]
        if sub_pools:
            col_w = (WIDTH - 2 * M - 40) // 2
            for idx, sp in enumerate(sub_pools):
                sx = M + idx * (col_w + 40)
                draw.text((sx, y), sp['name'], font=fonts['quota_sm_n'], fill=FG)
                sp_pct = f"{sp['percent']}%"
                sp_w = draw.textlength(sp_pct, font=fonts['quota_sm_p'])
                draw.text((sx + col_w - sp_w, y - 4), sp_pct, font=fonts['quota_sm_p'], fill=FG)
                draw_pill_bar(draw, sx, y + 40, col_w, 20, sp['percent'], show_ticks=False)
                if sp.get('sub_info'):
                    sub_txt = truncate_text(sp['sub_info'], fonts['footer'], col_w, draw)
                    draw.text((sx, y + 66), sub_txt, font=fonts['footer'], fill=GRAY_MID)
            y += 104

        draw.line([(M, y), (WIDTH - M, y)], fill=FG, width=3)
        y += 20

        # ── 4. KHỐI VIỆC CẦN LÀM ────────────────────────────────────────────
        overdue_cnt = sum(1 for t in tasks if t.get('overdue'))
        summary = f"{len(tasks)} việc" + (f" · {overdue_cnt} quá hạn" if overdue_cnt else "")
        draw.text((M, y), 'VIỆC CẦN LÀM', font=fonts['section'], fill=FG)
        sw = draw.textlength(summary, font=fonts['section_r'])
        draw.text((WIDTH - M - sw, y + 4), summary, font=fonts['section_r'], fill=GRAY_MID)
        y += 42
        draw.line([(M, y), (WIDTH - M, y)], fill=FG, width=2)
        y += 16

        max_tasks = 4
        if not tasks:
            draw.text((M, y), 'Tất cả việc đã hoàn thành!', font=fonts['item'], fill=GRAY_MID)
            y += 50
        else:
            for t in tasks[:max_tasks]:
                draw.rounded_rectangle([(M, y + 6), (M + 28, y + 34)], radius=6, outline=FG, width=3)
                max_tw = WIDTH - 2 * M - 50 - (135 if t.get('overdue') else 0)
                title = truncate_text(t['title'], fonts['item'], max_tw, draw)
                draw.text((M + 44, y), title, font=fonts['item'], fill=FG)
                if t.get('overdue'):
                    draw_badge(draw, WIDTH - M - 120, y + 4, 'Quá hạn', fonts['badge'], fill=GRAY_DARK, text_fill=BG, pad_x=14, pad_y=6)
                y += 52
                draw.line([(M, y - 6), (WIDTH - M, y - 6)], fill=GRAY_LIGHT, width=2)
            if len(tasks) > max_tasks:
                draw.text((M, y), f"+ {len(tasks) - max_tasks} việc nữa", font=fonts['section_r'], fill=GRAY_MID)
                y += 34

        y += 10
        draw.line([(M, y), (WIDTH - M, y)], fill=FG, width=3)
        y += 20

        # ── 5. KHỐI LỊCH HÔM NAY ────────────────────────────────────────────
        draw.text((M, y), 'LỊCH HÔM NAY', font=fonts['section'], fill=FG)
        y += 42
        draw.line([(M, y), (WIDTH - M, y)], fill=FG, width=2)
        y += 16

        if not events:
            draw.text((M, y), 'Không có sự kiện nào hôm nay.', font=fonts['item'], fill=GRAY_MID)
            y += 48
        else:
            for ev in events[:4]:
                color = GRAY_MID if ev.get('is_past') else FG
                draw.ellipse([(M, y + 14), (M + 12, y + 26)], fill=color)
                draw.text((M + 26, y), ev['time'], font=fonts['item_time'], fill=color)
                title = truncate_text(ev['title'], fonts['item'], WIDTH - 2 * M - 140, draw)
                draw.text((M + 130, y), title, font=fonts['item'], fill=color)
                y += 48

    # ── 6. FOOTER: TỤC NGỮ VIỆT NAM + TIMESTAMP ─────────────────────────────
    quote = PROVERBS_VI[now.timetuple().tm_yday % len(PROVERBS_VI)]
    draw.line([(M, HEIGHT - 108), (WIDTH - M, HEIGHT - 108)], fill=BORDER, width=2)
    qw = draw.textlength(quote, font=fonts['quote'])
    draw.text(((WIDTH - qw) / 2, HEIGHT - 92), quote, font=fonts['quote'], fill=GRAY_DARK)

    footer = f"Cập nhật {now.strftime('%H:%M · %d/%m/%Y')}"
    fw = draw.textlength(footer, font=fonts['footer'])
    draw.text(((WIDTH - fw) / 2, HEIGHT - 44), footer, font=fonts['footer'], fill=GRAY_MID)

    # ── XUẤT ẢNH GRAYSCALE 4-BIT ────────────────────────────────────────────
    img_4bit = img.quantize(colors=16)
    img_final = img_4bit.convert('L')

    out_path = os.path.join(os.path.dirname(__file__), '..', 'output', 'dashboard.png')
    img_final.save(out_path, 'PNG', optimize=True)
    print(f"[render] ✅ Đã lưu: {out_path}")

    ts_path = os.path.join(os.path.dirname(__file__), '..', 'output', 'last_updated.txt')
    with open(ts_path, 'w') as f:
        f.write(now.isoformat())


if __name__ == '__main__':
    render_dashboard()
