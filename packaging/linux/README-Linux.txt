链接解析下载器 · Linux x64 桌面版
================================

这是基于官方 Python / PySide6 桌面端源码移植的 Linux 原生桌面版（x86_64），
不是 Windows 安装包，也不是安卓模拟器。界面、下载队列、B站/YouTube 解析、
网盘引擎、历史记录和设置与电脑版共用同一套代码，平台相关的路径、外部程序、
子进程、浏览器发现、单实例、加密存储和更新检查通过 app/platform/ 适配。

运行环境
--------
- Linux x86_64（glibc 桌面发行版，X11 或 Wayland；建议 KDE / GNOME 等完整桌面环境）。
- 系统需要安装 FFmpeg 与 ffprobe（例如 Debian/Ubuntu：sudo apt install ffmpeg；
  Arch：sudo pacman -S ffmpeg；Fedora：sudo dnf install ffmpeg）。
  也可以在程序目录创建 ffmpeg/ 文件夹，把 Linux 版 ffmpeg 和 ffprobe 放进去。
- 内置浏览器登录 / Cookie 刷新 / 网页嗅探需要系统安装 Chrome、Chromium、Brave
  或 Edge（Chromium 内核）；没有安装时其它下载功能仍可使用。
- 全局快捷键当前仅 Windows 支持，Linux 下设置项会自动禁用，不影响托盘菜单。

直接运行 / 安装
---------------
解压后进入目录：
  ./LinkDownloader                 直接启动
  ./LinkDownloader.sh              启动脚本（相同）
  ./install.sh                     可选：安装到 ~/.local/share/LinkDownloader，
                                   并创建 ~/.local/bin/link-downloader 和桌面菜单项

也可以把 LinkDownloader.desktop 复制到桌面或 ~/.local/share/applications/ 使用，
若移动了文件夹，请运行 install.sh 重新生成带绝对路径的菜单项。

数据目录
--------
遵循 XDG 规范：
  数据：$XDG_DATA_HOME/VideoDownloader（默认 ~/.local/share/VideoDownloader）
  缓存：$XDG_CACHE_HOME/VideoDownloader（默认 ~/.cache/VideoDownloader）
  下载：读取 XDG 下载目录，默认 ~/下载 或 ~/Downloads 下的「链接解析下载器」
可以用环境变量 VD_DATA_DIR 指定整个用户数据目录（便携或测试用途）。
设置、历史、登录信息、网盘任务、日志、在线更新的内核都保存在数据目录，
不会写进程序文件夹。

登录信息加密
------------
Linux 没有 Windows DPAPI。程序使用系统 openssl 做 AES-256-CBC + HMAC-SHA256，
密钥保存在数据目录的 .secret.key（权限 0600）；也可通过环境变量 VD_SECRET_KEY
显式指定口令。该方案用于避免登录 Cookie / 网盘令牌明文落盘；如果系统没有
openssl，程序会安全失败而不会写明文（仅开发环境降级，界面会提示无法加密）。
复制数据目录到另一台电脑或另一个用户时，需要同时保留密钥文件才能解密旧登录信息。

更新
----
软件会检查 GitHub Release 上是否有 LinkDownloader-*-linux-x86_64.tar.gz 新版本，
并在更新窗口中打开下载页/镜像地址；Linux 版不运行 Windows 安装器，下载新包后
解压覆盖即可（用户数据在 XDG 数据目录，不受影响）。

开发与打包
----------
源码运行（建议在项目根目录使用虚拟环境）：
  python3.12 -m venv .venv
  .venv/bin/pip install -r requirements.txt -c constraints.txt
  mkdir -p pan/bin
  (cd pan && go build -buildvcs=true -tags nowebtorrent,purego_utp,nosqlite \
      -trimpath -ldflags '-s -w' -o bin/pan-engine ./cmd/pan-engine)
  .venv/bin/python main.py

生成单文件目标 Linux x86_64 压缩包：
  .venv/bin/python tools/build_linux.py
输出：
  dist/linux/LinkDownloader-<版本>-linux-x86_64.tar.gz
  dist/linux/LinkDownloader-<版本>-linux-x86_64.tar.gz.sha256
  dist/linux/LinkDownloader/（已解压，可直接验证运行）

随包许可文本在 _internal/notices/common.txt 与 linux.txt 中；项目整体采用
GNU GPL-3.0，第三方组件许可见上述文本和 LICENSE。
