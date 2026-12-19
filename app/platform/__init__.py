"""跨平台适配层：业务代码只从这里获取平台相关能力。"""
from .paths import (
    IS_ANDROID, IS_LINUX, IS_MACOS, IS_POSIX, IS_WINDOWS,
    app_root, binary_name, bundle_root, cache_root, data_root, default_download_dir,
    ffmpeg_dir, ffmpeg_path, ffprobe_path, is_frozen, legacy_pandl_dir,
    pan_engine_path, runtime_binary, tool_path,
)
from .shell import open_path, reveal_path, trash_path
from .process import (
    low_priority_flag, no_window_kwargs, process_commands, set_background_priority,
    terminate_pid, kill_process_tree, window_kwargs,
)
from . import secrets as linux_secrets
from .secrets import pan_engine_key


def update_platform() -> str:
    if IS_WINDOWS:
        return 'windows'
    if IS_LINUX:
        return 'linux'
    if IS_MACOS:
        return 'macos'
    if IS_ANDROID:
        return 'android'
    return 'linux'

__all__ = [
    'IS_ANDROID', 'IS_LINUX', 'IS_MACOS', 'IS_POSIX', 'IS_WINDOWS',
    'app_root', 'binary_name', 'bundle_root', 'cache_root', 'data_root', 'default_download_dir',
    'ffmpeg_dir', 'ffmpeg_path', 'ffprobe_path', 'is_frozen', 'legacy_pandl_dir',
    'pan_engine_path', 'runtime_binary', 'tool_path',
    'open_path', 'reveal_path', 'trash_path',
    'low_priority_flag', 'no_window_kwargs', 'process_commands', 'set_background_priority',
    'terminate_pid', 'kill_process_tree', 'window_kwargs', 'linux_secrets', 'pan_engine_key', 'update_platform',
]
