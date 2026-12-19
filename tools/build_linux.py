"""构建一个 Linux x86_64 桌面版目标：PyInstaller onedir + tar.gz。

用法（项目根目录）：
    .venv/bin/python tools/build_linux.py

环境要求：Linux x86_64、已安装 requirements.txt 中的依赖、Go、系统 ffmpeg/ffprobe。
会先编译 pan-engine（Linux 原生），再用 build_linux.spec 打包，做无界面自检，
最后生成 dist/linux/LinkDownloader-<version>-linux-x86_64.tar.gz 与 .sha256。
"""
from __future__ import annotations

import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from make_portable_zip import find_personal, version  # noqa: E402

TARGET = 'linux-x86_64'
APP_DIR = 'LinkDownloader'
DEFAULT_UPDATE_REPO = 'MoyerZhang-Claude/link-downloader'
_REPO_RE = re.compile(r'^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$')


def update_repo():
    """更新检查写入包内的 GitHub 仓库：CI 用 GITHUB_REPOSITORY，本地用 origin。"""
    for name in ('GITHUB_REPOSITORY', 'LD_UPDATE_REPO'):
        value = (os.environ.get(name) or '').strip()
        if _REPO_RE.fullmatch(value):
            return value
    try:
        remote = subprocess.check_output(['git', 'remote', 'get-url', 'origin'], cwd=ROOT, text=True).strip()
        m = re.search(r'github\.com[:/]([^/]+/[^/]+?)(?:\.git)?/?$', remote)
        if m and _REPO_RE.fullmatch(m.group(1)):
            return m.group(1)
    except (OSError, subprocess.CalledProcessError):
        pass
    return DEFAULT_UPDATE_REPO


def require_tool(name):
    path = shutil.which(name)
    if not path:
        raise ValueError(f'缺少构建/运行所需程序：{name}')
    return path


def check_env():
    if sys.platform != 'linux' or platform.machine() not in ('x86_64', 'AMD64'):
        raise ValueError('此脚本只构建 Linux x86_64 目标')
    require_tool('go')
    require_tool('ffmpeg')
    require_tool('ffprobe')
    # 打包依赖检查（只检查直接依赖，不新增约束文件）
    for name in ('PySide6-Essentials', 'pyinstaller', 'yt-dlp', 'yt-dlp-ejs', 'curl_cffi', 'requests', 'segno', 'zxing-cpp'):
        try:
            importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError as exc:
            raise ValueError(f'当前 Python 环境缺少依赖：{name}（请用项目 .venv 安装 requirements.txt）') from exc
    if not (ROOT / 'notices' / 'linux.txt').is_file():
        raise ValueError('缺少 notices/linux.txt')


def git_head():
    try:
        commit = subprocess.check_output(['git', 'rev-parse', '--short=12', 'HEAD'], cwd=ROOT, text=True).strip()
        dirty = bool(subprocess.check_output(['git', 'status', '--porcelain'], cwd=ROOT, text=True).strip())
    except (OSError, subprocess.CalledProcessError):
        commit, dirty = 'unknown', False
    return commit + ('-dirty' if dirty else '')


