# PyInstaller Linux 打包配置，由 tools/build_linux.py 传入本次临时目录。
# 与 Windows 的 build.spec 分开，避免影响 Windows 发布检查；两端共用同一份 app/、notices/ 和 Go 引擎源码。
from PyInstaller.utils.hooks import collect_data_files, collect_submodules  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import sys  # noqa: E402

hiddenimports = collect_submodules('yt_dlp_ejs') + ['curl_cffi', 'zxingcpp']
datas = [('app/icon.png', 'app'), ('app/fonts', 'app/fonts')] + collect_data_files('yt_dlp_ejs')

import yt_dlp.version as _ytv  # noqa: E402
work = os.environ['LD_BUILD']
datas.append((os.path.join(work, 'assets', 'build-info.txt'), '.'))
datas += [(os.path.join('notices', name + '.txt'), 'notices') for name in ('common', 'linux')]
with open(os.path.join(work, 'ytdlp_version.txt'), 'w', encoding='utf-8') as _f:
    _f.write(_ytv.__version__)
datas.append((os.path.join(work, 'ytdlp_version.txt'), '.'))
datas.append((os.path.join(work, 'bundled_deps.json'), '.'))
# 更新检查使用的 GitHub 仓库（当前仓库/上游）：Linux 自动发布到自己的仓库时不能查错地方
datas.append((os.path.join(work, 'update_repo.txt'), '.'))

excludes = ['tkinter', 'unittest', 'pydoc', 'PySide6.QtQml', 'PySide6.QtQuick',
            'PySide6.QtSql', 'PySide6.QtTest', 'PySide6.QtPdf', 'PySide6.QtPrintSupport',
            'PySide6.QtConcurrent']

# 网盘解析下载引擎（Go 编写，源码在 pan/；build_linux.py 先编译）放进 _internal，由 app/pan.py 启动
binaries = [(os.path.join(work, 'pan-engine'), '.')]

a = Analysis(['main.py'], pathex=['.'], hiddenimports=hiddenimports, datas=datas, binaries=binaries,
             excludes=excludes)
# Linux 包不使用 UPX：部分发行版没有 upx，且避免 UPX 与系统安全策略冲突
sys.path.insert(0, os.path.join(SPECPATH, 'tools'))
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='LinkDownloader',
          console=False, upx=False)
coll = COLLECT(exe, a.binaries, a.datas, name='LinkDownloader', upx=False)
