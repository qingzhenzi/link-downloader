"""子进程相关的跨平台小工具：隐藏控制台、结束进程树、后台优先级、进程枚举。"""
from __future__ import annotations

import os
import signal
import subprocess
import time

from .paths import IS_LINUX, IS_POSIX, IS_WINDOWS


def no_window_kwargs() -> dict:
    """等价于 Windows 的 CREATE_NO_WINDOW；其它系统不需要也不认识这个参数。"""
    if IS_WINDOWS:
        return {'creationflags': getattr(subprocess, 'CREATE_NO_WINDOW', 0)}
    return {}


def low_priority_flag() -> int:
    """Windows 的 BELOW_NORMAL_PRIORITY_CLASS；POSIX 由后台 nice 处理。"""
    if IS_WINDOWS:
        return getattr(subprocess, 'BELOW_NORMAL_PRIORITY_CLASS', 0)
    return 0


def window_kwargs(flags: int = 0) -> dict:
    """为 subprocess 准备创建参数：Windows 合并 creationflags，其它系统返回空。"""
    if IS_WINDOWS:
        return {'creationflags': (flags or 0) | getattr(subprocess, 'CREATE_NO_WINDOW', 0)}
    return {}


def set_background_priority(pid: int, args) -> None:
    """把后台重活进程调成低优先级（失败不影响运行）。"""
    if not _is_background(args):
        return
    try:
        if IS_POSIX:
            os.setpriority(os.PRIO_PROCESS, int(pid), 10)
    except (OSError, AttributeError):
        pass


def _program(args) -> str:
    first = (args[0] if args else '') if isinstance(args, (list, tuple)) else args
    if isinstance(first, bytes):
        first = first.decode(errors='ignore')
    if not isinstance(first, (str, os.PathLike)):
        return ''
    first = os.fspath(first)
    if isinstance(args, str):
        first = first[1:].split('"', 1)[0] if first.startswith('"') else first.split(' ', 1)[0]
    return os.path.splitext(os.path.basename(first))[0].lower()


def _is_background(args) -> bool:
    return _program(args) in {'ffmpeg', 'ffprobe', 'pan-engine'}


def kill_process_tree(proc_or_pid, force: bool = True, timeout: float = 3.0) -> None:
    """结束进程及其子进程。传入 Popen 或 pid 都可以。"""
    proc = proc_or_pid if isinstance(proc_or_pid, subprocess.Popen) else None
    pid = int(proc.pid if proc is not None else proc_or_pid)
    if IS_WINDOWS:
        args = ['taskkill', '/PID', str(pid)]
        if force:
            args.insert(1, '/F')
            args.insert(2, '/T')
        try:
            subprocess.run(args, capture_output=True, timeout=10, **no_window_kwargs())
        except (OSError, subprocess.SubprocessError):
            pass
        if proc is not None:
            try:
                proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                pass
        return
    if IS_POSIX:
        try:
            pgid = os.getpgid(pid)
        except OSError:
            pgid = None
        sig = signal.SIGKILL if force else signal.SIGTERM
        # 只结束独立进程组；不要误杀整个应用所在的进程组。
        if pgid is not None and pgid != os.getpgrp():
            try:
                os.killpg(pgid, sig)
            except OSError:
                pass
        try:
            os.kill(pid, sig)
        except OSError:
            pass
        if proc is not None:
            try:
                proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                if not force:
                    kill_process_tree(proc, force=True, timeout=timeout)
        return
    try:
        if proc is not None:
            proc.kill()
    except OSError:
        pass


def terminate_pid(pid: int, force: bool = False, timeout: float = 5.0) -> None:
    """结束单个进程；Linux 先 SIGTERM 等一会儿再 SIGKILL，让浏览器把 Cookie 写回磁盘。"""
    if IS_WINDOWS:
        args = ['taskkill', '/PID', str(int(pid))]
        if force:
            args[1:1] = ['/F', '/T']
        try:
            subprocess.run(args, capture_output=True, timeout=10, **no_window_kwargs())
        except (OSError, subprocess.SubprocessError):
            pass
        return
    try:
        os.kill(int(pid), signal.SIGKILL if force else signal.SIGTERM)
    except OSError:
        return
    if force:
        return
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            os.kill(int(pid), 0)
        except OSError:
            return
        time.sleep(0.1)
    try:
        os.kill(int(pid), signal.SIGKILL)
    except OSError:
        pass


def process_commands() -> list[tuple[int, list[str]]]:
    """当前进程和命令行（Linux 读 /proc；找不到时返回空）。"""
    if not IS_LINUX:
        return []
    out: list[tuple[int, list[str]]] = []
    try:
        names = os.listdir('/proc')
    except OSError:
        return out
    for name in names:
        if not name.isdigit():
            continue
        pid = int(name)
        if pid == os.getpid():
            continue
        try:
            with open(f'/proc/{pid}/cmdline', 'rb') as f:
                raw = f.read()
        except OSError:
            continue
        if not raw:
            continue
        parts = [p.decode('utf-8', 'replace') for p in raw.split(b'\0') if p]
        if parts:
            out.append((pid, parts))
    return out
