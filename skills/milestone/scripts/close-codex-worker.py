#!/usr/bin/env python3
"""끝난 Codex 워커의 대화를 Codex 에서 영구 삭제해 ChatGPT · Codex 앱 목록에서 치운다.

Orca 는 worker_done 뒤 워커 터미널을 닫지만 Codex 대화 기록은 남아서 앱 목록에 계속 보인다.
이 스크립트는 정리가 끝난(settled) Codex 워커만 골라 터미널을 바로 닫고(worker-release),
워커의 첫 지시문에 들어 있는 Dispatch ID 로 대화를 찾아 `codex delete` 한다.
보고는 보고 파일과 Orca 메일에 남으므로 대화 기록이 없어도 조정자가 잃는 것은 없다.

  close-codex-worker.py --dispatch <id> [--dispatch <id> …]   워커 하나씩
  close-codex-worker.py --run <run_id>                        그 Run 의 끝난 Codex 워커 전부
  --archive                                                   삭제 대신 보관 (codex unarchive 로 되돌릴 수 있다)

Codex 앱에서 사용자가 이미 연 대화는 앱이 붙잡고 있어서 CLI 로 지울 수 없다. 그때는 그렇다고 알린다.
종료 코드: 0 = 전부 처리했거나 건너뜀, 1 = 지우지 못한 대화가 있음, 2 = 실행 오류.
"""

import argparse
import json
import os
import shlex
import subprocess
import sys
import time
from pathlib import Path

# 대화 파일을 찾는 범위 (최근 수정된 파일만)
SCAN_DAYS = 14
# 첫 지시문은 대화 파일 앞쪽에 있다 (시스템 · 개발자 메시지 다음)
HEAD_LINES = 80
PREAMBLE = "You are working inside Orca"


def codex_home() -> Path:
    return Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")


def orca_cmd():
    return shlex.split(os.environ.get("ORCA_CLI_COMMAND") or "orca")


