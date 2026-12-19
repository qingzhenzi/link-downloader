# Linux 桌面版

这是基于官方 Python / PySide6 桌面端源码移植的 Linux x86_64 桌面版。界面、解析核心、下载队列、B 站 / YouTube 登录、网盘引擎、历史记录和设置与 Windows 电脑版共用同一套代码；平台差异集中在 `app/platform/`，业务代码只调用跨平台接口。

## 目标平台

- Linux x86_64 桌面（glibc 发行版，X11 或 Wayland，KDE / GNOME 等完整桌面环境）。
- 系统已安装 FFmpeg 与 ffprobe（例如 Arch：`sudo pacman -S ffmpeg`；Debian/Ubuntu：`sudo apt install ffmpeg`）。也可以把 Linux 版两个程序放到程序目录的 `ffmpeg/` 文件夹。
- 内置浏览器登录、Cookie 刷新、网页嗅探需要系统安装 Chrome、Chromium、Brave 或 Edge 之一（Chromium 内核）；找不到浏览器时其它功能仍可使用。
- 全局快捷键目前仅 Windows 支持；Linux 设置页会禁用该输入框，托盘菜单与剪贴板解析仍然可用。

## 运行与安装

发布目标是一个 Linux x86_64 压缩包：`LinkDownloader-<版本>-linux-x86_64.tar.gz`（位于 `dist/linux/`，同时提供 `.sha256`）。解压后得到 `LinkDownloader/` 目录：

```sh
tar -xzf LinkDownloader-2.9.2-linux-x86_64.tar.gz
cd LinkDownloader
./LinkDownloader          # 直接启动
./install.sh              # 可选：安装到 ~/.local/share/LinkDownloader 并创建桌面菜单项和 link-downloader 命令
```

直接运行时不需要安装，也不写程序文件夹；数据、缓存、下载位置遵循 XDG：

- 数据：`$XDG_DATA_HOME/VideoDownloader`，默认 `~/.local/share/VideoDownloader`
- 缓存：`$XDG_CACHE_HOME/VideoDownloader`，默认 `~/.cache/VideoDownloader`
- 下载：XDG 下载目录下的「链接解析下载器」，默认 `~/下载` 或 `~/Downloads`

可用 `VD_DATA_DIR` 指定隔离的数据目录（便携或测试用途）。Windows 使用的 `APPDATA` 环境变量仍被保留用于现有测试。

## 平台适配点

`app/platform/` 提供统一语义接口：

- `paths.py`：程序目录、XDG 数据/缓存/下载目录、可执行文件后缀、FFmpeg / ffprobe / pan-engine 查找；同时识别 Android（Chaquopy 的 `sys.platform` 也是 `linux`），避免桌面平台分支影响手机版。
- `shell.py`：用系统默认程序打开文件或网址（Qt `QDesktopServices` 优先，失败退回 `xdg-open`），在文件管理器显示文件，移动到回收站（优先 `gio trash`，失败按 freedesktop.org Trash 规范兜底）。
- `process.py`：Windows 的隐藏控制台/优先级标志在其它平台为空操作；POSIX 下结束独立进程组、后台降优先级（ffmpeg/ffprobe/pan-engine）、从 `/proc` 枚举浏览器进程。
- `secrets.py`：Linux 登录信息加密，使用系统 `openssl` 的 AES-256-CBC + PBKDF2，并加 HMAC-SHA256 校验；主密钥在数据目录 `.secret.key`（0600）或 `VD_SECRET_KEY`，同一密钥材料派生给 Go 网盘引擎的 `PAN_ENGINE_KEY`。
- `single_instance.py`：Windows 保留命名 Mutex/Event；Linux 使用 `fcntl.flock` 数据目录锁和激活文件。
- `proc_job.py`：Windows 保留 Job Object；Linux 登记子进程并设置独立进程组，正常退出时回收，异常退出由 pan-engine 检测标准输入关闭后保存并退出。
- 浏览器发现：Linux 查找 `google-chrome` / `chromium` / `brave-browser` / `microsoft-edge` 等 PATH 可执行文件，进程管理改用 `/proc`，关闭浏览器时先温和终止再强制结束。
- 更新：Linux 识别 `LinkDownloader-<版本>-linux-x86_64.tar.gz` 资源，不调用 Windows 安装器，更新窗口打开下载页/镜像；用户数据在 XDG 目录，覆盖程序目录不影响设置和历史。
- 标题栏：Linux 使用系统原生窗口装饰，不启用 Windows 自绘无边框标题栏；默认中文字体回退到 Noto Sans CJK SC / 思源黑体 / 文泉驿等已安装字体。

