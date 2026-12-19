"""Linux 桌面登录信息加密后端。

随机主密钥保存在数据目录下的 .secret.key（权限 0600），也可以用环境变量
VD_SECRET_KEY 显式指定；实际加密交给系统的 openssl 命令（AES-256-CBC + PBKDF2，
再附加 HMAC-SHA256 校验）。这样不新增 Python 依赖，也不改变现有 requirements/许可清单。
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
import shutil
import subprocess
import tempfile

from .paths import data_root
from . import process

_KEY_NAME = '.secret.key'


def pan_engine_key() -> str:
    """给 Go 网盘引擎的 32 字节加密密钥（64 位十六进制），与本地登录加密共用密钥材料。"""
    return _key_bytes().hex()


def _openssl() -> str:
    return shutil.which('openssl') or ''


def available() -> bool:
    return bool(_openssl())


def _key_file() -> str:
    return os.path.join(data_root(), _KEY_NAME)


def _read_key_file() -> str:
    path = _key_file()
    try:
        with open(path, encoding='ascii') as f:
            key = f.read().strip()
        if len(key) >= 32:
            return key
    except OSError:
        pass
    key = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode('ascii')
    os.makedirs(os.path.dirname(path), exist_ok=True)
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
    fd = os.open(path, flags, 0o600)
    with os.fdopen(fd, 'w', encoding='ascii') as f:
        f.write(key)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return key


def _key_bytes() -> bytes:
    env = (os.environ.get('VD_SECRET_KEY') or '').strip()
    raw = env or _read_key_file()
    return hashlib.sha256(raw.encode('utf-8')).digest()


def _openssl_run(args: list[str], data: bytes) -> bytes:
    exe = _openssl()
    if not exe:
        raise OSError('系统没有 openssl，无法加密登录信息')
    r = subprocess.run([exe, *args], input=data, capture_output=True,
                       timeout=30, **process.no_window_kwargs())
    if r.returncode != 0:
        raise OSError('登录信息加密 / 解密失败')
    return r.stdout


def protect(data: bytes) -> bytes:
    """用 AES-256-CBC（PBKDF2）加密，并附上 HMAC-SHA256 校验。"""
    key = _key_bytes()
    passfile = None
    try:
        # openssl 的 -pass file: 读密钥；把派生密钥临时放在 0600 文件里，避免出现在命令行。
        fd, passfile = tempfile.mkstemp(prefix='vd-key-')
        with os.fdopen(fd, 'wb') as f:
            f.write(key.hex().encode('ascii'))
        cipher = _openssl_run(['enc', '-aes-256-cbc', '-pbkdf2', '-salt', '-md', 'sha256',
                               '-pass', f'file:{passfile}'], data)
    finally:
        if passfile:
            try:
                os.remove(passfile)
            except OSError:
                pass
    tag = hmac.new(key, cipher, hashlib.sha256).digest()
    return tag + cipher


def unprotect(blob: bytes) -> bytes:
    if len(blob) < 33:
        raise OSError('加密数据损坏')
    tag, cipher = blob[:32], blob[32:]
    key = _key_bytes()
    if not hmac.compare_digest(tag, hmac.new(key, cipher, hashlib.sha256).digest()):
        raise OSError('登录信息校验失败')
    passfile = None
    try:
        fd, passfile = tempfile.mkstemp(prefix='vd-key-')
        with os.fdopen(fd, 'wb') as f:
            f.write(key.hex().encode('ascii'))
        return _openssl_run(['enc', '-d', '-aes-256-cbc', '-pbkdf2', '-md', 'sha256',
                             '-pass', f'file:{passfile}'], cipher)
    finally:
        if passfile:
            try:
                os.remove(passfile)
            except OSError:
                pass