def orca_json(args):
    try:
        out = subprocess.run(orca_cmd() + args + ["--json"], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, f"could not run orca: {e}"
    try:
        data = json.loads(out.stdout)
    except json.JSONDecodeError:
        return None, (out.stderr or out.stdout).strip()[:300]
    if not data.get("ok", True):
        return None, json.dumps(data.get("error"))[:300]
    return data.get("result", data), None


def run_dispatches(run_id):
    # worker-list 는 한 번에 최대 100줄이라 nextCursor 로 끝까지 넘긴다
    ids, cursor = [], None
    while True:
        args = ["orchestration", "worker-list", "--run", run_id, "--limit", "100"]
        if cursor:
            args += ["--cursor", cursor]
        result, err = orca_json(args)
        if err:
            sys.exit(f"orca worker-list failed: {err}")
        rows = result.get("workers") or result.get("rows") or []
        ids += [r["dispatchId"] for r in rows if r.get("dispatchId")]
        cursor = result.get("nextCursor")
        if not cursor:
            return ids


def worker_info(dispatch_id):
    result, err = orca_json(["orchestration", "worker-show", "--dispatch", dispatch_id, "--full"])
    if err:
        return None, err
    worker = result.get("worker") or {}
    opts = worker.get("startOptions") or {}
    launch = (opts.get("launch") or {}).get("effective") or {}
    agent = launch.get("agent") or opts.get("agent") or ""
    return {"agent": agent, "stage": worker.get("stage"), "state": worker.get("state")}, None


def is_worker_thread(path: Path, dispatch_id: str) -> bool:
    # 워커가 받은 Orca 지시문(사용자 메시지)에 이 Dispatch ID 가 있어야 한다.
    # 조정자 대화에도 같은 ID 가 나올 수 있어서 지시문 첫머리까지 함께 본다.
    needle = f"--dispatch-id {dispatch_id}"
    try:
        with path.open(encoding="utf-8", errors="replace") as fh:
            for i, line in enumerate(fh):
                if i >= HEAD_LINES:
                    return False
                if needle not in line or PREAMBLE not in line:
                    continue
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue
                payload = rec.get("payload") or {}
                if payload.get("role") == "user" or payload.get("type") == "user_message":
                    return True
    except OSError:
        return False
    return False


def find_threads(dispatch_id, include_archived: bool):
    # 보관된 대화는 archived_sessions 로 옮겨진다. 보관할 때는 sessions 만, 지울 때는 보관된 것도 찾는다
    home = codex_home()
    paths = list((home / "sessions").glob("*/*/*/rollout-*.jsonl"))
    if include_archived:
        paths += list((home / "archived_sessions").glob("rollout-*.jsonl"))
    since = time.time() - SCAN_DAYS * 86400
    hits = []
    for path in paths:
        try:
            if path.stat().st_mtime < since:
                continue
        except OSError:
            continue
        if is_worker_thread(path, dispatch_id):
            # 파일 이름 끝 36자가 대화 id (rollout-<시각>-<uuid>.jsonl)
            hits.append(path.stem[-36:])
    return hits


def lock_holder(thread_id):
    lock = codex_home() / "thread-writer-locks" / f"{thread_id}.lock"
    if not lock.exists():
        return None
    try:
        pids = subprocess.run(["lsof", "-t", str(lock)], capture_output=True, text=True, timeout=10).stdout.split()
    except (OSError, subprocess.TimeoutExpired):
        return None
    for pid in pids:
        cmd = subprocess.run(["ps", "-o", "command=", "-p", pid], capture_output=True, text=True).stdout.strip()
        if cmd:
            return cmd
    return None


def held_by_app(cmd) -> bool:
    return bool(cmd) and ("ChatGPT.app" in cmd or "Codex.app" in cmd)


def codex_remove(thread_id, archive: bool, wait: int):
    args = ["codex", "archive", thread_id] if archive else ["codex", "delete", "--force", thread_id]
    deadline = time.time() + wait
    while True:
        out = subprocess.run(args, capture_output=True, text=True, timeout=60)
        text = (out.stdout + out.stderr).strip()
        if out.returncode == 0 and "fail" not in text.lower():
            return True, text
        holder = lock_holder(thread_id)
        if held_by_app(holder):
            return False, "opened in the ChatGPT/Codex app, which holds it; archive or delete it there"
        if time.time() >= deadline:
            return False, text or "codex refused"
        # 워커 터미널이 막 닫히는 중이면 잠금이 곧 풀린다
        time.sleep(3)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--dispatch", action="append", default=[], help="settled Codex worker Dispatch ID (repeatable)")
    p.add_argument("--run", help="every settled Codex worker of this Run")
    p.add_argument("--archive", action="store_true", help="archive instead of deleting permanently")
    p.add_argument("--wait", type=int, default=20, help="seconds to wait for the worker terminal to let go")
    a = p.parse_args()
    if not a.dispatch and not a.run:
        p.error("give --dispatch or --run")

    ids = list(a.dispatch) + (run_dispatches(a.run) if a.run else [])
    verb = "archived" if a.archive else "deleted"
    failed = False
    for dispatch_id in dict.fromkeys(ids):
        info, err = worker_info(dispatch_id)
        if err:
            print(f"{dispatch_id}: skipped (worker-show failed: {err})")
            continue
        if not info["agent"].startswith("codex"):
            continue
        if info["stage"] != "settled":
            print(f"{dispatch_id}: skipped (worker not settled: {info['stage']})")
            continue
        # 자동 해제(약 2분 뒤)를 기다리지 않고 터미널을 바로 닫는다. 이미 닫혔으면 아무 일도 없다
        orca_json(["orchestration", "worker-release", "--dispatch", dispatch_id])
        threads = find_threads(dispatch_id, include_archived=not a.archive)
        if not threads:
            print(f"{dispatch_id}: nothing to do (no Codex conversation left)")
            continue
        for thread_id in threads:
            ok, msg = codex_remove(thread_id, a.archive, a.wait)
            if ok:
                print(f"{dispatch_id}: {verb} {thread_id}")
            else:
                failed = True
                print(f"{dispatch_id}: NOT {verb} {thread_id} ({msg})")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
