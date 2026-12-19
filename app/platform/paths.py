"""跨平台路径和可执行文件查找。

业务代码只调用这里，不直接拼接 APPDATA、.exe 或 ProgramFiles。
"""
from __future__ import annotations

import os
import re
import shutil
import sys
from pathlib import Path

IS_WINDOWS = os.name == 'nt'
# 安卓上的 Python（Chaquopy）sys.platform 也是 linux，必须靠 Android 环境标记区分。
IS_ANDROID = (not IS_WINDOWS and sys.platform.startswith('linux')
              and (hasattr(sys, 'getandroidapilevel') or bool(os.environ.get('ANDROID_ROOT'))
                   or bool(os.environ.get('ANDROID_DATA'))))
IS_LINUX = sys.platform.startswith('linux') and not IS_ANDROID
IS_MACOS = sys.platform == 'darwin'
IS_POSIX = not IS_WINDOWS

APP_DIR_NAME = 'VideoDownloader'
BUNDLED_FFMPEG_DIR = 'ffmpeg'


def is_frozen() -> bool:
    return bool(getattr(sys, 'frozen', False))


def app_root() -> str:
    """程序所在目录：源码运行时是项目根目录，打包后是可执行文件所在目录。"""
    if is_frozen():
        return os.path.dirname(os.path.abspath(sys.executable))
    return str(Path(__file__).resolve().parents[2])


def bundle_root() -> str:
    """PyInstaller 解包目录（_internal）；源码运行时就是程序根目录。"""
    return getattr(sys, '_MEIPASS', app_root())


# 内部旧名字保留，避免已有调用变动
_bundle_root = bundle_root


def _xdg_dir(env_name: str, fallback: str) -> str:
    value = (os.environ.get(env_name) or '').strip()
    if value and os.path.isabs(value):
        return value
    return os.path.expanduser(fallback)


def data_root() -> str:
    """用户数据目录。Linux 跟随 XDG，Windows 沿用 %APPDATA%\\VideoDownloader。

    VD_DATA_DIR：任何平台都可以显式指定数据目录（便携版、测试）。
    APPDATA：保留给 Windows 和现有测试；Linux 正常使用时不设置。
    """
    override = (os.environ.get('VD_DATA_DIR') or '').strip()
    if override:
        return os.path.abspath(os.path.expanduser(override))
    if (os.environ.get('APPDATA') or '').strip():
        return os.path.join(os.path.expanduser(os.environ['APPDATA']), APP_DIR_NAME)
    if IS_WINDOWS:
        return os.path.join(os.path.expanduser('~'), APP_DIR_NAME)
    if IS_MACOS:
        return os.path.join(os.path.expanduser('~'), 'Library', 'Application Support', APP_DIR_NAME)
    return os.path.join(_xdg_dir('XDG_DATA_HOME', '~/.local/share'), APP_DIR_NAME)


def cache_root() -> str:
    override = (os.environ.get('VD_CACHE_DIR') or '').strip()
    if override:
        return os.path.abspath(os.path.expanduser(override))
    if IS_WINDOWS:
        return os.path.join(data_root(), 'cache')
    if IS_MACOS:
        return os.path.join(os.path.expanduser('~'), 'Library', 'Caches', APP_DIR_NAME)
    return os.path.join(_xdg_dir('XDG_CACHE_HOME', '~/.cache'), APP_DIR_NAME)


def _xdg_download_dir() -> str:
    """读取 XDG user-dirs.dirs 里的 XDG_DOWNLOAD_DIR（中文系统可能是 ~/下载）。"""
    if not IS_LINUX:
        return os.path.join(os.path.expanduser('~'), 'Downloads')
    config = os.path.join(_xdg_dir('XDG_CONFIG_HOME', '~/.config'), 'user-dirs.dirs')
    try:
        with open(config, encoding='utf-8') as f:
            for line in f:
                m = re.match(r'\s*XDG_DOWNLOAD_DIR\s*=\s*"(.*)"\s*$', line)
                if m:
                    value = m.group(1).replace('$HOME', os.path.expanduser('~'))
                    if os.path.isabs(value):
                        return value
    except OSError:
        pass
    fallback = os.path.join(os.path.expanduser('~'), 'Downloads')
    if os.path.isdir(fallback):
        return fallback
    for name in ('下载', 'Downloads'):
        p = os.path.join(os.path.expanduser('~'), name)
        if os.path.isdir(p):
            return p
    return fallback


def default_download_dir() -> str:
    if IS_ANDROID:
        return os.path.join(os.path.expanduser('~'), 'Downloads', '链接解析下载器')
    return os.path.join(_xdg_download_dir(), '链接解析下载器')


def legacy_pandl_dir() -> str:
    """旧 PanDL 的账号目录（只在有旧数据时用于迁移）。"""
    if (os.environ.get('APPDATA') or '').strip():
        base = os.environ['APPDATA']
    elif IS_WINDOWS:
        base = os.path.expanduser('~')
    elif IS_MACOS:
        base = os.path.join(os.path.expanduser('~'), 'Library', 'Application Support')
    else:
        base = _xdg_dir('XDG_DATA_HOME', '~/.local/share')
    return os.path.join(base, 'PanDL')


def binary_name(name: str) -> str:
    return f'{name}.exe' if IS_WINDOWS else name


def _tool_candidates(name: str) -> list[str]:
    exe = binary_name(name)
    raw = [name, exe] if IS_POSIX else [exe, name]
    roots = [app_root(), _bundle_root()]
    out: list[str] = []
    for root in roots:
        for folder in (BUNDLED_FFMPEG_DIR, 'runtime', ''):
            for filename in raw:
                p = os.path.join(root, folder, filename) if folder else os.path.join(root, filename)
                if p not in out:
                    out.append(p)
    return out


def tool_path(name: str) -> str:
    """查找可执行工具：先找程序自带目录，再找系统 PATH。找不到返回空字符串。"""
    for path in _tool_candidates(name):
        if (os.path.isfile(path) and os.access(path, os.X_OK)) if IS_POSIX else os.path.isfile(path):
            return path
    found = shutil.which(name)
    if found:
        return found
    if not IS_WINDOWS:
        found = shutil.which(binary_name(name))
        if found:
            return found
    return ''


def ffmpeg_path() -> str:
    return tool_path('ffmpeg')


def ffprobe_path() -> str:
    ff = ffmpeg_path()
    if ff:
        same_dir = os.path.join(os.path.dirname(ff), binary_name('ffprobe'))
        if os.path.isfile(same_dir):
            return same_dir
    return tool_path('ffprobe')


def ffmpeg_dir() -> str:
    ff = ffmpeg_path()
    return os.path.dirname(ff) if ff else ''


def pan_engine_path() -> str:
    """Go 网盘引擎：打包后在 _MEIPASS/可执行文件目录；源码运行时在 pan/bin。"""
    name = binary_name('pan-engine')
    candidates: list[str] = []
    if is_frozen():
        bundle = _bundle_root()
        root = app_root()
        for base in (bundle, root, os.path.join(root, '_internal')):
            candidates.append(os.path.join(base, name))
    else:
        candidates.append(os.path.join(app_root(), 'pan', 'bin', name))
    candidates.append(os.path.join(app_root(), 'pan', 'bin', name))
    for path in candidates:
        if os.path.isfile(path):
            return path
    found = shutil.which('pan-engine')
    return found or ''

def runtime_binary(name: str) -> str:
    return binary_name(name)
