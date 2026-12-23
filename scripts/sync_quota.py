#!/usr/bin/env python3
"""
sync_quota.py — Lấy AI Quota thực tế từ:
  1. Antigravity CLI (`agy usage --json`)
  2. Claude Code CLI (`/usage` trên tài khoản Claude Pro, nếu đã cài & đăng nhập)
và cập nhật lên `data/quota.json` (qua GitHub REST API hoặc git CLI).

Hoạt động chỉ bằng thư viện chuẩn Python 3.8+ (không cần cài thêm package),
tương thích cả Windows (Task Scheduler) và Linux VPS (systemd/cron).
"""
import argparse
import base64
import datetime
import json
import os
import pathlib
import re
import shutil
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request

try:
    from zoneinfo import ZoneInfo
except ImportError:
    ZoneInfo = None

TZ_VN = datetime.timezone(datetime.timedelta(hours=7))
REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA_FILE = REPO_ROOT / "data" / "quota.json"
DEFAULT_REPO = "dungaipro2025/kindle-dashboard"
DEFAULT_BRANCH = "main"
REMOTE_PATH = "data/quota.json"

MONTH_MAP = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}


def load_env_files():
    """Nạp biến môi trường từ .env trong repo hoặc ~/.kindle-dashboard.env (nếu chưa có trong os.environ)."""
    candidates = [
        REPO_ROOT / ".env",
        pathlib.Path.home() / ".kindle-dashboard.env",
    ]
    for path in candidates:
        if not path.is_file():
            continue
        try:
            for raw_line in path.read_text(encoding="utf-8").splitlines():
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, val = line.split("=", 1)
                key = key.strip()
                val = val.strip().strip('"').strip("'")
                if key and key not in os.environ:
                    os.environ[key] = val
        except OSError as exc:
            print(f"[sync] Cảnh báo không đọc được {path}: {exc}", file=sys.stderr)


def find_agy_binary():
    """Tìm đường dẫn binary `agy` trên Windows, macOS hoặc Linux."""
    env_bin = os.environ.get("AGY_BIN", "").strip()
    if env_bin and os.path.isfile(env_bin):
        return env_bin

    in_path = shutil.which("agy")
    if in_path:
        return in_path

    candidates = []
    if os.name == "nt":
        local_app = os.environ.get("LOCALAPPDATA", "")
        if local_app:
            candidates.append(os.path.join(local_app, "agy", "bin", "agy.exe"))
        candidates.append(str(pathlib.Path.home() / "AppData" / "Local" / "agy" / "bin" / "agy.exe"))
    else:
        candidates.extend([
            str(pathlib.Path.home() / ".local" / "bin" / "agy"),
            "/usr/local/bin/agy",
            "/usr/bin/agy",
        ])

    for path in candidates:
        if path and os.path.isfile(path):
            return path

    raise FileNotFoundError(
        "Không tìm thấy lệnh `agy`. Hãy cài Antigravity CLI hoặc đặt biến môi trường AGY_BIN."
    )


def find_claude_binary():
    """Tìm đường dẫn binary `claude` (trả về None nếu không có)."""
    env_bin = os.environ.get("CLAUDE_BIN", "").strip()
    if env_bin and os.path.isfile(env_bin):
        return env_bin

    in_path = shutil.which("claude")
    if in_path:
        return in_path

    candidates = []
    if os.name != "nt":
        candidates.extend([
            str(pathlib.Path.home() / ".local" / "bin" / "claude"),
            "/root/.local/bin/claude",
            "/usr/local/bin/claude",
            "/usr/bin/claude",
        ])

    for path in candidates:
        if path and os.path.isfile(path):
            return path
    return None


def _subprocess_kwargs():
    """Tránh nháy cửa sổ console trên Windows khi chạy nền bằng pythonw.exe."""
    if os.name == "nt":
        return {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)}
    return {}


