import time
import os
import random
import csv
import re
from datetime import datetime

from automation.browser import (
    attach,
    click_final_publish_human,
    close_popup,
    fill_title_body,
    keep_only_one_tab,
    open_publish_layer,
    select_publish_category,
    switch_to_mainframe,
    switch_to_publish_context,
    wait_editor_ready,
)
from automation.config import AppConfig
from automation.content import generate_post_with_gemma
from automation.image_gen import generate_images_for_topic
from automation.naver_feed import fetch_recent_post_links
from automation.openverse import fetch_openverse_images
from automation.perf_loop import append_outcome, build_feedback_hint
from automation.style_benchmark import build_style_context
from automation.topics import build_daily_topic_context, classify_domain
from automation.web_images import fetch_web_images_with_sources
from automation.wikimedia import fetch_wikimedia_images


REPORTS_CSV_PATH = "/home/hyeonbin/blog_bot/reports/stats.csv"
PUBLISH_MAX_RETRY = 3


def _detect_language_mode_from_topic(topic: str):
    t = (topic or "").strip()
    if not t:
        return "ko"
    has_korean = any("\uac00" <= ch <= "\ud7a3" for ch in t)
    has_english = any(("a" <= ch.lower() <= "z") for ch in t)
    if has_english and not has_korean:
        return "en"
    return "ko"


def build_post_content(cfg: AppConfig, topic_context, style_context=None):
    if not cfg.use_gemma:
        raise RuntimeError("USE_GEMMA=false 상태에서는 실행하지 않음")
    title_text, body_text = generate_post_with_gemma(
        cfg,
        topic_context=topic_context,
        style_context=style_context,
    )
    print("📝 Gemma 생성 제목:", title_text)
    print("🧾 본문 길이:", len(body_text))
    return title_text, body_text

def pick_post_images(cfg: AppConfig):
    if not cfg.use_local_images_fallback:
        return []
    if not cfg.use_images:
        return []
    if not os.path.isdir(cfg.image_dir):
        return []

    exts = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
    files = []
    for name in os.listdir(cfg.image_dir):
        path = os.path.join(cfg.image_dir, name)
        if os.path.isfile(path) and os.path.splitext(name.lower())[1] in exts:
            files.append(path)

    if not files:
        return []

    random.shuffle(files)
    return files[: max(0, cfg.max_images_per_post)]


def _build_cta_lines(cfg: AppConfig):
    lines = []
    if cfg.cta_youtube_url:
        lines.append(f"- 영상 가이드는 여기서 확인: {cfg.cta_youtube_url}")
    if cfg.cta_template_url:
        lines.append(f"- 자동화 템플릿/자료: {cfg.cta_template_url}")
    if cfg.cta_contact_url:
        lines.append(f"- 문의 및 협업: {cfg.cta_contact_url}")
    return lines


def _parse_category_map(raw: str):
    out = {}
    for part in (raw or "").split(","):
        if ":" not in part:
            continue
        k, v = part.split(":", 1)
        k, v = k.strip(), v.strip()
        if k and v:
            out[k] = v
    return out


def _classify_publish_fail(exc: Exception):
    msg = str(exc or "")
    if "발행 버튼을 못 찾음" in msg:
        return "PUBLISH_BTN_NOT_FOUND"
    if "발행 레이어 감지 실패" in msg:
        return "PUBLISH_LAYER_NOT_READY"
    if "발행 레이어 컨텍스트" in msg:
        return "PUBLISH_CONTEXT_NOT_FOUND"
    if "최종 발행 버튼 후보" in msg:
        return "FINAL_PUBLISH_BTN_NOT_FOUND"
    if "timed out" in msg.lower() or "timeout" in msg.lower():
        return "PUBLISH_TIMEOUT"
    return "PUBLISH_UNKNOWN"


def _append_stats_row(row: dict):
    os.makedirs(os.path.dirname(REPORTS_CSV_PATH), exist_ok=True)
    headers = [
        "timestamp",
        "status",
        "topic",
        "domain",
        "publish_attempts",
        "fail_code",
        "error",
        "screenshot",
    ]
    exists = os.path.exists(REPORTS_CSV_PATH)
    with open(REPORTS_CSV_PATH, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=headers)
        if not exists:
            writer.writeheader()
        writer.writerow({k: row.get(k, "") for k in headers})


def _looks_already_published(driver, cfg: AppConfig):
    try:
        url = (driver.current_url or "").strip().lower()
    except Exception:
        url = ""

    nid = (cfg.naver_id or "").strip().lower()
    if nid and re.search(rf"blog\.naver\.com/{re.escape(nid)}/\d+", url):
        return True
    if ("postview.naver.com" in url or "postview.nhn" in url) and "blogid=" in url:
        return True

    try:
        page = (driver.page_source or "").lower()
    except Exception:
        page = ""

    if (
        ("blog.naver.com" in url or "postview" in url)
        and "redirect=write" not in url
        and "btn_publish" not in page
        and "발행 시간" not in page
    ):
        return True
    return False


