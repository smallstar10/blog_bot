import time
import random
import json
import os
import fcntl
from datetime import datetime, timedelta

from automation.config import load_config
from automation.pipeline import run_blog_pipeline
from automation.tistory_pipeline import run_tistory_pipeline
try:
    from telegram_notify import notify
except Exception:
    notify = None


RUN_HOURS = [8, 11, 15]
BOT_NAME = "260213_blog"
DAILY_TARGET = 3
DAILY_STATE_PATH = "/home/hyeonbin/blog_bot/data/daily_completion_state.json"
DAILY_STATE_FALLBACK_PATH = "/home/hyeonbin/blog_bot/data/daily_completion_state.user.json"
LOCK_PATH = "/home/hyeonbin/blog_bot/data/260213_blog.lock"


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
    candidates = [DAILY_STATE_PATH, DAILY_STATE_FALLBACK_PATH]
    state = None
    for path in candidates:
        if not os.path.exists(path):
            continue
        try:
            with open(path, "r", encoding="utf-8") as f:
                state = json.load(f)
            break
        except Exception:
            state = None
            continue
    if state is None:
        return default_state

    if state.get("date") != today:
        return default_state
    if not isinstance(state.get("success_count"), int):
        state["success_count"] = 0
    if not isinstance(state.get("target_sent"), bool):
        state["target_sent"] = False
    return state


def _save_daily_state(state):
    candidates = [DAILY_STATE_PATH, DAILY_STATE_FALLBACK_PATH]
    last_exc = None
    for path in candidates:
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                json.dump(state, f, ensure_ascii=False, indent=2)
            return
        except PermissionError as e:
            last_exc = e
            continue
    if last_exc:
        print("⚠️ daily state 저장 권한 없음:", repr(last_exc))


def _send_cycle_notification(cycle, started_at, result, channel="naver", track_daily_target=True):
    now = datetime.now()
    job_id = f"{now.strftime('%Y%m%d')}-{cycle:03d}"
    elapsed_s = round(time.time() - started_at, 2)
    default_url = "https://blog.naver.com" if channel == "naver" else "https://tistory.com"
    blog_url = result.get("url") or default_url
    title = result.get("title") or result.get("topic") or "-"
    pipeline_status = result.get("status", "unknown")
    bot_name = f"{BOT_NAME}:{channel}"

    if pipeline_status == "success":
        payload = {
            "bot": bot_name,
            "status": "SUCCESS_PUBLISHED",
            "job_id": job_id,
            "title": title,
            "url": blog_url,
            "elapsed_s": elapsed_s,
        }
        _safe_notify(payload)

        if track_daily_target:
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
                "bot": bot_name,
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
            "bot": bot_name,
            "status": "FAILED",
            "job_id": job_id,
            "step": pipeline_status,
            "error": result.get("error", "-"),
            "url": blog_url,
        }
    )


def main():
    os.makedirs(os.path.dirname(LOCK_PATH), exist_ok=True)
    lock_fp = open(LOCK_PATH, "w")
    try:
        fcntl.flock(lock_fp, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print("ℹ️ 이미 실행 중인 blog bot 인스턴스가 있어 종료합니다.")
        return

    cfg = load_config()
    cycle = 0
    schedule_cache = {"date": None, "slots": []}
    while True:
        _wait_until_next_slot(schedule_cache)
        cycle += 1
        print(f"\n===== BLOG BOT CYCLE #{cycle} START =====")
        try:
            if not cfg.publish_naver and not cfg.publish_tistory:
                print("⚠️ PUBLISH_NAVER/PUBLISH_TISTORY 모두 비활성화되어 이번 사이클을 스킵합니다.")
                _safe_notify(
                    {
                        "bot": BOT_NAME,
                        "status": "SKIPPED_ALL",
                        "job_id": f"{datetime.now().strftime('%Y%m%d')}-{cycle:03d}",
                    }
                )
                print(f"===== BLOG BOT CYCLE #{cycle} END =====")
                time.sleep(1)
                continue

            naver_result = None
            if cfg.publish_naver:
                naver_started = time.time()
                try:
                    naver_result = run_blog_pipeline(cfg) or {}
                except Exception as e:
                    print("❌ 네이버 파이프라인 실패:", repr(e))
                    naver_result = {
                        "status": "run_blog_pipeline",
                        "error": repr(e),
                        "url": f"https://blog.naver.com/{cfg.naver_id}",
                    }
                _send_cycle_notification(cycle, naver_started, naver_result, channel="naver", track_daily_target=True)
            else:
                print("ℹ️ PUBLISH_NAVER=false: 네이버 발행 스킵")

            if cfg.publish_tistory:
                avoid_topic = None
                if cfg.tistory_daily_avoid_same_topic and naver_result:
                    avoid_topic = (naver_result.get("topic") or "").strip() or None

                tistory_started = time.time()
                try:
                    tistory_result = run_tistory_pipeline(cfg, avoid_topic=avoid_topic) or {}
                except Exception as e:
                    print("❌ 티스토리 파이프라인 실패:", repr(e))
                    tistory_result = {
                        "status": "run_tistory_pipeline",
                        "error": repr(e),
                        "url": f"https://{cfg.tistory_daily_blog_name}.tistory.com",
                    }
                _send_cycle_notification(
                    cycle,
                    tistory_started,
                    tistory_result,
                    channel="tistory",
                    track_daily_target=not cfg.publish_naver,
                )
            else:
                print("ℹ️ PUBLISH_TISTORY=false: 티스토리 발행 스킵")
        except KeyboardInterrupt:
            raise
        except Exception as e:
            print("❌ 사이클 실패:", repr(e))
            _safe_notify(
                {
                    "bot": BOT_NAME,
                    "status": "FAILED",
                    "job_id": f"{datetime.now().strftime('%Y%m%d')}-{cycle:03d}",
                    "step": "run_cycle",
                    "error": repr(e),
                    "url": f"https://blog.naver.com/{cfg.naver_id}" if cfg.publish_naver else f"https://{cfg.tistory_daily_blog_name}.tistory.com",
                }
            )
        print(f"===== BLOG BOT CYCLE #{cycle} END =====")
        time.sleep(1)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n🛑 사용자 요청으로 중지")