def fetch_agy_usage(agy_bin):
    """Chạy `agy usage --json` và trả về dict JSON đã parse."""
    proc = subprocess.run(
        [agy_bin, "usage", "--json"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        **_subprocess_kwargs(),
    )
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()
        raise RuntimeError(f"`agy usage --json` lỗi (exit {proc.returncode}): {err}")

    raw = proc.stdout.strip()
    if not raw:
        raise RuntimeError("`agy usage --json` không trả về dữ liệu stdout.")

    payload = json.loads(raw)
    if payload.get("status") != "SUCCESS":
        raise RuntimeError(f"`agy usage --json` trả về trạng thái {payload.get('status')}: {payload.get('error', '')}")
    return payload


def _strip_ansi(data_bytes):
    text = re.sub(rb"\x1b\[[0-9;?]*[a-zA-Z]", b"", data_bytes)
    text = re.sub(rb"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)", b"", text)
    text = re.sub(rb"\x1b[()][0-9A-Za-z]", b"", text)
    text = re.sub(rb"\x1b[78]", b"", text)
    return text.decode("utf-8", errors="replace").replace("\xa0", " ")


def fetch_claude_usage_text(claude_bin, cwd=None, timeout_sec=28):
    """Chạy `claude --ax-screen-reader` trong PTY, gửi `/usage` và trả về text sạch (không tốn token)."""
    if os.name == "nt":
        raise RuntimeError("Đọc Claude `/usage` qua PTY chỉ hỗ trợ trên Linux/macOS.")

    import fcntl
    import pty
    import select
    import struct
    import termios

    env = os.environ.copy()
    env.setdefault("HOME", str(pathlib.Path.home()))
    env["TERM"] = "xterm-256color"
    env["COLUMNS"] = "120"
    env["LINES"] = "40"
    env["DISABLE_AUTOUPDATER"] = "1"

    master, slave = pty.openpty()
    fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 40, 120, 0, 0))

    proc = subprocess.Popen(
        [claude_bin, "--ax-screen-reader"],
        stdin=slave,
        stdout=slave,
        stderr=slave,
        cwd=str(cwd or REPO_ROOT),
        env=env,
        close_fds=True,
        start_new_session=True,
    )
    os.close(slave)

    buf = b""

    def read_for(secs):
        nonlocal buf
        end = time.time() + secs
        while time.time() < end:
            r, _, _ = select.select([master], [], [], 0.15)
            if r:
                try:
                    chunk = os.read(master, 8192)
                    if not chunk:
                        return False
                    buf += chunk
                except OSError:
                    return False
        return True

    def send(data):
        try:
            os.write(master, data)
        except OSError:
            pass

    try:
        t0 = time.time()
        did_theme = False
        did_sec = False
        did_trust = False
        sent_usage = False
        usage_sent_at = None
        got_usage_at = None

        while time.time() - t0 < timeout_sec:
            alive = read_for(0.4)
            clean = _strip_ansi(buf)
            low = clean.lower()

            # Phòng trường hợp onboarding xuất hiện lại sau khi update CLI
            if "choose the text style" in low and not did_theme:
                send(b"1\r")
                did_theme = True
                buf = b""
                continue
            if "press enter to continue" in low and not did_sec:
                send(b"\r")
                did_sec = True
                buf = b""
                continue
            if "trust this folder" in low and not did_trust:
                send(b"y\r")
                did_trust = True
                buf = b""
                continue

            if not sent_usage:
                ready = ("effort:" in low and "$" in clean) or (
                    ("try \"" in low or "auto mode" in low) and "$" in clean
                )
                if ready:
                    buf = b""
                    send(b"/usage")
                    time.sleep(0.5)
                    send(b"\r")
                    sent_usage = True
                    usage_sent_at = time.time()
                    continue
            else:
                has_data = ("%" in clean) and (
                    "current session" in low or "current week" in low
                )
                if has_data and got_usage_at is None:
                    got_usage_at = time.time()
                if got_usage_at is not None:
                    # Chờ thêm ngắn để bản refresh mới nhất từ server kịp in ra
                    elapsed_after_data = time.time() - got_usage_at
                    if elapsed_after_data >= 2.5:
                        return clean
                elif usage_sent_at and (time.time() - usage_sent_at) >= 12.0:
                    raise RuntimeError("Hết thời gian chờ kết quả `/usage` từ Claude Code.")

            if not alive:
                if "%" in clean and ("current session" in low or "current week" in low):
                    return clean
                raise RuntimeError("Tiến trình Claude Code thoát sớm trước khi trả về `/usage`.")

        clean = _strip_ansi(buf)
        low = clean.lower()
        if "%" in clean and ("current session" in low or "current week" in low):
            return clean
        raise RuntimeError(f"Timeout {timeout_sec}s khi đọc `/usage` từ Claude Code.")
    finally:
        send(b"\x1b")
        time.sleep(0.15)
        send(b"/exit\r")
        try:
            proc.wait(timeout=2.5)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
            except OSError:
                pass
            try:
                proc.wait(timeout=2.0)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
                except OSError:
                    pass
                try:
                    proc.wait(timeout=1.0)
                except subprocess.TimeoutExpired:
                    pass
        try:
            os.close(master)
        except OSError:
            pass