def write_manifest(work):
    assets = work / 'assets'
    assets.mkdir(parents=True, exist_ok=True)
    ver = version()
    stamp = f'{git_head()} {datetime.now(timezone.utc):%Y-%m-%dT%H:%M:%SZ} {TARGET} {ver}'
    (assets / 'build-info.txt').write_text(stamp, encoding='ascii')
    deps = {}
    for name in ('curl-cffi', 'websockets', 'requests', 'urllib3', 'certifi', 'brotli', 'mutagen', 'pycryptodomex'):
        try:
            deps[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            pass
    (work / 'bundled_deps.json').write_text(json.dumps(deps, ensure_ascii=False, indent=2), encoding='utf-8')
    (work / 'update_repo.txt').write_text(update_repo() + '\n', encoding='utf-8')
    return stamp


def build_engine(work):
    env = dict(os.environ)
    target = work / 'pan-engine'
    subprocess.run(['go', 'build', '-buildvcs=true', '-tags', 'nowebtorrent,purego_utp,nosqlite',
                    '-trimpath', '-ldflags', '-s -w', '-o', str(target), './cmd/pan-engine'],
                   cwd=ROOT / 'pan', env=env, check=True)
    if not target.is_file() or target.stat().st_size < 1_000_000:
        raise ValueError('网盘引擎构建失败')
    return target


def pyinstaller(work, distpath):
    env = dict(os.environ, LD_BUILD=str(work), PYTHONUTF8='1')
    subprocess.run([sys.executable, '-m', 'PyInstaller', 'build_linux.spec', '--distpath', str(distpath),
                    '--workpath', str(work / 'pyi'), '--noconfirm'], cwd=ROOT, env=env, check=True)
    folder = distpath / APP_DIR
    if not (folder / APP_DIR).is_file() or not (folder / '_internal' / 'pan-engine').is_file():
        raise ValueError('PyInstaller 未生成预期的 Linux 程序目录')
    return folder


def add_package_files(folder):
    for src, name in (
        (ROOT / 'LICENSE', 'LICENSE'),
        (ROOT / 'packaging/linux/LinkDownloader.desktop', 'LinkDownloader.desktop'),
        (ROOT / 'packaging/linux/LinkDownloader.sh', 'LinkDownloader.sh'),
        (ROOT / 'packaging/linux/install.sh', 'install.sh'),
        (ROOT / 'packaging/linux/README-Linux.txt', 'README-Linux.txt'),
    ):
        dst = folder / name
        shutil.copy2(src, dst)
    for name in ('LinkDownloader', 'LinkDownloader.sh', 'install.sh'):
        (folder / name).chmod(0o755)
    # 确保图标和许可文本确实在包内
    required = [
        folder / APP_DIR, folder / '_internal' / 'pan-engine',
        folder / '_internal' / 'notices' / 'common.txt', folder / '_internal' / 'notices' / 'linux.txt',
        folder / '_internal' / 'app' / 'icon.png', folder / '_internal' / 'yt_dlp_ejs',
        folder / '_internal' / 'update_repo.txt',
    ]
    missing = [str(p.relative_to(folder)) for p in required if not p.exists()]
    if missing:
        raise ValueError('打包缺少文件：' + '、'.join(missing))
    if not (folder / '_internal' / 'app' / 'fonts').is_dir():
        raise ValueError('打包缺少界面字体 app/fonts')


def selftest(folder, timeout=180):
    """在隔离的数据目录里运行打包产物的 --selftest，校验运行库、加密、浏览器和 ffmpeg 查找。"""
    with tempfile.TemporaryDirectory(prefix='ld-linux-selftest-') as temp:
        temp = Path(temp)
        env = dict(os.environ)
        env.update({
            'APPDATA': str(temp),
            'XDG_DATA_HOME': str(temp / 'xdg-data'),
            'XDG_CACHE_HOME': str(temp / 'xdg-cache'),
            'HOME': str(temp),
            'QT_QPA_PLATFORM': 'offscreen',
            'PYTHONUTF8': '1',
        })
        out = temp / 'selftest.txt'
        r = subprocess.run([str(folder / APP_DIR), '--selftest', str(out)], cwd=folder, env=env,
                           capture_output=True, text=True, timeout=timeout)
        text = out.read_text(encoding='utf-8') if out.is_file() else ''
        if r.returncode != 0 or not text:
            raise ValueError(f'打包产物自检失败（退出码 {r.returncode}）：{r.stderr[-1000:]}')
        if 'FAIL' in text:
            raise ValueError('打包产物自检有失败项：\n' + text)
        lines = {line.split(':', 1)[0]: line.split(':', 1)[1].strip() for line in text.splitlines() if ':' in line}
        if not lines.get('ffmpeg') or not lines.get('yt-dlp'):
            raise ValueError('打包产物自检缺少 ffmpeg 或 yt-dlp 信息：\n' + text)
        if lines.get('secure store') != 'ok':
            raise ValueError('打包产物自检未通过登录信息加密检查：\n' + text)
        print('打包产物自检通过：\n' + text.strip(), flush=True)
        return text


def validate(folder):
    if find_personal(folder):
        raise ValueError('发现个人数据，停止打包：' + '、'.join(find_personal(folder)))
    # 确保没有 Windows 专用产物混入
    for path in folder.rglob('*'):
        if path.is_file() and path.suffix.lower() in ('.exe', '.dll', '.pyd'):
            raise ValueError(f'Linux 包混入了 Windows 文件：{path.relative_to(folder)}')
    # 关键原生可执行文件必须是 x86_64 ELF
    for rel in (APP_DIR, '_internal/pan-engine'):
        head = (folder / rel).read_bytes()[:20]
        if head[:4] != b'\x7fELF' or head[4] != 2 or head[18:20] != b'\x3e\x00':
            raise ValueError(f'{rel} 不是 x86_64 ELF')
    # 所有随包许可文本可读且包含 GPL 文本（common）和 Linux 说明
    common = (folder / '_internal' / 'notices' / 'common.txt').read_text(encoding='utf-8')
    linux = (folder / '_internal' / 'notices' / 'linux.txt').read_text(encoding='utf-8')
    if 'GNU GENERAL PUBLIC LICENSE' not in common or 'Linux 随包组件' not in linux:
        raise ValueError('随包许可文本不完整')
    if 'PySide6' not in linux or 'LGPL' not in linux:
        raise ValueError('Linux 许可文本缺少 Qt/PySide6 声明')
    repo = (folder / '_internal' / 'update_repo.txt').read_text(encoding='utf-8').strip()
    if not _REPO_RE.fullmatch(repo):
        raise ValueError('包内的更新检查仓库地址不合法：' + repo)
    if shutil.which('desktop-file-validate'):
        r = subprocess.run(['desktop-file-validate', str(folder / 'LinkDownloader.desktop')],
                           capture_output=True, text=True)
        if r.returncode != 0:
            raise ValueError('桌面启动器格式不合法：' + r.stderr.strip())


def make_tar(folder, tar_path):
    tmp = tar_path.with_suffix(tar_path.suffix + '.tmp')
    if tmp.exists():
        tmp.unlink()
    # 固定顶层目录名 LinkDownloader；保留可执行权限
    with tarfile.open(tmp, 'w:gz', compresslevel=6) as tar:
        tar.add(folder, arcname=APP_DIR)
    os.replace(tmp, tar_path)
    digest = hashlib.sha256()
    with tar_path.open('rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            digest.update(chunk)
    sha = digest.hexdigest()
    sha_path = tar_path.with_name(tar_path.name + '.sha256')
    sha_path.write_text(f'{sha}  {tar_path.name}\n', encoding='ascii')
    return sha


def main():
    started = time.time()
    try:
        check_env()
        ver = version()
        stamp = None
        out_root = ROOT / 'dist' / 'linux'
        out_root.mkdir(parents=True, exist_ok=True)
        tar_path = out_root / f'LinkDownloader-{ver}-{TARGET}.tar.gz'
        build_root = ROOT / 'build'
        build_root.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='linux-build-', dir=build_root) as temp:
            work = Path(temp)
            stamp = write_manifest(work)
            print(f'开始构建 Linux 目标：{stamp}', flush=True)
            build_engine(work)
            staging = work / 'dist'
            staging.mkdir()
            folder = pyinstaller(work, staging)
            add_package_files(folder)
            validate(folder)
            selftest(folder)
            # 发布前再检查一次，随后移动到 dist/linux
            final_dir = out_root / APP_DIR
            if final_dir.exists():
                shutil.rmtree(final_dir)
            shutil.move(str(folder), str(final_dir))
        sha = make_tar(final_dir, tar_path)
        size_mb = tar_path.stat().st_size / 1048576
        print(f'Linux 目标已生成：{tar_path.relative_to(ROOT)}（{size_mb:.1f} MB）', flush=True)
        print(f'SHA-256：{sha}', flush=True)
        print(f'解压目录：{final_dir.relative_to(ROOT)}', flush=True)
        print(f'用时 {time.time() - started:.1f} 秒', flush=True)
        return 0
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as e:
        print(f'打包失败：{e}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
