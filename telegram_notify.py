#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import time
from typing import Any, Dict, Optional

import requests


def _env(name: str, default: Optional[str] = None) -> str:
    v = os.environ.get(name, default)
    if v is None or v == "":
        raise RuntimeError(f"Missing env var: {name}")
    return v


def build_message(payload: Dict[str, Any]) -> str:
    bot = payload.get("bot", "260213_blog")
    status = payload.get("status", "UNKNOWN")
    job_id = payload.get("job_id", "-")
    title = payload.get("title", "-")
    url = payload.get("url")
    elapsed_s = payload.get("elapsed_s")
    step = payload.get("step", "-")
    error = payload.get("error", "-")

    elapsed_txt = f"{elapsed_s:.1f}s" if isinstance(elapsed_s, (int, float)) else "-"

    if status == "SUCCESS_PUBLISHED":
        return (
            f"✅ [{bot}] 발행 완료\n"
            f"- 제목: {title}\n"
            f"- 링크: {url}\n"
            f"- job_id: {job_id}\n"
            f"- 소요: {elapsed_txt}"
        )
    if status == "SUCCESS_DRAFTED":
        return (
            f"📝 [{bot}] 초안 생성(검수 필요)\n"
            f"- 제목: {title}\n"
            f"- 초안: {url}\n"
            f"- job_id: {job_id}\n"
            f"- 소요: {elapsed_txt}"
        )
    if status == "DAILY_TARGET_REACHED":
        count = payload.get("count", 3)
        date = payload.get("date", "-")
        return (
            f"🎯 [{bot}] 일일 목표 달성\n"
            f"- 날짜: {date}\n"
            f"- 완료 횟수: {count}회\n"
            f"- job_id: {job_id}"
        )
    if status == "FAILED":
        return (
            f"❌ [{bot}] 실패\n"
            f"- 단계: {step}\n"
            f"- 에러: {error}\n"
            f"- job_id: {job_id}"
        )
    if status == "WEEKLY_REPORT":
        report = payload.get("report", "-")
        summary = payload.get("summary", "")
        return (
            f"📊 [{bot}] 주간 리포트\n"
            f"- 요약: {summary}\n"
            f"- 파일: {report}\n"
            f"- job_id: {job_id}"
        )

    return f"ℹ️ [{bot}] 상태 업데이트: {status}\n- job_id: {job_id}"


def send_telegram(text: str) -> Dict[str, Any]:
    token = _env("TELEGRAM_BOT_TOKEN")
    chat_id = _env("TELEGRAM_CHAT_ID")

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": (text or "")[:4000],
        "disable_web_page_preview": True,
    }
    r = requests.post(url, json=payload, timeout=10)
    r.raise_for_status()
    return r.json()


def notify(payload: Dict[str, Any]) -> Dict[str, Any]:
    text = build_message(payload)

    last_exc = None
    for attempt in range(1, 4):
        try:
            return send_telegram(text)
        except Exception as e:
            last_exc = e
            time.sleep(2 ** (attempt - 1))
    raise RuntimeError(f"Telegram notify failed after retries: {last_exc}")


if __name__ == "__main__":
    sample = {
        "bot": "260213_blog",
        "status": "SUCCESS_PUBLISHED",
        "job_id": "260213-001",
        "title": "테스트 글",
        "url": "https://example.com",
        "elapsed_s": 1.2,
    }
    print(notify(sample))