def status_from_pct(pct):
    if pct >= 50:
        return "Thoải mái"
    if pct >= 25:
        return "Cân đối"
    return "Sắp hết"


def parse_iso_utc(ts_str):
    if not ts_str:
        return None
    try:
        return datetime.datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
    except ValueError:
        return None


def format_reset_vn(reset_dt, now_vn):
    if not reset_dt:
        return ""
    local_dt = reset_dt.astimezone(TZ_VN)
    if local_dt.date() == now_vn.date():
        return f"đặt lại hôm nay {local_dt.strftime('%H:%M')}"
    if local_dt.date() == (now_vn.date() + datetime.timedelta(days=1)):
        return f"đặt lại ngày mai {local_dt.strftime('%H:%M')}"
    return f"đặt lại {local_dt.strftime('%d/%m %H:%M')}"


def format_remain_vn(reset_dt, now_utc):
    if not reset_dt:
        return ""
    delta_sec = int((reset_dt - now_utc).total_seconds())
    if delta_sec <= 0:
        return "sắp đặt lại"
    total_mins = delta_sec // 60
    days = total_mins // (24 * 60)
    hours = (total_mins % (24 * 60)) // 60
    mins = total_mins % 60
    if days > 0:
        return f"còn {days} ngày {hours} giờ" if hours > 0 else f"còn {days} ngày"
    if hours > 0:
        return f"còn {hours} giờ {mins} phút" if mins > 0 else f"còn {hours} giờ"
    return f"còn {max(1, mins)} phút"


def _resolve_tz(tz_name):
    if not tz_name:
        return TZ_VN
    tz_clean = tz_name.strip()
    if tz_clean.upper() in ("UTC", "GMT", "Z"):
        return datetime.timezone.utc
    if ZoneInfo is not None:
        try:
            return ZoneInfo(tz_clean)
        except Exception:
            pass
    if "Ho_Chi_Minh" in tz_clean or "Saigon" in tz_clean or "Bangkok" in tz_clean:
        return TZ_VN
    return TZ_VN


def _parse_12h_time(hour_str, min_str, ampm):
    hour = int(hour_str)
    minute = int(min_str) if min_str else 0
    ampm_low = (ampm or "").lower()
    if ampm_low == "pm" and hour < 12:
        hour += 12
    elif ampm_low == "am" and hour == 12:
        hour = 0
    return hour, minute


