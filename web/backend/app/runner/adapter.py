"""适配器：把原有 sign_final.py 包成可被 Worker 调用的子进程。

设计要点
- 以子进程运行，天然隔离，可被超时 kill、可被取消
- 凭据经环境变量传入（不落盘、不进 argv，避免 ps 泄漏）
- 解析脚本 stdout 的 `[n] xxx` 行协议，转成结构化进度事件
- 本文件是 Web 层唯一接触原有脚本的地方；脚本本身不改动
"""
import asyncio
import os
import re
import sys
from collections.abc import AsyncIterator
from dataclasses import dataclass, field

from ..security import redact

# 仓库根：优先读环境变量（容器内挂载到 /repo），否则按源码位置推断
REPO_ROOT = os.environ.get("REPO_ROOT") or os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
SCRIPT = os.path.join(REPO_ROOT, "sign_final.py")
VENV_PY = os.path.join(REPO_ROOT, ".venv", "bin", "python")

# 步骤行：`[3] 围栏=...`
_STEP_RE = re.compile(r"^\[(\d+)\]\s*(.+)$")
# 验证码信号：`[CAPTCHA] 苹果` —— 脚本出图后等网页提交格子号
_CAPTCHA_RE = re.compile(r"^\[CAPTCHA\]\s*(.+)$")
# 链式异常的连接行（Python 3 会插入这些行把多段 traceback 串起来）
_CHAIN_RE = re.compile(r"^(During handling of the above exception|The above exception was the direct cause)")


@dataclass
class RunResult:
    """一次执行的终态。"""
    ok: bool
    exit_code: int
    step: str = ""
    error_code: str = ""
    error_message: str = ""
    events: list[dict] = field(default_factory=list)


def _python() -> str:
    """优先用仓库自带 venv，回退到当前解释器。"""
    return VENV_PY if os.path.exists(VENV_PY) else sys.executable


def _classify(line: str) -> tuple[str, str]:
    """把一行输出分类成 (level, message)，并做脱敏。"""
    low = line.lower()
    if any(k in low for k in ("失败", "error", "traceback", "exception", "!!")):
        return "error", redact(line)
    if any(k in low for k in ("警告", "warn")):
        return "warn", redact(line)
    return "info", redact(line)


async def run_sign(*, student_id: str, password: str, dry_run: bool = False,
                   timeout: int = 180, position: str = "", longitude: str = "",
                   latitude: str = "", photo: str = "", device_id: str = "",
                   label: str = "", task_uid: str = "",
                   should_cancel=None) -> AsyncIterator[dict]:
    """执行 sign_final.py，逐行产出事件。

    产出的事件形如：
      {"type": "log",   "level": "info", "message": "登录 OK"}
      {"type": "step",  "step": "登录 OK"}
      {"type": "captcha", "target": "苹果"}      # 需要人工识图，前端弹面板
      {"type": "done",  "ok": true, "exit_code": 0, "error_code": "", "error_message": ""}

    should_cancel: 可选的无参可调用对象，返回 True 时终止子进程。
    """
    if not os.path.exists(SCRIPT):
        yield {"type": "done", "ok": False, "exit_code": -1,
               "error_code": "script_missing", "error_message": "未找到 sign_final.py"}
        return

    env = dict(os.environ)
    env["CPD_USER"] = student_id
    env["CPD_PASS"] = password          # 只走环境变量，不落盘
    # 这些环境变量会让脚本只签这一个账号（优先于 accounts.json）
    if label:
        env["CPD_LABEL"] = label
    if photo:
        env["CPD_PHOTO"] = photo
    if device_id:
        env["CPD_DEVICE_ID"] = device_id
    # 传 task_uid → 脚本走 Web 交互式验证码（出图后等网页提交格子号）
    if task_uid:
        env["CPD_TASK_UID"] = task_uid
    # 位置可由账号配置覆盖（真机发的是反地理编码地址，不是围栏名）
    if position:
        env["CPD_POSITION"] = position
    if longitude:
        env["CPD_LON"] = longitude
    if latitude:
        env["CPD_LAT"] = latitude
    env["PYTHONUNBUFFERED"] = "1"
    if dry_run:
        env["CPD_DRY_RUN"] = "1"

    args = [_python(), SCRIPT] + (["--dry"] if dry_run else [])

    try:
        proc = await asyncio.create_subprocess_exec(
            *args, cwd=REPO_ROOT, env=env,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
    except Exception as exc:
        yield {"type": "done", "ok": False, "exit_code": -1,
               "error_code": "spawn_failed", "error_message": redact(str(exc))}
        return

    killed = False

    async def watchdog():
        """超时或收到取消信号时终止子进程。"""
        nonlocal killed
        loop = asyncio.get_event_loop()
        deadline = loop.time() + timeout
        while proc.returncode is None:
            if loop.time() > deadline:
                killed = True
                proc.kill()
                return
            if should_cancel and should_cancel():
                killed = True
                proc.kill()
                return
            await asyncio.sleep(0.5)

    watcher = asyncio.create_task(watchdog())
    last_step = ""
    trace: list[str] = []          # 当前 traceback 段
    pending: str = ""              # 待定异常行：若后面跟着链式连接行则丢弃

    def fold_trace() -> str:
        """取本段最后一条真正的异常行。"""
        exc = next((l for l in reversed(trace)
                    if l and not l[0].isspace() and "Traceback" not in l), "")
        return (exc or (trace[-1] if trace else "脚本异常退出")).strip()

    try:
        assert proc.stdout is not None
        async for raw in proc.stdout:
            line = raw.decode("utf-8", "replace").rstrip()
            if not line or line.startswith(("  warnings.warn", "  [1] captcha=")):
                continue

            # A) 链式连接行：丢弃上一段的待定异常，继续累积下一段
            if _CHAIN_RE.match(line):
                pending = ""
                trace.clear()
                continue

            # B) 新的 traceback 起点：先吐出上一段的待定异常
            if "Traceback (most recent call last)" in line:
                if pending:
                    yield {"type": "log", "level": "error", "message": redact(pending)}
                    pending = ""
                trace = [line]
                continue

            # C) traceback 内部
            if trace:
                trace.append(line)
                if line and not line[0].isspace():
                    # 异常行：先挂起，等下一行判断是否还有链式段
                    pending = fold_trace()
                    trace.clear()
                continue

            # D) 普通行：先补吐待定异常，再处理本行
            if pending:
                yield {"type": "log", "level": "error", "message": redact(pending)}
                pending = ""

            mc = _CAPTCHA_RE.match(line)
            if mc:
                yield {"type": "captcha", "target": redact(mc.group(1))}
                continue
            m = _STEP_RE.match(line)
            if m:
                last_step = m.group(2)
                yield {"type": "step", "step": redact(last_step)}
            level, msg = _classify(line)
            yield {"type": "log", "level": level, "message": msg}

        if pending:
            yield {"type": "log", "level": "error", "message": redact(pending)}
        elif trace:
            yield {"type": "log", "level": "error", "message": redact(fold_trace())}
        code = await proc.wait()
    finally:
        watcher.cancel()

    ok = (code == 0) and not killed
    if killed:
        yield {"type": "done", "ok": False, "exit_code": code,
               "error_code": "timeout_or_cancelled", "error_message": "任务超时或被取消"}
    else:
        yield {"type": "done", "ok": ok, "exit_code": code,
               "error_code": "" if ok else "sign_failed",
               "error_message": "" if ok else (last_step or "脚本返回非零退出码")}
