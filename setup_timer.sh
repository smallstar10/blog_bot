#!/usr/bin/env bash
set -euo pipefail

BASE_DIR="/home/hyeonbin/blog_bot"
USER_SYSTEMD_DIR="$HOME/.config/systemd/user"

mkdir -p "$USER_SYSTEMD_DIR"
cp -f "$BASE_DIR/systemd/blog-bot.service" "$USER_SYSTEMD_DIR/blog-bot.service"
cp -f "$BASE_DIR/systemd/blog-bot.timer" "$USER_SYSTEMD_DIR/blog-bot.timer"

systemctl --user daemon-reload
systemctl --user enable --now blog-bot.timer
systemctl --user status blog-bot.timer --no-pager

echo "Timer installed. Next runs:"
systemctl --user list-timers --all | grep blog-bot || true

