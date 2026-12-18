#!/usr/bin/env python3
"""
sync_quota.py — Lấy AI Quota thực tế từ Antigravity CLI (`agy usage --json`)
và cập nhật lên `data/quota.json` (qua GitHub REST API hoặc git CLI).

Hoạt động chỉ bằng thư viện chuẩn Python 3.8+ (không cần cài thêm package),
tương thích cả Windows (Task Scheduler) và Linux VPS (cron).
"""
import argparse
import base64
import datetime
import json
import os
import pathlib
import shutil
import subprocess
import sys
import urllib.error
import urllib.request

TZ_VN = datetime.timezone(datetime.timedelta(hours=7))
REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA_FILE = REPO_ROOT / "data" / "quota.json"
DEFAULT_REPO = "dungaipro2025/kindle-dashboard"
DEFAULT_BRANCH = "main"
REMOTE_PATH = "data/quota.json"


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
    return {
        "main_percent": data.get("main", {}).get("percent"),
        "buckets": buckets,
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
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "User-Agent": "kindle-dashboard-sync",
        "X-GitHub-Api-Version": "2022-11-28",
    }

    sha = None
    remote_data = None
    req = urllib.request.Request(f"{api_url}?ref={branch}", headers=headers, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            meta = json.loads(resp.read().decode("utf-8"))
            sha = meta.get("sha")
            raw_b64 = meta.get("content", "")
            if raw_b64:
                remote_data = json.loads(base64.b64decode(raw_b64).decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code != 404:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"GitHub GET lỗi {exc.code}: {detail}")

    if not force and remote_data is not None and new_data is not None:
        if not has_meaningful_change(remote_data, new_data):
            print("[sync] Quota không đổi so với GitHub — bỏ qua push.")
            return False

    body = {
        "message": f"chore: sync Antigravity quota ({new_data.get('updated_at', '')} ICT)",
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

    commit_msg = f"chore: sync Antigravity quota ({updated_at} ICT)"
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
    parser = argparse.ArgumentParser(description="Đồng bộ Antigravity Quota lên Kindle Dashboard.")
    parser.add_argument("--dry-run", action="store_true", help="Chỉ lấy và in JSON ra stdout, không ghi file hoặc push.")
    parser.add_argument("--no-push", action="store_true", help="Chỉ ghi file data/quota.json local, không push lên GitHub.")
    parser.add_argument("--force", action="store_true", help="Luôn push kể cả khi % quota và thời gian reset không đổi.")
    parser.add_argument("--git-push", action="store_true", help="Ưu tiên push bằng git CLI thay vì GitHub REST API.")
    parser.add_argument("--log-file", default="", help="Ghi thêm log ra file (hữu ích khi chạy nền bằng pythonw.exe).")
    args = parser.parse_args()

    log_fp = None
    if args.log_file:
        log_path = pathlib.Path(args.log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        # Giữ log gọn dưới 512 KB
        if log_path.exists() and log_path.stat().st_size > 512 * 1024:
            log_path.write_text("", encoding="utf-8")
        log_fp = open(log_path, "a", encoding="utf-8")
        sys.stdout = log_fp
        sys.stderr = log_fp
        print(f"--- {datetime.datetime.now(TZ_VN).isoformat(timespec='seconds')} ---")

    load_env_files()

    agy_bin = find_agy_binary()
    raw_payload = fetch_agy_usage(agy_bin)
    new_data = normalize_agy_payload(raw_payload)
    content_text = json.dumps(new_data, ensure_ascii=False, indent=2) + "\n"

    if args.dry_run:
        print(content_text)
        return 0

    old_local = read_local_json(DATA_FILE)
    changed_local = has_meaningful_change(old_local, new_data)

    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    if args.force or changed_local or old_local is None:
        DATA_FILE.write_text(content_text, encoding="utf-8")
        print(f"[sync] Đã ghi {DATA_FILE} (main={new_data['main']['percent']}%, updated={new_data['updated_at']}).")
    else:
        print(f"[sync] Quota local không đổi (main={new_data['main']['percent']}%) — giữ nguyên file.")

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