def parse_claude_reset_time(reset_line, now_utc, now_vn):
    """
    Parse dòng `Resets ...` từ Claude `/usage`:
      - `Resets 7pm (Asia/Ho_Chi_Minh) · 20m of 5h`
      - `Resets Dec 24, 12pm (Asia/Ho_Chi_Minh) · day 7 of 7`
      - `Resets 7:30pm (UTC)`
      - `Resets in 3h 15m`
    Trả về (reset_iso_utc, reset_str_vn, remain_str_vn).
    """
    if not reset_line:
        return "", "", ""

    main_part = reset_line.split("·")[0].strip()
    main_part = re.sub(r"^\s*Resets\s+", "", main_part, flags=re.IGNORECASE).strip()

    # Dạng tương đối: "in 2h 15m" / "in 1d 3h"
    m_rel = re.match(
        r"^in\s+(?:(\d+)\s*d)?\s*(?:(\d+)\s*h)?\s*(?:(\d+)\s*m)?",
        main_part,
        flags=re.IGNORECASE,
    )
    if m_rel and any(m_rel.groups()):
        d = int(m_rel.group(1) or 0)
        h = int(m_rel.group(2) or 0)
        mn = int(m_rel.group(3) or 0)
        target_utc = now_utc + datetime.timedelta(days=d, hours=h, minutes=mn)
        return (
            target_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
            format_reset_vn(target_utc, now_vn),
            format_remain_vn(target_utc, now_utc),
        )

    tz_name = ""
    m_tz = re.search(r"\(([^)]+)\)", main_part)
    if m_tz:
        tz_name = m_tz.group(1).strip()
        time_part = re.sub(r"\([^)]*\)", "", main_part).strip()
    else:
        time_part = main_part

    tz_obj = _resolve_tz(tz_name)
    now_local = now_utc.astimezone(tz_obj)
    target_local = None

    # Dạng: "Dec 24, 12pm" hoặc "Dec 24, 12:30pm" hoặc "Dec 24 12pm"
    m_dt = re.match(
        r"^([A-Za-z]+)\s+(\d{1,2}),?\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)?$",
        time_part,
        flags=re.IGNORECASE,
    )
    if m_dt:
        month = MONTH_MAP.get(m_dt.group(1).lower())
        if month:
            day = int(m_dt.group(2))
            hour, minute = _parse_12h_time(m_dt.group(3), m_dt.group(4), m_dt.group(5))
            year = now_local.year
            try:
                candidate = datetime.datetime(year, month, day, hour, minute, tzinfo=tz_obj)
            except ValueError:
                candidate = None
            if candidate is not None:
                if candidate < now_local - datetime.timedelta(days=180):
                    try:
                        candidate = candidate.replace(year=year + 1)
                    except ValueError:
                        pass
                target_local = candidate

    # Dạng: "7pm" hoặc "7:30am" hoặc "19:00"
    if target_local is None:
        m_t = re.match(
            r"^(\d{1,2})(?::(\d{2}))?\s*(am|pm)?$",
            time_part,
            flags=re.IGNORECASE,
        )
        if m_t:
            hour, minute = _parse_12h_time(m_t.group(1), m_t.group(2), m_t.group(3))
            if 0 <= hour <= 23 and 0 <= minute <= 59:
                candidate = now_local.replace(hour=hour, minute=minute, second=0, microsecond=0)
                if candidate <= now_local - datetime.timedelta(minutes=1):
                    candidate += datetime.timedelta(days=1)
                target_local = candidate

    if target_local is None:
        return "", f"đặt lại {time_part}", ""

    target_utc = target_local.astimezone(datetime.timezone.utc)
    return (
        target_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        format_reset_vn(target_utc, now_vn),
        format_remain_vn(target_utc, now_utc),
    )


