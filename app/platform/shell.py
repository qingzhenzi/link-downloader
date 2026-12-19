"""用系统默认程序打开文件/网址、在文件管理器里显示、移到回收站。"""
from __future__ import annotations

import os
import shutil
import subprocess
from urllib.parse import urlparse

from .paths import IS_LINUX, IS_MACOS, IS_WINDOWS

# 独立导入避免循环：process.no_window_kwargs 不含 Qt。
from . import process


def open_path(path_or_url: str) -> bool:
    """打开本地文件/目录，或者 http(s) 网址。优先 Qt，失败时退回桌面命令。"""
    value = os.fspath(path_or_url) if path_or_url is not None else ''
    if not value:
        return False
    parsed = urlparse(value)
    is_url = parsed.scheme in ('http', 'https', 'mailto')
    if not is_url and not os.path.exists(value):
        return False
    try:
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        if is_url:
            if QDesktopServices.openUrl(QUrl(value)):
                return True
        else:
            if QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.abspath(value))):
                return True
    except Exception:  # noqa: BLE001 - 没有 Qt 或桌面没有默认程序时走下面的命令
        pass
    try:
        if IS_WINDOWS:
            os.startfile(value)  # type: ignore[attr-defined]
            return True
        if IS_MACOS:
            subprocess.Popen(['open', value], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
        opener = shutil.which('xdg-open')
        if not opener:
            return False
        subprocess.Popen([opener, value], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, **process.no_window_kwargs())
        return True
    except OSError:
        return False


def reveal_path(path: str) -> bool:
    """在文件管理器里显示文件；文件不存在时尽量打开父目录。"""
    value = os.fspath(path) if path is not None else ''
    if not value:
        return False
    target = os.path.abspath(value)
    if IS_WINDOWS:
        if os.path.isdir(target):
            return open_path(target)
        try:
            if os.path.exists(target):
                subprocess.Popen(['explorer', '/select,', os.path.normpath(target)],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **process.no_window_kwargs())
                return True
        except OSError:
            return open_path(os.path.dirname(target))
    if IS_MACOS:
        try:
            if os.path.exists(target):
                subprocess.Popen(['open', '-R', target], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return True
        except OSError:
            pass
    directory = target if os.path.isdir(target) else os.path.dirname(target)
    while directory and not os.path.isdir(directory) and os.path.dirname(directory) != directory:
        directory = os.path.dirname(directory)
    return open_path(directory) if directory and os.path.isdir(directory) else False


def trash_path(path: str) -> bool:
    """移到回收站；失败返回 False（调用方可以提示或改成删除）。"""
    value = os.fspath(path) if path is not None else ''
    if not value or not os.path.exists(value):
        return False
    target = os.path.abspath(value)
    if IS_WINDOWS:
        try:
            import ctypes

            class SHFILEOPSTRUCTW(ctypes.Structure):
                _fields_ = [('hwnd', ctypes.c_void_p), ('wFunc', ctypes.c_uint), ('pFrom', ctypes.c_wchar_p),
                            ('pTo', ctypes.c_wchar_p), ('fFlags', ctypes.c_uint16), ('fAnyOperationsAborted', ctypes.c_int),
                            ('hNameMappings', ctypes.c_void_p), ('lpszProgressTitle', ctypes.c_wchar_p)]

            op = SHFILEOPSTRUCTW(None, 3, target + '\0', None, 0x40 | 0x10 | 0x4 | 0x400, 0, None, None)
            return ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op)) == 0 and not os.path.exists(target)
        except Exception:  # noqa: BLE001
            return False
    if IS_LINUX:
        gio = shutil.which('gio')
        if gio:
            try:
                r = subprocess.run([gio, 'trash', '--', target], capture_output=True, timeout=30,
                                   **process.no_window_kwargs())
                if r.returncode == 0 and not os.path.exists(target):
                    return True
            except (OSError, subprocess.SubprocessError):
                pass
        if _freedesktop_trash(target):
            return True
    try:
        import send2trash  # type: ignore
        send2trash.send2trash(target)
        return not os.path.exists(target)
    except Exception:  # noqa: BLE001
        return False


def _freedesktop_trash(target: str) -> bool:
    """按 freedesktop.org Trash 规范移动文件（gio 不可用或文件系统不支持时的兜底）。"""
    import datetime
    import urllib.parse

    base = os.environ.get('XDG_DATA_HOME') or ''
    if not base or not os.path.isabs(base):
        base = os.path.join(os.path.expanduser('~'), '.local', 'share')
    files_dir = os.path.join(base, 'Trash', 'files')
    info_dir = os.path.join(base, 'Trash', 'info')
    try:
        os.makedirs(files_dir, exist_ok=True)
        os.makedirs(info_dir, exist_ok=True)
        name = os.path.basename(target.rstrip(os.sep)) or 'trash'
        stem, ext = os.path.splitext(name)
        dest_name = name
        n = 2
        while os.path.exists(os.path.join(files_dir, dest_name)) or os.path.exists(os.path.join(info_dir, dest_name + '.trashinfo')):
            dest_name = f'{stem} ({n}){ext}'
            n += 1
        dest = os.path.join(files_dir, dest_name)
        info = os.path.join(info_dir, dest_name + '.trashinfo')
        encoded = urllib.parse.quote(os.path.abspath(target), safe='/')
        now = datetime.datetime.now().strftime('%Y-%m-%dT%H:%M:%S')
        with open(info, 'w', encoding='utf-8') as f:
            f.write(f'[Trash Info]\nPath={encoded}\nDeletionDate={now}\n')
        try:
            shutil.move(target, dest)
        except Exception:
            try:
                os.remove(info)
            except OSError:
                pass
            return False
        return not os.path.exists(target)
    except Exception:  # noqa: BLE001
        return False
