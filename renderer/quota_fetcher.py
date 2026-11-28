"""
quota_fetcher.py
Lấy dữ liệu AI Quota (Antigravity / custom pools) từ:
  1. AGY_QUOTA_ENDPOINT (URL JSON trên VPS hoặc tunnel)
  2. File tĩnh data/quota.json trong repo (nếu có)
  3. Dữ liệu mẫu nếu chưa cấu hình
"""
import os
import json
import requests

DATA_FILE = os.path.join(os.path.dirname(__file__), '..', 'data', 'quota.json')


def get_agy_quota():
    """
    Trả về dict chuẩn cho render:
    {
      'title': 'Antigravity Quota',
      'updated_at': '15:48',
      'main': {
         'label': 'TUẦN NÀY',
         'percent': 68,          # % còn lại
         'status': 'Thoải mái',
         'reset_str': 'đặt lại T4 07:00',
         'remain_str': 'còn 5 ngày 15 giờ',
         'elapsed_pct': 20,      # % thời gian chu kỳ đã trôi
      },
      'sub_pools': [
         {'name': 'Gemini Pro', 'percent': 72, 'sub_info': 'đặt lại 00:00 · còn 4 giờ'},
         {'name': 'Claude Sonnet', 'percent': 45, 'sub_info': 'đặt lại 08:00 · còn 12 giờ'},
      ]
    }
    """
    endpoint = os.environ.get('AGY_QUOTA_ENDPOINT', '').strip()
    if endpoint:
        try:
            resp = requests.get(endpoint, timeout=8)
            resp.raise_for_status()
            return _normalize(resp.json())
        except Exception as e:
            print(f"[quota] Lỗi gọi endpoint: {e}")

    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, 'r', encoding='utf-8') as f:
                return _normalize(json.load(f))
        except Exception as e:
            print(f"[quota] Lỗi đọc data/quota.json: {e}")

    return _mock_quota()


def _status_from_pct(pct):
    if pct >= 50:
        return 'Thoải mái'
    if pct >= 25:
        return 'Cân đối'
    return 'Sắp hết'


def _normalize(data):
    """Chuẩn hóa JSON từ proxy/endpoint hoặc cấu trúc đơn giản."""
    if 'main' in data and 'sub_pools' in data:
        return data

    # Format danh sách pools: {"pools": [{"name":..., "used":..., "limit":..., "reset_at":...}]}
    pools = data.get('pools', data.get('models', []))
    if isinstance(pools, dict):
        pools = [{'name': k, **v} for k, v in pools.items()]

    parsed = []
    for p in pools:
        name = p.get('name', p.get('model', 'Model'))
        if 'percent_remaining' in p:
            pct = int(p['percent_remaining'])
        else:
            used = p.get('used', 0)
            limit = p.get('limit', p.get('total', 100))
            pct = round((1 - used / limit) * 100) if limit > 0 else 0
        pct = max(0, min(100, pct))
        reset = p.get('reset_at', p.get('resetTime', ''))
        sub = f"đặt lại {reset}" if reset else ''
        parsed.append({'name': name, 'percent': pct, 'sub_info': sub})

    if not parsed:
        return _mock_quota()

    avg_pct = round(sum(x['percent'] for x in parsed) / len(parsed))
    return {
        'title': data.get('title', 'Antigravity Quota'),
        'updated_at': data.get('updated_at', ''),
        'main': {
            'label': 'TỔNG HỢP',
            'percent': avg_pct,
            'status': _status_from_pct(avg_pct),
            'reset_str': parsed[0].get('sub_info', ''),
            'remain_str': '',
            'elapsed_pct': data.get('elapsed_pct', 0),
        },
        'sub_pools': parsed[:2],
    }


def _mock_quota():
    return {
        'title': 'Antigravity Quota',
        'updated_at': '',
        'main': {
            'label': 'TUẦN NÀY',
            'percent': 74,
            'status': 'Thoải mái',
            'reset_str': 'đặt lại 00:00',
            'remain_str': 'dữ liệu mẫu (chưa nối VPS)',
            'elapsed_pct': 30,
        },
        'sub_pools': [
            {'name': 'Gemini', 'percent': 80, 'sub_info': 'đặt lại 00:00 · còn 10 giờ'},
            {'name': 'Claude', 'percent': 68, 'sub_info': 'đặt lại 08:00 · còn 18 giờ'},
        ],
    }