def normalize_claude_usage(raw_text, now_utc=None):
    """Chuyển output text của Claude `/usage` thành dict chuẩn `claude_pro`."""
    if now_utc is None:
        now_utc = datetime.datetime.now(datetime.timezone.utc)
    now_vn = now_utc.astimezone(TZ_VN)

    lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]

    parsed_by_id = {}
    order = []

    i = 0
    while i < len(lines):
        line = lines[i]
        low = line.lower()

        bucket_meta = None
        if low.startswith("current session"):
            bucket_meta = ("claude-pro-5h", "5h", "Chu kỳ 5 giờ")
        elif low.startswith("current week"):
            if "all models" in low:
                bucket_meta = ("claude-pro-weekly", "weekly", "Chu kỳ tuần (7 ngày)")
            elif "sonnet" in low:
                bucket_meta = ("claude-pro-weekly-sonnet", "weekly-sonnet", "Tuần (Sonnet)")
            elif "opus" in low:
                bucket_meta = ("claude-pro-weekly-opus", "weekly-opus", "Tuần (Opus)")
            else:
                bucket_meta = ("claude-pro-weekly", "weekly", "Chu kỳ tuần (7 ngày)")

        if bucket_meta is not None:
            b_id, window, win_label = bucket_meta
            used_pct = None
            remain_pct = None
            reset_raw = ""
            for j in range(i + 1, min(i + 4, len(lines))):
                nxt = lines[j]
                nlow = nxt.lower()
                if nlow.startswith("current session") or nlow.startswith("current week") or nlow.startswith("usage credits"):
                    break
                m_pct = re.search(r"(\d+(?:\.\d+)?)\s*%\s*(used|left|remaining)?", nxt, flags=re.IGNORECASE)
                if m_pct and used_pct is None and remain_pct is None:
                    val = float(m_pct.group(1))
                    kind = (m_pct.group(2) or "used").lower()
                    if kind in ("left", "remaining"):
                        remain_pct = max(0, min(100, round(val)))
                        used_pct = 100 - remain_pct
                    else:
                        used_pct = max(0, min(100, round(val)))
                        remain_pct = 100 - used_pct
                elif nlow.startswith("resets "):
                    reset_raw = nxt

            if remain_pct is not None:
                reset_iso, reset_str, remain_str = parse_claude_reset_time(reset_raw, now_utc, now_vn)
                if not reset_str and remain_pct == 100:
                    reset_str = "đầy 100%"
                sub_parts = [p for p in (reset_str, remain_str) if p]
                bucket_obj = {
                    "id": b_id,
                    "window": window,
                    "window_label": win_label,
                    "percent": remain_pct,
                    "used_percent": used_pct,
                    "status": status_from_pct(remain_pct),
                    "reset_iso": reset_iso,
                    "reset_str": reset_str,
                    "remain_str": remain_str,
                    "sub_info": " · ".join(sub_parts),
                }
                if b_id not in parsed_by_id:
                    order.append(b_id)
                parsed_by_id[b_id] = bucket_obj
        i += 1

    buckets = [parsed_by_id[b_id] for b_id in order]
    if not buckets:
        raise RuntimeError("Không parse được dòng hạn mức nào từ output `/usage` của Claude Code.")

    # Chọn bucket chính: ưu tiên mức % còn lại thấp nhất (bằng nhau thì ưu tiên 5h)
    main_bucket = min(
        buckets,
        key=lambda b: (b["percent"], 0 if b["window"] == "5h" else 1),
    )
    if main_bucket["window"] == "5h":
        main_label = "CÒN LẠI · 5 GIỜ"
    elif main_bucket["window"] == "weekly":
        main_label = "CÒN LẠI · TUẦN"
    else:
        main_label = f"CÒN LẠI · {main_bucket['window_label'].upper()}"

    others = [b for b in buckets if b["id"] != main_bucket["id"]]
    if others:
        o = others[0]
        o_short = "5 giờ" if o["window"] == "5h" else ("Tuần" if o["window"] == "weekly" else o["window_label"])
        summary_line = f"Đã dùng {main_bucket['used_percent']}% · {o_short}: {o['percent']}%"
    else:
        summary_line = f"Đã dùng {main_bucket['used_percent']}%"

    return {
        "title": "Claude Pro",
        "plan_tier": "PRO",
        "source": "claude /usage",
        "is_mock": False,
        "updated_at": now_vn.strftime("%H:%M"),
        "updated_date": now_vn.strftime("%d/%m/%Y"),
        "updated_iso": now_vn.isoformat(),
        "main": {
            "label": main_label,
            "percent": main_bucket["percent"],
            "used_percent": main_bucket["used_percent"],
            "status": main_bucket["status"],
            "reset_iso": main_bucket["reset_iso"],
            "reset_str": main_bucket["reset_str"],
            "remain_str": summary_line,
        },
        "buckets": buckets,
    }


def shorten_group_name(name):
    mapping = {
        "Claude and GPT models": "Claude & GPT",
        "Gemini Models": "Gemini Models",
    }
    return mapping.get(name, name)


def clean_models_description(desc):
    if not desc:
        return ""
    prefix = "Models within this group:"
    if desc.startswith(prefix):
        return desc[len(prefix):].strip()
    return desc.strip()


