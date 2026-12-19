#!/bin/sh
# 可选：把当前解压好的 Linux 版安装到当前用户目录，并登记桌面菜单项。
# 不安装也可以直接运行本目录下的 ./LinkDownloader。
set -eu
SRC=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
APP_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/LinkDownloader"
BIN_DIR="$HOME/.local/bin"
DESKTOP_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
ICON_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/256x256/apps"

mkdir -p "$APP_DIR" "$BIN_DIR" "$DESKTOP_DIR" "$ICON_DIR"
# 复制整个程序目录（同目录重复运行会覆盖程序文件，不碰用户数据；用户数据在 XDG_DATA_HOME/VideoDownloader）
cp -a "$SRC/." "$APP_DIR/"
cat > "$BIN_DIR/link-downloader" <<WRAPPER
#!/bin/sh
exec "$APP_DIR/LinkDownloader.sh" "\$@"
WRAPPER
chmod +x "$BIN_DIR/link-downloader"
cp -f "$APP_DIR/_internal/app/icon.png" "$ICON_DIR/LinkDownloader.png"
cat > "$DESKTOP_DIR/LinkDownloader.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Version=1.0
Name=Link Downloader
Name[zh_CN]=链接解析下载器
Comment=Video and cloud drive link downloader
Comment[zh_CN]=视频与网盘链接解析下载器
Exec="$APP_DIR/LinkDownloader.sh" %U
Icon=$ICON_DIR/LinkDownloader.png
Terminal=false
Categories=Network;FileTransfer;
StartupNotify=true
DESKTOP
chmod +x "$APP_DIR/LinkDownloader" "$APP_DIR/LinkDownloader.sh" "$APP_DIR/install.sh"
if command -v update-desktop-database >/dev/null 2>&1; then update-desktop-database "$DESKTOP_DIR" >/dev/null 2>&1 || true; fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then gtk-update-icon-cache -q "${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor" >/dev/null 2>&1 || true; fi
echo "已安装到 $APP_DIR"
echo "可以在应用菜单搜索「链接解析下载器」，或运行：$BIN_DIR/link-downloader"
