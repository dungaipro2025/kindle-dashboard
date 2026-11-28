"""
quota_fetcher.py
Lấy thông tin AI quota còn lại.
Hỗ trợ: Antigravity (AGY) local daemon endpoint.
"""
import os
import requests
import json


def get_agy_quota():
    """
    Lấy quota từ Antigravity local endpoint hoặc VPS endpoint.
    Trả về dict: {model_name: {used, total, percent, reset_time}}
    """
    endpoint = os.environ.get('AGY_QUOTA_ENDPOINT', 'http://localhost:49152/quota')

    try:
        resp = requests.get(endpoint, timeout=5)
        if resp.status_code == 200:
            data = resp.json()
            return _parse_agy_response(data)
    except Exception as e:
        print(f"[quota] Không lấy được quota: {e}")

    return _mock_quota()


def _parse_agy_response(data):
    """Parse response từ AGY daemon."""
    result = {}
    # Cấu trúc response AGY có thể khác nhau — điều chỉnh theo thực tế
    pools = data.get('pools', data.get('models', []))
    if isinstance(pools, list):
        for pool in pools:
            name = pool.get('name', pool.get('model', 'Unknown'))
            used = pool.get('used', 0)
            total = pool.get('limit', pool.get('total', 100))
            percent = round((1 - used / total) * 100) if total > 0 else 0
            result[name] = {
                'used': used,
                'total': total,
                'percent_remaining': percent,
                'reset_time': pool.get('reset_at', pool.get('resetTime', '')),
            }
    elif isinstance(pools, dict):
        for name, info in pools.items():
            used = info.get('used', 0)
            total = info.get('limit', info.get('total', 100))
            percent = round((1 - used / total) * 100) if total > 0 else 0
            result[name] = {
                'used': used,
                'total': total,
                'percent_remaining': percent,
                'reset_time': info.get('reset_at', ''),
            }
    return result


def _mock_quota():
    """Dữ liệu mẫu khi chưa cấu hình endpoint."""
    return {
        'Gemini': {'used': 45, 'total': 100, 'percent_remaining': 55, 'reset_time': '00:00'},
        'Claude':  {'used': 70, 'total': 100, 'percent_remaining': 30, 'reset_time': '08:00'},
    }