def normalize_agy_payload(payload, now_utc=None):
    """Chuyển JSON từ `agy usage --json` thành cấu trúc chuẩn cho renderer."""
    if now_utc is None:
        now_utc = datetime.datetime.now(datetime.timezone.utc)
    now_vn = now_utc.astimezone(TZ_VN)

    cmd_data = payload.get("command", {}).get("data", {})
    raw_groups = cmd_data.get("groups", [])

    groups = []
    sub_pools = []
    weekly_buckets = []
    all_buckets = []

    for g in raw_groups:
        raw_name = g.get("name", "Models")
        short_name = shorten_group_name(raw_name)
        models_str = clean_models_description(g.get("description", ""))
        group_buckets = []

        for b in g.get("buckets", []):
            frac = b.get("remaining_fraction")
            if frac is None:
                continue
            pct = max(0, min(100, round(float(frac) * 100)))
            window = b.get("window", "")
            if window == "weekly":
                win_label = "Chu kỳ tuần"
                win_short = "Tuần"
            elif window == "5h":
                win_label = "Chu kỳ 5 giờ"
                win_short = "5 giờ"
            else:
                win_label = b.get("name", window or "Hạn mức")
                win_short = window or "Quota"

            reset_iso = b.get("reset_time", "")
            reset_dt = parse_iso_utc(reset_iso)
            reset_str = format_reset_vn(reset_dt, now_vn)
            remain_str = format_remain_vn(reset_dt, now_utc)
            if not reset_str and pct == 100:
                reset_str = "đầy 100%"

            sub_parts = [p for p in (reset_str, remain_str) if p]
            bucket_obj = {
                "id": b.get("id", ""),
                "group": short_name,
                "window": window,
                "window_label": win_label,
                "percent": pct,
                "status": status_from_pct(pct),
                "reset_iso": reset_iso,
                "reset_str": reset_str,
                "remain_str": remain_str,
                "sub_info": " · ".join(sub_parts),
            }
            group_buckets.append(bucket_obj)
            all_buckets.append(bucket_obj)
            if window == "weekly":
                weekly_buckets.append(bucket_obj)

            sub_pools.append({
                "name": f"{short_name} · {win_short}",
                "percent": pct,
                "status": bucket_obj["status"],
                "window": window,
                "window_label": win_label,
                "reset_iso": reset_iso,
                "reset_str": reset_str,
                "remain_str": remain_str,
                "sub_info": bucket_obj["sub_info"],
            })

        if group_buckets:
            groups.append({
                "name": short_name,
                "raw_name": raw_name,
                "models": models_str,
                "buckets": group_buckets,
            })

    if not all_buckets:
        raise RuntimeError("`agy usage --json` không có bucket quota nào.")

    summary_source = weekly_buckets if weekly_buckets else all_buckets
    avg_pct = round(sum(b["percent"] for b in summary_source) / len(summary_source))
    min_bucket = min(summary_source, key=lambda b: b["percent"])

    dated_buckets = [
        (parse_iso_utc(b["reset_iso"]), b)
        for b in summary_source
        if b.get("reset_iso")
    ]
    dated_buckets = [(dt, b) for dt, b in dated_buckets if dt is not None]
    if dated_buckets:
        dated_buckets.sort(key=lambda pair: pair[0])
        next_dt, _ = dated_buckets[0]
        main_reset = format_reset_vn(next_dt, now_vn)
    else:
        main_reset = ""

    main_label = "TRUNG BÌNH TUẦN" if weekly_buckets else "TỔNG HỢP"
    remain_summary = f"Thấp nhất: {min_bucket['group']} ({min_bucket['percent']}%)"

    return {
        "title": "Antigravity Quota",
        "source": "agy usage --json",
        "is_mock": False,
        "updated_at": now_vn.strftime("%H:%M"),
        "updated_date": now_vn.strftime("%d/%m/%Y"),
        "updated_iso": now_vn.isoformat(),
        "main": {
            "label": main_label,
            "percent": avg_pct,
            "status": status_from_pct(avg_pct),
            "reset_str": main_reset,
            "remain_str": remain_summary,
            "elapsed_pct": 0,
        },
        "groups": groups,
        "sub_pools": sub_pools,
    }