## 从源码运行与构建

建议使用 Python 3.12（项目依赖锁定在 `requirements.txt` 与 `constraints.txt`）：

```sh
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt -c constraints.txt
mkdir -p pan/bin
(cd pan && go build -buildvcs=true -tags nowebtorrent,purego_utp,nosqlite \
    -trimpath -ldflags '-s -w' -o bin/pan-engine ./cmd/pan-engine)
.venv/bin/python main.py
```

生成一个 Linux x86_64 发布目标（PyInstaller onedir 再打包为 tar.gz）：

```sh
.venv/bin/python tools/build_linux.py
```

脚本会编译 Linux 版 `pan-engine`、执行 PyInstaller（`build_linux.spec`）、检查包内个人数据与文件类型、在隔离数据目录运行打包产物的 `--selftest`（校验 FFmpeg/yt-dlp/浏览器查找和登录信息加解密），最后输出 `dist/linux/LinkDownloader-<版本>-linux-x86_64.tar.gz` 和 `.sha256`。构建时会把 `GITHUB_REPOSITORY`（本地则取 `origin` 仓库地址）写入包内 `update_repo.txt`，让 Linux 版检查更新时查询当前仓库；也可以用环境变量 `LD_UPDATE_REPO=owner/repo` 覆盖。

测试环境使用 Qt 的 `QT_QPA_PLATFORM=offscreen` 可直接运行界面和自检；`tools/release_check.py --bare 两端一致性 核心离线测试 软件更新测试 审计用例 内核接口` 可在 Linux 上运行除 Windows 专属权限/DPAPI 用例以外的检查。

## 自动构建与发布（GitHub Actions）

仓库包含 `.github/workflows/release-linux.yml`，这是 CI 中的自动发布流程：

- **触发方式**：
  - 推送 `v*` 标签（标签必须与 `app/__init__.py` 的 `APP_VERSION` 一致，例如 `v2.9.2`）；
  - 或在 GitHub Actions 页面手动运行「发布 Linux 桌面版」，可选填写标签（留空自动使用 `v<APP_VERSION>`）和是否只建草稿 Release。
- **流程**：`ubuntu-latest` 上安装 Python 3.12、Go、FFmpeg、桌面校验工具和 `requirements.txt` 依赖 → 运行 `tools/build_linux.py` 构建并执行包内自检 → 校验 tar.gz 的 `.sha256` → 用 `GITHUB_TOKEN` 创建/更新 GitHub Release，上传 `LinkDownloader-<版本>-linux-x86_64.tar.gz` 和 `.sha256`。有 `发布说明/<版本>.md` 时会附在 Release 说明里，并追加 Linux 包说明。
- **权限**：工作流声明了 `permissions: contents: write`；仓库需要允许 Actions 使用读写权限（fork 仓库首次使用还要在 Actions 页面启用工作流）。
- **更新检查**：打包时自动写入当前 GitHub 仓库，Linux 版检查更新时会查这个仓库的 Release；自建仓库没有上游 `dl.moyerzhang.com` 镜像域名，因此 Linux 更新窗口不会显示上游镜像按钮，直接走 GitHub Release 下载/发布页。
- **R2 镜像（可选）**：原有的「同步安装包到 Cloudflare R2」工作流现在也能识别 Linux 发布资源（tar.gz 和 `.sha256`），但只有配置了 `R2_ACCESS_KEY_ID` / `R2_SECRET_ACCESS_KEY` 才执行；没有配置时会跳过并保持成功，不影响自动发布。

## 注意

- Linux 没有 Windows DPAPI：同一系统用户可读取数据目录的 `.secret.key`，请保护好家目录权限；复制数据目录到另一台电脑/用户时需要同时保留密钥文件。
- 随包许可原文在 `_internal/notices/common.txt` 与 `_internal/notices/linux.txt`；Linux 包不内置 FFmpeg 二进制，使用系统安装的 FFmpeg 或用户自行放进 `ffmpeg/` 的文件。
