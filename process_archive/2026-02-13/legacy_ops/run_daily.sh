#!/usr/bin/env bash
set -euo pipefail

BASE_DIR="/home/hyeonbin/blog_bot"
LOG_DIR="$BASE_DIR/logs"
ENV_FILE="$BASE_DIR/.env.blog_bot"

mkdir -p "$LOG_DIR"

if [ -f "$ENV_FILE" ]; then
  # shellcheck disable=SC1090
  source "$ENV_FILE"
fi

cd "$BASE_DIR"
source "$BASE_DIR/venv/bin/activate"
python3 "$BASE_DIR/16_blog_start.py" >> "$LOG_DIR/daily_run.log" 2>&1