def quota_fingerprint(data):
    """So sánh phần dữ liệu thực (bỏ qua timestamp) để tránh commit rỗng khi không có thay đổi."""
    if not isinstance(data, dict):
        return None
    buckets = []
    for g in data.get("groups", []):
        for b in g.get("buckets", []):
            buckets.append((b.get("id"), b.get("percent"), b.get("reset_iso")))
    if not buckets:
        for sp in data.get("sub_pools", []):
            buckets.append((sp.get("name"), sp.get("percent"), sp.get("reset_iso")))
    claude_buckets = []
    cp = data.get("claude_pro")
    if isinstance(cp, dict):
        for b in cp.get("buckets", []):
            claude_buckets.append((b.get("id"), b.get("percent"), b.get("reset_iso")))
    return {
        "main_percent": data.get("main", {}).get("percent"),
        "buckets": buckets,
        "claude_buckets": claude_buckets,
    }


def has_meaningful_change(old_data, new_data):
    return quota_fingerprint(old_data) != quota_fingerprint(new_data)


def read_local_json(path):
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def push_via_github_api(content_text, repo, branch, remote_path, token, force=False, new_data=None):
    """Cập nhật file lên GitHub qua Contents REST API."""
    api_url = f"https://api.github.com/repos/{repo}/contents/{remote_path}"
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "kindle-dashboard-quota-sync",
        "X-GitHub-Api-Version": "2022-11-28",
    }

    sha = None
    remote_data = None
    get_req = urllib.request.Request(f"{api_url}?ref={branch}", headers=headers, method="GET")
    try:
        with urllib.request.urlopen(get_req, timeout=20) as resp:
            meta = json.loads(resp.read().decode("utf-8"))
            sha = meta.get("sha")
            raw_b64 = meta.get("content", "")
            if raw_b64:
                remote_data = json.loads(base64.b64decode(raw_b64).decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code != 404:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"GitHub GET lỗi {exc.code}: {detail}")

    if not force and remote_data is not None and not has_meaningful_change(remote_data, new_data):
        print("[sync] Quota trên GitHub không đổi — bỏ qua commit.")
        return False

    body = {
        "message": f"chore: sync AI quota ({new_data['updated_at']} ICT)",
        "content": base64.b64encode(content_text.encode("utf-8")).decode("ascii"),
        "branch": branch,
    }
    if sha:
        body["sha"] = sha

    put_req = urllib.request.Request(
        api_url,
        data=json.dumps(body).encode("utf-8"),
        headers={**headers, "Content-Type": "application/json"},
        method="PUT",
    )
    try:
        with urllib.request.urlopen(put_req, timeout=20) as resp:
            res = json.loads(resp.read().decode("utf-8"))
            commit_sha = res.get("commit", {}).get("sha", "")[:7]
            print(f"[sync] Đã đẩy lên GitHub qua API (commit {commit_sha}).")
            return True
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"GitHub PUT lỗi {exc.code}: {detail}")


