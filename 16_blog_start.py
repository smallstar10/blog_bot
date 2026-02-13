import time
import random
from datetime import datetime, timedelta

from automation.config import load_config
from automation.pipeline import run_blog_pipeline


RUN_HOURS = [8, 11, 15]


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


def main():
    cfg = load_config()
    cycle = 0
    schedule_cache = {"date": None, "slots": []}
    while True:
        _wait_until_next_slot(schedule_cache)
        cycle += 1
        print(f"\n===== BLOG BOT CYCLE #{cycle} START =====")
        try:
            run_blog_pipeline(cfg)
        except KeyboardInterrupt:
            raise
        except Exception as e:
            print("❌ 사이클 실패:", repr(e))
        print(f"===== BLOG BOT CYCLE #{cycle} END =====")
        time.sleep(1)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n🛑 사용자 요청으로 중지")
