#!/bin/sh
# 从解压目录直接启动，或从符号链接/快捷方式启动（等同双击 LinkDownloader 可执行文件）
SELF=$0
while [ -L "$SELF" ]; do
    DIR=$(CDPATH= cd -- "$(dirname -- "$SELF")" && pwd)
    SELF=$(readlink "$SELF")
    case "$SELF" in
        /*) ;;
        *) SELF="$DIR/$SELF" ;;
    esac
done
DIR=$(CDPATH= cd -- "$(dirname -- "$SELF")" && pwd)
exec "$DIR/LinkDownloader" "$@"