def push_via_git_cli(repo_root, branch, updated_at):
    """Commit và push data/quota.json bằng git CLI trong repo local."""
    def run_git(*args):
        return subprocess.run(
            ["git", "-C", str(repo_root), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
            **_subprocess_kwargs(),
        )

    add_res = run_git("add", REMOTE_PATH)
    if add_res.returncode != 0:
        raise RuntimeError(f"git add lỗi: {add_res.stderr.strip()}")

    diff_res = run_git("diff", "--cached", "--quiet", "--", REMOTE_PATH)
    if diff_res.returncode == 0:
        print("[sync] Không có thay đổi staged cho data/quota.json.")
        return False

    commit_msg = f"chore: sync AI quota ({updated_at} ICT)"
    commit_res = run_git("commit", "-m", commit_msg, "--", REMOTE_PATH)
    if commit_res.returncode != 0:
        raise RuntimeError(f"git commit lỗi: {commit_res.stderr.strip()}")

    pull_res = run_git("pull", "--rebase", "origin", branch)
    if pull_res.returncode != 0:
        raise RuntimeError(f"git pull --rebase lỗi: {pull_res.stderr.strip()}")

    push_res = run_git("push", "origin", branch)
    if push_res.returncode != 0:
        raise RuntimeError(f"git push lỗi: {push_res.stderr.strip()}")

    print("[sync] Đã commit & push data/quota.json qua git CLI.")
    return True


def main():
    parser = argparse.ArgumentParser(description="Đồng bộ AI Quota (Antigravity + Claude Pro) lên Kindle Dashboard.")
    parser.add_argument("--dry-run", action="store_true", help="Chỉ lấy và in JSON ra stdout, không ghi file hoặc push.")
    parser.add_argument("--no-push", action="store_true", help="Chỉ ghi file data/quota.json local, không push lên GitHub.")
    parser.add_argument("--force", action="store_true", help="Luôn push kể cả khi % quota và thời gian reset không đổi.")
    parser.add_argument("--git-push", action="store_true", help="Ưu tiên push bằng git CLI thay vì GitHub REST API.")
    parser.add_argument("--skip-claude", action="store_true", help="Bỏ qua đồng bộ Claude Pro (chỉ lấy Antigravity).")
    parser.add_argument("--log-file", default="", help="Ghi thêm log ra file (hữu ích khi chạy nền bằng pythonw.exe).")
    args = parser.parse_args()

    log_fp = None
    if args.log_file:
        log_path = pathlib.Path(args.log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        if log_path.exists() and log_path.stat().st_size > 512 * 1024:
            log_path.write_text("", encoding="utf-8")
        log_fp = open(log_path, "a", encoding="utf-8")
        sys.stdout = log_fp
        sys.stderr = log_fp
        print(f"--- {datetime.datetime.now(TZ_VN).isoformat(timespec='seconds')} ---")

    load_env_files()

    old_local = read_local_json(DATA_FILE)

    agy_bin = find_agy_binary()
    raw_payload = fetch_agy_usage(agy_bin)
    new_data = normalize_agy_payload(raw_payload)

    # Lấy thêm Claude Pro (chịu lỗi: nếu lỗi tạm thời thì giữ số liệu cũ và cảnh báo)
    if not args.skip_claude:
        claude_bin = find_claude_binary()
        if claude_bin:
            try:
                raw_claude = fetch_claude_usage_text(claude_bin, cwd=REPO_ROOT)
                claude_data = normalize_claude_usage(raw_claude)
                new_data["claude_pro"] = claude_data
                new_data["source"] = "agy usage --json + claude /usage"
            except Exception as exc:
                print(f"[sync] Cảnh báo không lấy được Claude Pro quota: {exc}", file=sys.stderr)
                if isinstance(old_local, dict) and old_local.get("claude_pro"):
                    new_data["claude_pro"] = old_local["claude_pro"]
                    print("[sync] Giữ nguyên dữ liệu Claude Pro gần nhất.", file=sys.stderr)
        else:
            print("[sync] Không tìm thấy lệnh `claude` — bỏ qua Claude Pro.", file=sys.stderr)

    content_text = json.dumps(new_data, ensure_ascii=False, indent=2) + "\n"

    if args.dry_run:
        print(content_text)
        return 0

    changed_local = has_meaningful_change(old_local, new_data)

    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    if args.force or changed_local or old_local is None:
        DATA_FILE.write_text(content_text, encoding="utf-8")
        cp_info = ""
        if isinstance(new_data.get("claude_pro"), dict):
            cp_info = f", claude_pro={new_data['claude_pro']['main']['percent']}%"
        print(f"[sync] Đã ghi {DATA_FILE} (agy={new_data['main']['percent']}%{cp_info}, updated={new_data['updated_at']}).")
    else:
        print(f"[sync] Quota local không đổi (agy={new_data['main']['percent']}%) — giữ nguyên file.")

    if args.no_push:
        return 0

    token = os.environ.get("GITHUB_TOKEN", "").strip()
    repo = os.environ.get("GITHUB_REPO", DEFAULT_REPO).strip() or DEFAULT_REPO
    branch = os.environ.get("GITHUB_BRANCH", DEFAULT_BRANCH).strip() or DEFAULT_BRANCH

    if token and not args.git_push:
        push_via_github_api(
            content_text=content_text,
            repo=repo,
            branch=branch,
            remote_path=REMOTE_PATH,
            token=token,
            force=args.force,
            new_data=new_data,
        )
    else:
        if args.force or changed_local or old_local is None:
            push_via_git_cli(REPO_ROOT, branch, new_data["updated_at"])
        else:
            print("[sync] Quota không đổi — bỏ qua git push.")

    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print(f"[sync] LỖI: {exc}", file=sys.stderr)
        sys.exit(1)
