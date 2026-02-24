#!/usr/bin/env python3
import datetime as dt
import os
import re
import sys

BASE_DIR = "/home/hyeonbin/blog_bot"
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from ops.weekly_report import build_report  # noqa: E402
from telegram_notify import notify  # noqa: E402


def _extract_summary(text: str):
    m_runs = re.search(r"Runs \(7d\):\s*(\d+)", text)
    m_success = re.search(r"Success:\s*(\d+)", text)
    m_rate = re.search(r"Success rate:\s*([0-9.]+%)", text)
    if not (m_runs and m_success and m_rate):
        return "요약 추출 실패"
    return f"7일 {m_runs.group(1)}회 / 성공 {m_success.group(1)}회 / 성공률 {m_rate.group(1)}"


def main():
    path = build_report()
    if not os.path.exists(path):
        raise RuntimeError(f"리포트 파일 없음: {path}")
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()
    summary = _extract_summary(text)
    payload = {
        "bot": "260213_blog",
        "status": "WEEKLY_REPORT",
        "job_id": f"weekly-{dt.datetime.now().strftime('%Y%m%d')}",
        "report": path,
        "summary": summary,
    }
    notify(payload)
    print("weekly report sent:", summary)


if __name__ == "__main__":
    main()
