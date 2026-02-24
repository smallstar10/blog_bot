import json
import os
import re
import time
import uuid
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from html import unescape
from datetime import datetime

from automation.config import load_config
from automation.pipeline import run_blog_pipeline
from automation.tistory_pipeline import run_tistory_pipeline


STATE_PATH = "/home/hyeonbin/blog_bot/data/telegram_topic_state.json"


def _tg_call(token: str, method: str, payload: dict):
    url = f"https://api.telegram.org/bot{token}/{method}"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=35) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if not data.get("ok"):
        raise RuntimeError(f"telegram api error: {data}")
    return data.get("result")


def _send_message(token: str, chat_id: str, text: str, reply_markup: dict | None = None):
    payload = {"chat_id": chat_id, "text": text, "disable_web_page_preview": True}
    if reply_markup:
        payload["reply_markup"] = reply_markup
    return _tg_call(token, "sendMessage", payload)


def _answer_callback(token: str, callback_query_id: str, text: str = "확인했습니다"):
    return _tg_call(token, "answerCallbackQuery", {"callback_query_id": callback_query_id, "text": text})


def _normalize_tistory_url(raw_url: str) -> str:
    url = str(raw_url or "").strip()
    if not url.startswith("http"):
        return url
    if "tistory.com" not in url:
        return url

    try:
        parsed = urllib.parse.urlsplit(url)
        safe_path = urllib.parse.quote(urllib.parse.unquote(parsed.path), safe="/%:@")
        safe_query = urllib.parse.quote(urllib.parse.unquote(parsed.query), safe="=&%/:+,-._")
        normalized = urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, safe_path, safe_query, ""))
    except Exception:
        normalized = url

    try:
        req = urllib.request.Request(
            normalized,
            headers={"User-Agent": "Mozilla/5.0"},
            method="GET",
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            final_url = str(resp.geturl() or normalized).strip()
            body = resp.read(180000).decode("utf-8", errors="ignore")

        m = re.search(
            r'<meta[^>]+property=["\']og:url["\'][^>]+content=["\']([^"\']+)["\']',
            body,
            flags=re.IGNORECASE,
        )
        if m:
            og_url = m.group(1).strip()
            if og_url.startswith("http"):
                return og_url
        return final_url or normalized
    except Exception:
        return normalized


def _normalize_title_for_match(text: str) -> str:
    return re.sub(r"\s+", "", unescape(str(text or "")).strip()).lower()


def _find_tistory_url_from_rss(base_url: str, title: str) -> str:
    url = str(base_url or "").strip()
    if "tistory.com" not in url:
        return ""

    parsed = urllib.parse.urlsplit(url)
    if not parsed.scheme or not parsed.netloc:
        return ""

    target = _normalize_title_for_match(title)
    if not target:
        return ""

    rss_url = f"{parsed.scheme}://{parsed.netloc}/rss"
    try:
        req = urllib.request.Request(
            rss_url,
            headers={"User-Agent": "Mozilla/5.0"},
            method="GET",
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            xml_bytes = resp.read()
        root = ET.fromstring(xml_bytes)
        channel = root.find("channel")
        if channel is None:
            return ""
        for item in channel.findall("item"):
            item_title = item.findtext("title") or ""
            item_link = (item.findtext("link") or "").strip()
            if not item_link.startswith("http"):
                continue
            if _normalize_title_for_match(item_title) == target:
                return item_link
    except Exception:
        return ""
    return ""


def _load_state():
    if not os.path.exists(STATE_PATH):
        return {"offset": 0, "pending": {}}
    try:
        with open(STATE_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
            if "offset" not in data:
                data["offset"] = 0
            if "pending" not in data:
                data["pending"] = {}
            return data
    except Exception:
        return {"offset": 0, "pending": {}}


def _save_state(state):
    os.makedirs(os.path.dirname(STATE_PATH), exist_ok=True)
    with open(STATE_PATH, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False)


def _extract_command(text: str) -> dict:
    t = (text or "").strip()
    if not t:
        return {"kind": "none", "topic": "", "target": "both"}
    if t.startswith("/start"):
        return {"kind": "start", "topic": "", "target": "both"}

    write_cmds = [
        ("/티스토리 글쓰기", "tistory"),
        ("/티스토리글쓰기", "tistory"),
        ("/네이버 글쓰기", "naver"),
        ("/네이버글쓰기", "naver"),
        ("/글쓰기", "both"),
        ("/write", "both"),
    ]
    for prefix, target in write_cmds:
        if t.startswith(prefix):
            topic = t[len(prefix) :].strip()
            return {"kind": "write", "topic": topic, "target": target}

    if t.startswith("/topic "):
        return {"kind": "topic_prompt", "topic": t.replace("/topic", "", 1).strip(), "target": "both"}
    if t.startswith("/"):
        return {"kind": "unknown", "topic": "", "target": "both"}
    return {"kind": "topic_prompt", "topic": t, "target": "both"}


def _send_publish_result(token: str, chat_id: str, channel: str, result: dict):
    status = (result or {}).get("status", "unknown")
    title = (result or {}).get("title") or (result or {}).get("topic") or "-"
    url = str((result or {}).get("url") or "-")
    if channel == "티스토리":
        url = _normalize_tistory_url(url)
        if "/entry/" in url:
            rss_url = _find_tistory_url_from_rss(url, title)
            if rss_url:
                url = rss_url
    fail_code = (result or {}).get("fail_code", "")
    if status == "success":
        _send_message(token, chat_id, f"✅ {channel} 발행 완료\n제목: {title}\n링크: {url}")
        return
    if status == "draft_only":
        _send_message(token, chat_id, f"📝 {channel} 초안 저장\n제목: {title}\n경로: {url}")
        return
    err = re.sub(r"\s+", " ", str((result or {}).get("error") or "")).strip()
    err_line = f"\nerror={err[:200]}" if err else ""
    _send_message(token, chat_id, f"⚠️ {channel} 발행 실패\nstatus={status}\nfail_code={fail_code}{err_line}")


def _run_publish_job(
    token: str,
    chat_id: str,
    cfg,
    topic: str | None,
    run_naver: bool | None = None,
    run_tistory: bool | None = None,
):
    publish_naver = cfg.publish_naver if run_naver is None else bool(run_naver)
    publish_tistory = cfg.publish_tistory if run_tistory is None else bool(run_tistory)

    if publish_naver and publish_tistory:
        target_text = "네이버 + 티스토리"
    elif publish_naver:
        target_text = "네이버"
    elif publish_tistory:
        target_text = "티스토리"
    else:
        target_text = "없음"

    topic_text = (topic or "").strip()
    if topic_text:
        _send_message(token, chat_id, f"발행 시작: {topic_text}\n대상: {target_text}")
    else:
        _send_message(token, chat_id, f"발행 시작: 자동 주제 선정\n대상: {target_text}")

    if not publish_naver and not publish_tistory:
        _send_message(token, chat_id, "⚠️ PUBLISH_NAVER/PUBLISH_TISTORY가 모두 false라서 발행을 건너뜁니다.")
        return

    naver_result = {}
    tistory_result = {}
    if publish_naver:
        _send_message(token, chat_id, "⏳ [네이버] 시작")

        def _naver_progress(msg: str):
            _send_message(token, chat_id, f"⏳ [네이버] {msg}")

        try:
            naver_result = run_blog_pipeline(cfg, forced_topic=(topic_text or None), progress_callback=_naver_progress)
        except Exception as e:
            naver_result = {
                "status": "run_blog_pipeline",
                "error": repr(e),
                "url": f"https://blog.naver.com/{cfg.naver_id}",
            }
        _send_publish_result(token, chat_id, "네이버", naver_result)
    else:
        _send_message(token, chat_id, "ℹ️ [네이버] PUBLISH_NAVER=false, 스킵")

    if publish_tistory:
        _send_message(token, chat_id, "⏳ [티스토리] 시작")

        def _tistory_progress(msg: str):
            _send_message(token, chat_id, f"⏳ [티스토리] {msg}")

        forced_tistory_topic = topic_text or None
        avoid_topic = None
        if (
            publish_naver
            and not forced_tistory_topic
            and cfg.tistory_daily_avoid_same_topic
            and naver_result
        ):
            avoid_topic = (naver_result.get("topic") or "").strip() or None
        try:
            tistory_result = run_tistory_pipeline(
                cfg,
                avoid_topic=avoid_topic,
                forced_topic=forced_tistory_topic,
                progress_callback=_tistory_progress,
            )
        except Exception as e:
            tistory_result = {
                "status": "run_tistory_pipeline",
                "error": repr(e),
                "url": f"https://{cfg.tistory_daily_blog_name}.tistory.com",
            }
        _send_publish_result(token, chat_id, "티스토리", tistory_result)
    else:
        _send_message(token, chat_id, "ℹ️ [티스토리] PUBLISH_TISTORY=false, 스킵")

    summary = (
        f"완료 요약\n"
        f"- 네이버: {(naver_result or {}).get('status', 'skip')}\n"
        f"- 티스토리: {(tistory_result or {}).get('status', 'skip')}"
    )
    _send_message(token, chat_id, summary)


def run_telegram_topic_bot():
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    default_chat = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    allowed_chat = os.getenv("TELEGRAM_ALLOWED_CHAT_ID", default_chat).strip()

    if not token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN 환경변수가 비어 있음")
    if not allowed_chat:
        raise RuntimeError("TELEGRAM_CHAT_ID 또는 TELEGRAM_ALLOWED_CHAT_ID 설정 필요")

    cfg = load_config()
    state = _load_state()

    print("✅ telegram topic bot started")
    while True:
        try:
            updates = _tg_call(
                token,
                "getUpdates",
                {"offset": state["offset"] + 1, "timeout": 30, "allowed_updates": ["message", "callback_query"]},
            )
        except Exception as e:
            print("⚠️ getUpdates 실패:", repr(e))
            time.sleep(2)
            continue

        for upd in updates or []:
            update_id = int(upd.get("update_id", 0))
            if update_id > state["offset"]:
                state["offset"] = update_id

            # 1) 일반 메시지 -> 주제 등록 + 확인 버튼
            msg = upd.get("message")
            if msg:
                chat_id = str(msg.get("chat", {}).get("id", ""))
                if chat_id != allowed_chat:
                    continue
                command = _extract_command(msg.get("text", ""))
                if command.get("kind") == "start":
                    _send_message(
                        token,
                        chat_id,
                        "사용법:\n"
                        "- /글쓰기 : 자동 주제로 네이버+티스토리 발행\n"
                        "- /글쓰기 주제문장 : 지정 주제로 네이버+티스토리 발행\n"
                        "- /네이버 글쓰기 [주제] : 네이버만 발행\n"
                        "- /티스토리 글쓰기 [주제] : 티스토리만 발행\n"
                        "- /topic 주제문장 : 확인 버튼 후 네이버+티스토리 발행",
                    )
                    continue
                if command.get("kind") == "write":
                    forced_topic = str(command.get("topic") or "").strip()
                    target = str(command.get("target") or "both").strip().lower()
                    run_naver = target in {"both", "naver"}
                    run_tistory = target in {"both", "tistory"}
                    try:
                        _run_publish_job(
                            token,
                            chat_id,
                            cfg,
                            forced_topic,
                            run_naver=run_naver,
                            run_tistory=run_tistory,
                        )
                    except Exception as e:
                        _send_message(token, chat_id, f"❌ 실행 중 오류: {repr(e)}")
                    continue
                topic = str(command.get("topic") or "").strip()
                if not topic:
                    continue

                job_id = uuid.uuid4().hex[:10]
                state["pending"][job_id] = {
                    "topic": topic,
                    "chat_id": chat_id,
                    "created_at": datetime.now().isoformat(timespec="seconds"),
                }
                _save_state(state)

                markup = {
                    "inline_keyboard": [[
                        {"text": "✅ 발행", "callback_data": f"publish:{job_id}"},
                        {"text": "❌ 취소", "callback_data": f"cancel:{job_id}"},
                    ]]
                }
                _send_message(
                    token,
                    chat_id,
                    f"주제: {topic}\n\n이 주제로 블로그 글을 올릴까요?",
                    reply_markup=markup,
                )
                continue

            # 2) 버튼 콜백 -> 발행/취소
            cb = upd.get("callback_query")
            if cb:
                chat_id = str(cb.get("message", {}).get("chat", {}).get("id", ""))
                if chat_id != allowed_chat:
                    continue
                data = cb.get("data", "")
                cb_id = cb.get("id", "")

                if ":" not in data:
                    _answer_callback(token, cb_id, "알 수 없는 요청")
                    continue

                action, job_id = data.split(":", 1)
                job = state["pending"].get(job_id)
                if not job:
                    _answer_callback(token, cb_id, "이미 처리되었거나 만료되었습니다")
                    continue

                if action == "cancel":
                    del state["pending"][job_id]
                    _save_state(state)
                    _answer_callback(token, cb_id, "취소되었습니다")
                    _send_message(token, chat_id, "취소 완료")
                    continue

                if action == "publish":
                    del state["pending"][job_id]
                    _save_state(state)
                    _answer_callback(token, cb_id, "발행 시작")
                    try:
                        _run_publish_job(token, chat_id, cfg, job["topic"])
                    except Exception as e:
                        _send_message(token, chat_id, f"❌ 실행 중 오류: {repr(e)}")

        _save_state(state)


def main():
    run_telegram_topic_bot()


if __name__ == "__main__":
    main()