def run_blog_pipeline(cfg: AppConfig, forced_topic: str | None = None, progress_callback=None):
    def _progress(msg: str):
        if not progress_callback:
            return
        try:
            progress_callback(msg)
        except Exception:
            pass

    stats = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "status": "started",
        "topic": "",
        "title": "",
        "url": f"https://blog.naver.com/{cfg.naver_id}",
        "domain": "",
        "publish_attempts": 0,
        "fail_code": "",
        "error": "",
        "screenshot": "",
    }
    style_name = ""
    body_len = 0
    image_count = 0
    source_mix = []

    def _save_outcome():
        append_outcome(
            cfg,
            {
                "timestamp": stats.get("timestamp"),
                "status": stats.get("status"),
                "topic": stats.get("topic"),
                "title": stats.get("title"),
                "title_head": (stats.get("title") or "")[:16],
                "domain": stats.get("domain"),
                "style_name": style_name,
                "body_len": body_len,
                "image_count": image_count,
                "source_mix": source_mix,
                "fail_code": stats.get("fail_code"),
            },
        )

    _progress("브라우저 연결 중...")
    driver = attach(cfg)
    keep_only_one_tab(driver)

    try:
        driver.set_window_size(cfg.browser_width, cfg.browser_height)
    except Exception:
        pass

    _progress("네이버 에디터 진입 중...")
    driver.get(f"https://blog.naver.com/{cfg.naver_id}?Redirect=Write")
    switch_to_mainframe(driver)
    wait_editor_ready(driver)
    close_popup(driver)

    if forced_topic:
        forced_topic = forced_topic.strip()
        forced_lang = _detect_language_mode_from_topic(forced_topic)
        topic_context = {
            "topic": forced_topic,
            "input_title": forced_topic,
            "preserve_input_title": True,
            "selected_domain": classify_domain(forced_topic),
            "language_mode": forced_lang,
            "candidates_count": 1,
            "source_mix": ["telegram_manual"],
            "rejection_stats": {},
            "headlines": [],
            "trend_headlines": [],
        }
    else:
        _progress("실시간 주제 수집 중...")
        try:
            topic_context = build_daily_topic_context(cfg)
        except Exception as e:
            print("❌ 주제 수집 실패로 사이클 스킵:", repr(e))
            shot = "FAIL_topic_collection.png"
            driver.save_screenshot(shot)
            stats.update(
                {
                    "status": "topic_fail",
                    "fail_code": "TOPIC_COLLECTION_FAILED",
                    "error": repr(e),
                    "screenshot": shot,
                }
            )
            _append_stats_row(stats)
            _save_outcome()
            return dict(stats)

    topic_context["feedback_hint"] = build_feedback_hint(cfg)

    stats["topic"] = topic_context.get("topic", "")
    stats["domain"] = topic_context.get("selected_domain", "")
    source_mix = topic_context.get("source_mix", [])

    print("🔥 오늘 주제:", topic_context.get("topic", ""))
    _progress(f"주제 확정: {topic_context.get('topic', '')}")
    if topic_context.get("selected_domain"):
        print("🧭 선택 도메인:", topic_context.get("selected_domain"))
    if topic_context.get("candidates_count") is not None:
        print("🗂️ 최종 후보 수:", topic_context.get("candidates_count"))
    if topic_context.get("source_mix"):
        print("🧩 소스 믹스:", ", ".join(topic_context.get("source_mix", [])))
    if topic_context.get("rejection_stats"):
        print("🧹 필터 통계:", topic_context.get("rejection_stats"))

    style_context = build_style_context(cfg, topic_context)
    style_name = (style_context.get("style") or {}).get("name", "")
    print(
        "🧪 스타일 벤치마크:",
        "ON" if style_context.get("benchmark_used") else "OFF",
        f"(cycle={style_context.get('cycle')})",
    )
    if style_context.get("style"):
        print("✍️ 선택 문체:", style_context["style"].get("name"))
    if style_context.get("signals"):
        print("📐 벤치마크 시그널:", style_context.get("signals"))

    _progress("본문 생성(AI) 요청 중... 최대 3분 소요될 수 있어요.")
    try:
        title_text, body_text = build_post_content(cfg, topic_context, style_context=style_context)
    except Exception as e:
        print("❌ Gemma 생성 실패로 작업 중단:", repr(e))
        shot = "FAIL_gemma_generation.png"
        driver.save_screenshot(shot)
        stats.update(
            {
                "status": "content_fail",
                "fail_code": "CONTENT_GENERATION_FAILED",
                "error": repr(e),
                "screenshot": shot,
            }
        )
        _append_stats_row(stats)
        _save_outcome()
        return dict(stats)
    stats["title"] = title_text
    body_len = len(body_text or "")
    _progress("이미지 수집/생성 중...")
    ai_images = generate_images_for_topic(cfg, topic_context.get("topic", ""))
    if ai_images:
        print("🧠 AI 이미지 생성 수:", len(ai_images))
    wiki_images = fetch_wikimedia_images(cfg, topic_context.get("topic", ""), limit=cfg.max_images_per_post)
    if wiki_images:
        print("🖼️ Wikimedia 이미지 수:", len(wiki_images))
    openverse_images = []
    if len(wiki_images) < cfg.max_images_per_post:
        need = cfg.max_images_per_post - len(wiki_images)
        openverse_images = fetch_openverse_images(cfg, topic_context.get("topic", ""), limit=need)
        if openverse_images:
            print("🖼️ Openverse 이미지 수:", len(openverse_images))
    web_images = []
    if len(wiki_images) + len(openverse_images) < cfg.max_images_per_post:
        need = cfg.max_images_per_post - len(wiki_images) - len(openverse_images)
        web_images = fetch_web_images_with_sources(cfg, topic_context.get("topic", ""), limit=need)
        if web_images:
            print("🖼️ Web 이미지 수:", len(web_images))

    image_items = []
    image_items.extend({"path": p, "caption": ""} for p in ai_images)
    image_items.extend(wiki_images)
    image_items.extend(openverse_images)
    image_items.extend(web_images)

    if not image_items:
        image_items.extend({"path": p, "caption": ""} for p in pick_post_images(cfg))
    image_count = len(image_items)

    internal_links = []
    if cfg.internal_link_count > 0:
        try:
            internal_links = fetch_recent_post_links(cfg.naver_id, limit=cfg.internal_link_count)
        except Exception as e:
            print("⚠️ 내부 링크 수집 실패:", repr(e))
    cta_lines = _build_cta_lines(cfg)

    print("📝 이번 글:", title_text)
    print("🖼️ 이미지 개수:", len(image_items))
    _progress("에디터에 제목/본문/이미지 입력 중...")
    fill_title_body(
        driver,
        title_text,
        body_text,
        image_paths=image_items,
        insert_every=cfg.image_insert_every_paragraphs,
        internal_links=internal_links,
        cta_lines=cta_lines,
        append_ai_disclosure=cfg.append_ai_disclosure,
    )

    if cfg.do_final_publish:
        _progress("발행 단계 진행 중...")
        success = False
        last_exc = None
        last_fail_code = ""
        last_shot = ""
        for attempt in range(1, PUBLISH_MAX_RETRY + 1):
            stats["publish_attempts"] = attempt
            try:
                if _looks_already_published(driver, cfg):
                    print(f"✅ 이미 발행된 상태 감지 (attempt {attempt}/{PUBLISH_MAX_RETRY})")
                    success = True
                    break
                ok = open_publish_layer(driver)
                driver.save_screenshot("AFTER_open_publish_layer.png")
                if not ok:
                    raise RuntimeError("발행 레이어 감지 실패")
                print("✅ 발행 레이어 열린 것으로 보임 (AFTER_open_publish_layer.png)")

                switch_to_publish_context(driver)
                domain = topic_context.get("selected_domain", "")
                category_map = _parse_category_map(cfg.category_map)
                category_label = category_map.get(domain, "")
                if category_label:
                    ok_cat = select_publish_category(driver, category_label)
                    print(f"🗂️ 카테고리 매핑 시도: {domain} -> {category_label} ({'OK' if ok_cat else 'SKIP'})")
                click_final_publish_human(driver)
                driver.save_screenshot("AFTER_final_publish_click.png")
                print(f"✅ 최종 발행 성공 (attempt {attempt}/{PUBLISH_MAX_RETRY})")
                success = True
                break
            except Exception as e:
                if _looks_already_published(driver, cfg):
                    print(f"✅ 예외 발생했지만 발행 완료 상태 확인 (attempt {attempt}/{PUBLISH_MAX_RETRY})")
                    _progress(f"발행 판정 보정: 예외 후 발행 완료 상태 확인 (try {attempt})")
                    success = True
                    break
                last_exc = e
                last_fail_code = _classify_publish_fail(e)
                last_shot = f"FAIL_publish_{last_fail_code}_try{attempt}.png"
                try:
                    driver.save_screenshot(last_shot)
                except Exception:
                    last_shot = ""
                print(f"❌ publish 재시도 {attempt}/{PUBLISH_MAX_RETRY} 실패 [{last_fail_code}] :", repr(e))
                _progress(f"발행 재시도 {attempt}/{PUBLISH_MAX_RETRY} 실패: {last_fail_code}")
                if attempt < PUBLISH_MAX_RETRY:
                    time.sleep(0.8 * attempt)
        if not success:
            stats.update(
                {
                    "status": "publish_fail",
                    "fail_code": last_fail_code,
                    "error": repr(last_exc),
                    "screenshot": last_shot,
                }
            )
            _append_stats_row(stats)
            _save_outcome()
            return dict(stats)
    else:
        stats["status"] = "draft_only"
        _append_stats_row(stats)
        _save_outcome()
        print("✅ 이번 사이클 완료 (draft_only)")
        return dict(stats)

    stats["status"] = "success"
    _append_stats_row(stats)
    _save_outcome()
    print("✅ 이번 사이클 완료")
    _progress("발행 완료 ✅")
    return dict(stats)
