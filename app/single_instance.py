"""单实例锁及唤醒通知；进程退出后由系统自动释放。

Windows 用命名 Mutex + Event；Linux/macOS 用数据目录里的 flock 文件 + 唤醒标记文件。
锁跟着数据目录走：同一份数据只能开一个软件，不同数据目录可以同时运行。
"""
import hashlib
import os

from .platform import IS_WINDOWS, data_root


def default_name():
    """锁的名字跟着数据目录走：同一份数据只能开一个软件。
    数据目录是系统默认目录时用固定的名字（和旧版本互相认得出）；
    用环境变量指到别处（便携使用、测试）时是另一份数据，可以和正常那份同时开。"""
    base = 'VideoDownloader.App'
    if not IS_WINDOWS:
        return base + '.' + hashlib.sha1(os.path.abspath(data_root()).encode('utf-8')).hexdigest()[:12]
    import ctypes
    from ctypes import wintypes

    try:
        buf = ctypes.create_unicode_buffer(wintypes.MAX_PATH)
        ctypes.windll.shell32.SHGetFolderPathW(None, 0x001a, None, 0, buf)       # CSIDL_APPDATA
        standard = os.path.join(buf.value, 'VideoDownloader')
    except Exception:  # noqa: BLE001
        return base
    if not buf.value or os.path.normcase(os.path.abspath(data_root())) == os.path.normcase(os.path.abspath(standard)):
        return base
    return base + '.' + hashlib.sha1(os.path.normcase(os.path.abspath(data_root())).encode('utf-8')).hexdigest()[:12]


class SingleInstance:
    def __init__(self, name=None):
        self._name = name or default_name()
        self._mutex = self._event = None
        self._file = None
        self._path = ''
        self._signal = ''
        self.primary = True
        if IS_WINDOWS:
            self._init_windows()
        else:
            self._init_posix()

    # ---------------------------------------------------------------- Windows
    def _init_windows(self):
        import ctypes
        from ctypes import wintypes

        name = self._name
        self._kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        for name_, args, result in (
            ('CreateMutexW', [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR], wintypes.HANDLE),
            ('CreateEventW', [wintypes.LPVOID, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR], wintypes.HANDLE),
            ('WaitForSingleObject', [wintypes.HANDLE, wintypes.DWORD], wintypes.DWORD),
            ('SetEvent', [wintypes.HANDLE], wintypes.BOOL),
            ('ReleaseMutex', [wintypes.HANDLE], wintypes.BOOL),
            ('CloseHandle', [wintypes.HANDLE], wintypes.BOOL),
        ):
            fn = getattr(self._kernel, name_)
            fn.argtypes, fn.restype = args, result
        try:
            # 先创建通知事件，保证主进程尚在初始化时也不会丢失唤醒请求。
            self._event = self._kernel.CreateEventW(None, False, False, 'Local\\' + name + '.Activate')
            if not self._event:
                raise ctypes.WinError(ctypes.get_last_error())
            self._mutex = self._kernel.CreateMutexW(None, False, 'Local\\' + name + '.Mutex')
            if not self._mutex:
                raise ctypes.WinError(ctypes.get_last_error())
            result = self._kernel.WaitForSingleObject(self._mutex, 0)
            if result == 0xFFFFFFFF:
                raise ctypes.WinError(ctypes.get_last_error())
            self.primary = result in (0, 0x80)  # 获得锁，或上一个进程异常退出
            if not self.primary:
                ctypes.windll.user32.AllowSetForegroundWindow(0xFFFFFFFF)
                if not self._kernel.SetEvent(self._event):
                    raise ctypes.WinError(ctypes.get_last_error())
        except Exception:
            self.close()
            raise

    # ---------------------------------------------------------------- Linux / macOS
    def _init_posix(self):
        import fcntl

        folder = data_root()
        os.makedirs(folder, exist_ok=True)
        self._path = os.path.join(folder, '.single-instance.lock')
        self._signal = os.path.join(folder, '.single-instance.activate')
        try:
            fd = os.open(self._path, os.O_RDWR | os.O_CREAT, 0o600)
        except OSError:
            self.primary = True
            return
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self._file = fd
            self.primary = True
            try:
                os.ftruncate(fd, 0)
                os.write(fd, str(os.getpid()).encode('ascii'))
            except OSError:
                pass
        except BlockingIOError:
            os.close(fd)
            self.primary = False
            try:
                with open(self._signal, 'w', encoding='utf-8') as f:
                    f.write(str(os.getpid()))
            except OSError:
                pass
        except OSError:
            os.close(fd)
            self.primary = True

    def activation_requested(self):
        if IS_WINDOWS:
            return bool(self._event and self._kernel.WaitForSingleObject(self._event, 0) == 0)
        if not self._signal:
            return False
        if os.path.exists(self._signal):
            try:
                os.remove(self._signal)
            except OSError:
                pass
            return True
        return False

    def close(self):
        if self._mutex:
            if self.primary:
                self._kernel.ReleaseMutex(self._mutex)
            self._kernel.CloseHandle(self._mutex)
            self._mutex = None
        if self._event:
            self._kernel.CloseHandle(self._event)
            self._event = None
        if self._file is not None:
            try:
                import fcntl
                fcntl.flock(self._file, fcntl.LOCK_UN)
            except OSError:
                pass
            try:
                os.close(self._file)
            except OSError:
                pass
            self._file = None
