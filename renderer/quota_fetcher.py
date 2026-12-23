"""
quota_fetcher.py
Lấy dữ liệu AI Quota (Antigravity / Claude Pro / custom pools) từ:
  1. AGY_QUOTA_ENDPOINT (URL JSON trên VPS hoặc tunnel)
  2. File tĩnh data/quota.json trong repo (nếu có)
  3. Dữ liệu mẫu nếu chưa cấu hình
"""
import datetime
import json
import os
import requests

DATA_FILE = os.path.join(os.path.dirname(__file__), '..', 'data', 'quota.json')
TZ_VN = datetime.timezone(datetime.timedelta(hours=7))


def get_agy_quota():
    """
    Trả về dict chuẩn cho render:
    {
      'title': 'Antigravity Quota',
      'updated_at': '15:48',
      'is_mock': False,
      'main': {...},
      'groups': [...],
      'sub_pools': [...],
      'claude_pro': {...},  # tùy chọn khi đã nối Claude Pro
    }
    """
    endpoint = os.environ.get('AGY_QUOTA_ENDPOINT', '').strip()
    if endpoint:
        try:
            resp = requests.get(endpoint, timeout=8)
            resp.raise_for_status()
            return _normalize(resp.json(), is_mock=False)
        except Exception as e:
            print(f"[quota] Lỗi gọi endpoint: {e}")

    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, 'r', encoding='utf-8') as f:
                return _normalize(json.load(f), is_mock=False)
        except Exception as e:
            print(f"[quota] Lỗi đọc data/quota.json: {e}")

    return _mock_quota()


def _status_from_pct(pct):
    if pct >= 50:
        return 'Thoải mái'
    if pct >= 25:
        return 'Cân đối'
    return 'Sắp hết'


def _parse_iso_utc(ts_str):
    if not ts_str:
        return None
    try:
        return datetime.datetime.fromisoformat(ts_str.replace('Z', '+00:00'))
    except ValueError:
        return None


def _refresh_reset_strings(item, now_utc, now_vn, update_remain=True):
    """Cập nhật lại reset_str và remain_str theo thời điểm render hiện tại nếu có reset_iso."""
    reset_dt = _parse_iso_utc(item.get('reset_iso', ''))
    if not reset_dt:
        return

    local_dt = reset_dt.astimezone(TZ_VN)
    if local_dt.date() == now_vn.date():
        reset_str = f"đặt lại hôm nay {local_dt.strftime('%H:%M')}"
    elif local_dt.date() == (now_vn.date() + datetime.timedelta(days=1)):
        reset_str = f"đặt lại ngày mai {local_dt.strftime('%H:%M')}"
    else:
        reset_str = f"đặt lại {local_dt.strftime('%d/%m %H:%M')}"

    delta_sec = int((reset_dt - now_utc).total_seconds())
    if delta_sec <= 0:
        remain_str = 'đã tới giờ đặt lại'
    else:
        total_mins = delta_sec // 60
        days = total_mins // (24 * 60)
        hours = (total_mins % (24 * 60)) // 60
        mins = total_mins % 60
        if days > 0:
            remain_str = f"còn {days} ngày {hours} giờ" if hours > 0 else f"còn {days} ngày"
        elif hours > 0:
            remain_str = f"còn {hours} giờ {mins} phút" if mins > 0 else f"còn {hours} giờ"
        else:
            remain_str = f"còn {max(1, mins)} phút"

    item['reset_str'] = reset_str
    if update_remain:
        item['remain_str'] = remain_str
        item['sub_info'] = f"{reset_str} · {remain_str}"


def _normalize(data, is_mock=False):
    """Chuẩn hóa JSON từ endpoint hoặc data/quota.json, giữ đầy đủ groups, sub_pools và claude_pro."""
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    now_vn = now_utc.astimezone(TZ_VN)

    if 'main' in data and ('groups' in data or 'sub_pools' in data):
        result = dict(data)
        result.setdefault('is_mock', is_mock)
        for g in result.get('groups', []):
            for b in g.get('buckets', []):
                _refresh_reset_strings(b, now_utc, now_vn)
        for sp in result.get('sub_pools', []):
            _refresh_reset_strings(sp, now_utc, now_vn)
        cp = result.get('claude_pro')
        if isinstance(cp, dict):
            for b in cp.get('buckets', []):
                _refresh_reset_strings(b, now_utc, now_vn)
            cp_main = cp.get('main')
            if isinstance(cp_main, dict) and cp_main.get('reset_iso'):
                _refresh_reset_strings(cp_main, now_utc, now_vn, update_remain=False)
        return result

    # Format danh sách pools: {"pools": [{"name":..., "used":..., "limit":..., "reset_at":...}]}
    pools = data.get('pools', data.get('models', []))
    if isinstance(pools, dict):
        pools = [{'name': k, **v} for k, v in pools.items()]

    parsed = []
    for p in pools:
        name = p.get('name', p.get('model', 'Model'))
        if 'percent_remaining' in p:
            pct = int(p['percent_remaining'])
        elif 'remaining_fraction' in p:
            pct = round(float(p['remaining_fraction']) * 100)
        else:
            used = p.get('used', 0)
            limit = p.get('limit', p.get('total', 100))
            pct = round((1 - used / limit) * 100) if limit > 0 else 0
        pct = max(0, min(100, pct))
        reset = p.get('reset_at', p.get('resetTime', ''))
        sub = f"đặt lại {reset}" if reset else ''
        item = {
            'name': name,
            'percent': pct,
            'status': _status_from_pct(pct),
            'reset_iso': p.get('reset_iso', p.get('resetTime', '')),
            'sub_info': sub,
        }
        _refresh_reset_strings(item, now_utc, now_vn)
        parsed.append(item)

    if not parsed:
        return _mock_quota()

    avg_pct = round(sum(x['percent'] for x in parsed) / len(parsed))
    return {
        'title': data.get('title', 'Antigravity Quota'),
        'plan_tier': data.get('plan_tier', ''),
        'updated_at': data.get('updated_at', ''),
        'updated_date': data.get('updated_date', ''),
        'is_mock': is_mock,
        'main': {
            'label': 'TỔNG HỢP',
            'percent': avg_pct,
            'status': _status_from_pct(avg_pct),
            'reset_str': parsed[0].get('sub_info', ''),
            'remain_str': '',
            'elapsed_pct': data.get('elapsed_pct', 0),
        },
        'groups': [],
        'sub_pools': parsed,
        'credits': data.get('credits'),
    }


def _mock_quota():
    return {
        'title': 'Antigravity Quota',
        'plan_tier': '',
        'updated_at': '',
        'updated_date': '',
        'is_mock': True,
        'main': {
            'label': 'TUẦN NÀY',
            'percent': 74,
            'status': 'Thoải mái',
            'reset_str': 'đặt lại 00:00',
            'remain_str': 'dữ liệu mẫu (chưa chạy sync_quota.py)',
            'elapsed_pct': 30,
        },
        'groups': [],
        'sub_pools': [
            {'name': 'Gemini', 'percent': 80, 'status': 'Thoải mái', 'sub_info': 'đặt lại 00:00 · còn 10 giờ'},
            {'name': 'Claude', 'percent': 68, 'status': 'Thoải mái', 'sub_info': 'đặt lại 08:00 · còn 18 giờ'},
        ],
    }
