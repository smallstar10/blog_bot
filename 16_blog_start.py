import time
import random
import json
import os
from datetime import datetime, timedelta

from automation.config import load_config
from automation.pipeline import run_blog_pipeline
try:
    from telegram_notify import notify
except Exception:
    notify = None


RUN_HOURS = [8, 11, 15]
BOT_NAME = "260213_blog"
DAILY_TARGET = 3
DAILY_STATE_PATH = "/home/hyeonbin/blog_bot/data/daily_completion_state.json"


def _build_daily_slots(base_date):
    slots = []
    for hour in RUN_HOURS:
        minute = random.randint(0, 30)
        second = random.randint(0, 59)
        slots.append(datetime(base_date.year, base_date.month, base_date.day, hour, minute, second))
    slots.sort()
    return slots


def _wait_until_next_slot(schedule_cache):
    now = datetime.now()
    date_key = now.strftime("%Y-%m-%d")
    if schedule_cache.get("date") != date_key:
        schedule_cache["date"] = date_key
        schedule_cache["slots"] = _build_daily_slots(now.date())
        print("📅 오늘 실행 슬롯:", [s.strftime("%H:%M:%S") for s in schedule_cache["slots"]])

    for slot in schedule_cache["slots"]:
        if slot > now:
            wait_sec = (slot - now).total_seconds()
            print(f"⏳ 다음 실행 대기: {slot.strftime('%Y-%m-%d %H:%M:%S')} ({int(wait_sec)}초)")
            time.sleep(max(1, wait_sec))
            return

    # 오늘 슬롯이 모두 지났으면 내일 슬롯 생성
    tomorrow = now.date() + timedelta(days=1)
    schedule_cache["date"] = tomorrow.strftime("%Y-%m-%d")
    schedule_cache["slots"] = _build_daily_slots(tomorrow)
    first = schedule_cache["slots"][0]
    wait_sec = (first - now).total_seconds()
    print(f"🌙 오늘 일정 종료. 내일 첫 실행 대기: {first.strftime('%Y-%m-%d %H:%M:%S')} ({int(wait_sec)}초)")
    time.sleep(max(1, wait_sec))


def _safe_notify(payload):
    if notify is None:
        print("⚠️ telegram_notify 모듈 로드 실패로 알림 스킵")
        return
    try:
        notify(payload)
    except Exception as e:
        print("⚠️ 텔레그램 알림 실패:", repr(e))


def _load_daily_state():
    today = datetime.now().strftime("%Y-%m-%d")
    default_state = {"date": today, "success_count": 0, "target_sent": False}
    if not os.path.exists(DAILY_STATE_PATH):
        return default_state
    try:
        with open(DAILY_STATE_PATH, "r", encoding="utf-8") as f:
            state = json.load(f)
    except Exception:
        return default_state

    if state.get("date") != today:
        return default_state
    if not isinstance(state.get("success_count"), int):
        state["success_count"] = 0
    if not isinstance(state.get("target_sent"), bool):
        state["target_sent"] = False
    return state


def _save_daily_state(state):
    os.makedirs(os.path.dirname(DAILY_STATE_PATH), exist_ok=True)
    with open(DAILY_STATE_PATH, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def _send_cycle_notification(cycle, started_at, result):
    now = datetime.now()
    job_id = f"{now.strftime('%Y%m%d')}-{cycle:03d}"
    elapsed_s = round(time.time() - started_at, 2)
    blog_url = result.get("url") or "https://blog.naver.com"
    title = result.get("title") or result.get("topic") or "-"
    pipeline_status = result.get("status", "unknown")

    if pipeline_status == "success":
        payload = {
            "bot": BOT_NAME,
            "status": "SUCCESS_PUBLISHED",
            "job_id": job_id,
            "title": title,
            "url": blog_url,
            "elapsed_s": elapsed_s,
        }
        _safe_notify(payload)

        state = _load_daily_state()
        state["success_count"] += 1
        if state["success_count"] >= DAILY_TARGET and not state["target_sent"]:
            _safe_notify(
                {
                    "bot": BOT_NAME,
                    "status": "DAILY_TARGET_REACHED",
                    "job_id": job_id,
                    "date": state["date"],
                    "count": state["success_count"],
                    "url": blog_url,
                }
            )
            state["target_sent"] = True
        _save_daily_state(state)
        return

    if pipeline_status == "draft_only":
        _safe_notify(
            {
                "bot": BOT_NAME,
                "status": "SUCCESS_DRAFTED",
                "job_id": job_id,
                "title": title,
                "url": blog_url,
                "elapsed_s": elapsed_s,
            }
        )
        return

    _safe_notify(
        {
            "bot": BOT_NAME,
            "status": "FAILED",
            "job_id": job_id,
            "step": pipeline_status,
            "error": result.get("error", "-"),
            "url": blog_url,
        }
    )


def main():
    cfg = load_config()
    cycle = 0
    schedule_cache = {"date": None, "slots": []}
    while True:
        _wait_until_next_slot(schedule_cache)
        cycle += 1
        started_at = time.time()
        print(f"\n===== BLOG BOT CYCLE #{cycle} START =====")
        try:
            result = run_blog_pipeline(cfg) or {}
            _send_cycle_notification(cycle, started_at, result)
        except KeyboardInterrupt:
            raise
        except Exception as e:
            print("❌ 사이클 실패:", repr(e))
            _safe_notify(
                {
                    "bot": BOT_NAME,
                    "status": "FAILED",
                    "job_id": f"{datetime.now().strftime('%Y%m%d')}-{cycle:03d}",
                    "step": "run_blog_pipeline",
                    "error": repr(e),
                    "url": f"https://blog.naver.com/{cfg.naver_id}",
                }
            )
        print(f"===== BLOG BOT CYCLE #{cycle} END =====")
        time.sleep(1)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n🛑 사용자 요청으로 중지")
