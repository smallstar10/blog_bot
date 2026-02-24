from __future__ import annotations

import html
import importlib
import os
import re
import sys
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from automation.config import AppConfig
from automation.openverse import fetch_openverse_images
from automation.pipeline import _detect_language_mode_from_topic, build_post_content
from automation.style_benchmark import build_style_context
from automation.topics import build_daily_topic_context, classify_domain
from automation.web_images import fetch_web_images_with_sources
from automation.wikimedia import fetch_wikimedia_images


TISTORY_DRAFT_DIR = "/home/hyeonbin/blog_bot/data/tistory_drafts"


def _default_blog_url(cfg: AppConfig) -> str:
    blog_name = (cfg.tistory_daily_blog_name or "").strip()
    if not blog_name:
        return "https://tistory.com"
    return f"https://{blog_name}.tistory.com"


def _classify_tistory_publish_fail(exc: Exception) -> str:
    message = re.sub(r"\s+", " ", str(exc or "")).strip()
    if "하루에 새롭게 공개 발행할 수 있는 글은 최대 15개" in message or "최대 15개" in message:
        return "TISTORY_DAILY_PUBLIC_LIMIT"
    if "login session is invalid" in message:
        return "TISTORY_LOGIN_EXPIRED"
    if "publish verification failed: unexpected host" in message:
        return "INVALID_PUBLISH_URL"
    return "PUBLISH_FAILED"


def _is_valid_tistory_publish_url(url: str, cfg: AppConfig, visibility: str) -> bool:
    raw = str(url or "").strip()
    if not raw.startswith("http"):
        return True

    parsed = urlsplit(raw)
    host = (parsed.netloc or "").lower()
    path = (parsed.path or "").strip()
    expected_host = f"{(cfg.tistory_daily_blog_name or '').strip().lower()}.tistory.com"
    if expected_host and host and host != expected_host:
        return False

    mode = (visibility or "public").strip().lower()
    if mode == "public":
        if not path or path in {"/", "/manage/newpost", "/manage/posts"} or "/manage/" in path:
            return False
    else:
        if not path:
            return False
    return True


def _normalize_topic(topic: str) -> str:
    text = (topic or "").strip().lower()
    text = re.sub(r"\s+", " ", text)
    return text


def _same_topic(a: str, b: str) -> bool:
    return _normalize_topic(a) == _normalize_topic(b)


def _collect_tistory_image_urls(cfg: AppConfig, topic: str, limit: int) -> list[str]:
    max_count = max(0, int(limit or 0))
    if max_count <= 0:
        return []

    urls: list[str] = []
    seen: set[str] = set()

    def _add_items(items: list[dict]) -> None:
        for item in items:
            url = str(item.get("image_url") or "").strip()
            if not url.startswith("http"):
                continue
            if url in seen:
                continue
            seen.add(url)
            urls.append(url)
            if len(urls) >= max_count:
                break

    wiki = fetch_wikimedia_images(cfg, topic, limit=max_count)
    _add_items(wiki)
    if len(urls) < max_count:
        need = max_count - len(urls)
        openverse = fetch_openverse_images(cfg, topic, limit=need)
        _add_items(openverse)
    if len(urls) < max_count:
        need = max_count - len(urls)
        web = fetch_web_images_with_sources(cfg, topic, limit=need)
        _add_items(web)

    return urls[:max_count]


def _text_to_html(
    body_text: str,
    append_ai_disclosure: bool,
    image_urls: list[str] | None = None,
    image_insert_every: int = 2,
) -> str:
    paragraphs = []
    for chunk in re.split(r"\n\s*\n", (body_text or "").strip()):
        lines = [line.strip() for line in chunk.splitlines() if line.strip()]
        if not lines:
            continue
        paragraph = "<br>".join(html.escape(line) for line in lines)
        paragraphs.append(f"<p>{paragraph}</p>")

    blocks: list[str] = []
    if paragraphs:
        summary_src = []
        for p in paragraphs[:3]:
            text = re.sub(r"<[^>]+>", " ", p)
            text = re.sub(r"\s+", " ", text).strip()
            if not text:
                continue
            summary_src.append(text[:90] + ("..." if len(text) > 90 else ""))
        if summary_src:
            summary_items = "".join(
                f"<li style='margin:6px 0;'>{html.escape(x)}</li>"
                for x in summary_src
            )
            blocks.append(
                "<section style='margin:18px 0 24px 0;padding:16px 18px;"
                "background:linear-gradient(135deg,#f5f9ff,#eef7f0);"
                "border:1px solid #dbe7f6;border-radius:14px;'>"
                "<h2 style='margin:0 0 10px 0;font-size:1.12rem;color:#1e3a5f;'>한눈에 보기</h2>"
                f"<ul style='margin:0 0 0 18px;padding:0;line-height:1.75;color:#1f2937;'>{summary_items}</ul>"
                "</section>"
            )

    interval = max(1, int(image_insert_every or 1))
    images = [u for u in (image_urls or []) if isinstance(u, str) and u.startswith("http")]
    image_idx = 0

    for idx, para in enumerate(paragraphs, start=1):
        if idx == 1:
            lead = para.replace(
                "<p>",
                "<p style='font-size:1.08rem;line-height:1.95;color:#222f3f;margin:0 0 16px 0;'>",
                1,
            )
            blocks.append(lead)
        else:
            blocks.append(
                para.replace(
                    "<p>",
                    "<p style='line-height:1.9;color:#2f3640;margin:0 0 14px 0;'>",
                    1,
                )
            )

        if idx % 3 == 0 and idx < len(paragraphs):
            blocks.append(
                "<hr style='border:0;border-top:1px solid #e6ecf4;margin:16px 0 18px 0;'/>"
            )

        if image_idx < len(images) and (idx % interval == 0):
            img_url = html.escape(images[image_idx])
            image_idx += 1
            blocks.append(
                "<figure style='margin:14px 0 18px 0;padding:10px;background:#fafcff;"
                "border:1px solid #e7edf6;border-radius:12px;'>"
                f"<img src='{img_url}' alt='본문 이미지 {image_idx}' "
                "style='max-width:100%;height:auto;border-radius:10px;'/>"
                "<figcaption style='margin-top:8px;font-size:0.86rem;color:#5c6773;'>관련 참고 이미지</figcaption>"
                "</figure>"
            )

    while image_idx < len(images):
        img_url = html.escape(images[image_idx])
        image_idx += 1
        blocks.append(
            "<figure style='margin:14px 0 18px 0;padding:10px;background:#fafcff;"
            "border:1px solid #e7edf6;border-radius:12px;'>"
            f"<img src='{img_url}' alt='본문 이미지 {image_idx}' "
            "style='max-width:100%;height:auto;border-radius:10px;'/>"
            "<figcaption style='margin-top:8px;font-size:0.86rem;color:#5c6773;'>관련 참고 이미지</figcaption>"
            "</figure>"
        )

    if append_ai_disclosure:
        blocks.append(
            "<p style='margin-top:18px;color:#6b7280;font-size:0.9rem;'>"
            "<em>이 글은 AI 도구를 활용해 작성되었습니다.</em></p>"
        )

    body = "\n".join(blocks)
    return (
        "<div style='max-width:760px;margin:0 auto;padding:4px 2px;"
        "font-family:\"Pretendard\",\"Apple SD Gothic Neo\",sans-serif;'>"
        f"{body}</div>"
    )


def _resolve_publish_callable(cfg: AppConfig):
    root = Path(cfg.tistory_daily_publisher_root).expanduser().resolve()
    if not root.exists():
        raise RuntimeError(f"Tistory publisher root not found: {root}")
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))

    module = importlib.import_module("src.publishers.tistory_playwright")
    publish_fn = getattr(module, "publish_post", None)
    if not callable(publish_fn):
        raise RuntimeError("src.publishers.tistory_playwright.publish_post not found")
    return publish_fn


def _resolve_session_check_callable(cfg: AppConfig):
    root = Path(cfg.tistory_daily_publisher_root).expanduser().resolve()
    if not root.exists():
        raise RuntimeError(f"Tistory publisher root not found: {root}")
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))

    module = importlib.import_module("src.publishers.tistory_playwright")
    check_fn = getattr(module, "check_session", None)
    return check_fn if callable(check_fn) else None


@contextmanager
def _temporary_env(mapping: dict[str, str]):
    old = {}
    missing = []
    for key, value in mapping.items():
        if key in os.environ:
            old[key] = os.environ[key]
        else:
            missing.append(key)
        os.environ[key] = str(value)
    try:
        yield
    finally:
        for key in missing:
            os.environ.pop(key, None)
        for key, value in old.items():
            os.environ[key] = value


def run_tistory_pipeline(
    cfg: AppConfig,
    avoid_topic: str | None = None,
    forced_topic: str | None = None,
    progress_callback=None,
) -> dict:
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
        "url": _default_blog_url(cfg),
        "domain": "",
        "publish_attempts": 0,
        "fail_code": "",
        "error": "",
        "screenshot": "",
    }

    topic_context = None
    if forced_topic and forced_topic.strip():
        forced = forced_topic.strip()
        topic_context = {
            "topic": forced,
            "input_title": forced,
            "preserve_input_title": True,
            "selected_domain": classify_domain(forced),
            "language_mode": _detect_language_mode_from_topic(forced),
            "candidates_count": 1,
            "source_mix": ["telegram_manual"],
            "rejection_stats": {},
            "headlines": [],
            "trend_headlines": [],
        }
    else:
        _progress("티스토리 주제 수집 중...")
        try:
            topic_context = build_daily_topic_context(cfg)
        except Exception as exc:
            stats.update(
                {
                    "status": "topic_fail",
                    "fail_code": "TOPIC_COLLECTION_FAILED",
                    "error": repr(exc),
                }
            )
            return dict(stats)

        topic = topic_context.get("topic", "")
        if avoid_topic and cfg.tistory_daily_avoid_same_topic and _same_topic(topic, avoid_topic):
            topic = f"{topic} 핵심 가이드"
            topic_context["topic"] = topic
            topic_context["input_title"] = topic
            topic_context["preserve_input_title"] = True
            topic_context["selected_domain"] = classify_domain(topic)
            topic_context["language_mode"] = _detect_language_mode_from_topic(topic)

    stats["topic"] = topic_context.get("topic", "")
    stats["domain"] = topic_context.get("selected_domain", "")

    _progress("티스토리 본문 생성 중...")
    try:
        style_context = build_style_context(cfg, topic_context)
        title_text, body_text = build_post_content(cfg, topic_context, style_context=style_context)
    except Exception as exc:
        stats.update(
            {
                "status": "content_fail",
                "fail_code": "CONTENT_GENERATION_FAILED",
                "error": repr(exc),
            }
        )
        return dict(stats)

    image_urls: list[str] = []
    if cfg.use_images:
        _progress("티스토리 이미지 수집 중...")
        try:
            image_urls = _collect_tistory_image_urls(
                cfg,
                topic_context.get("topic", ""),
                limit=cfg.max_images_per_post,
            )
        except Exception:
            image_urls = []

    html_body = _text_to_html(
        body_text,
        append_ai_disclosure=cfg.append_ai_disclosure,
        image_urls=image_urls,
        image_insert_every=cfg.image_insert_every_paragraphs,
    )
    full_html = f"<h1>{html.escape(title_text)}</h1>\n{html_body}"

    stats["title"] = title_text

    if not cfg.do_final_publish:
        draft_dir = Path(TISTORY_DRAFT_DIR)
        draft_dir.mkdir(parents=True, exist_ok=True)
        draft_path = draft_dir / f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_tistory.html"
        draft_path.write_text(full_html, encoding="utf-8")
        stats.update(
            {
                "status": "draft_only",
                "url": str(draft_path),
            }
        )
        return dict(stats)

    _progress("티스토리 발행 중...")
    try:
        publish_fn = _resolve_publish_callable(cfg)
        check_fn = _resolve_session_check_callable(cfg)
        env_overrides = {
            "TISTORY_BLOG_NAME": cfg.tistory_daily_blog_name,
            "TISTORY_STORAGE_STATE_PATH": cfg.tistory_daily_storage_state_path,
            "TISTORY_CATEGORY_NAME": cfg.tistory_daily_category,
            "TISTORY_CATEGORY_REQUIRED": "true" if cfg.tistory_daily_category_required else "false",
            "TISTORY_VISIBILITY": cfg.tistory_daily_visibility,
            "TISTORY_HEADLESS": "true" if cfg.tistory_daily_headless else "false",
        }
        with _temporary_env(env_overrides):
            if check_fn is not None:
                session = check_fn(keepalive=True) or {}
                if not bool(session.get("ok")):
                    raise RuntimeError("login session is invalid. rerun scripts/tistory_login_init.py")
            publish_result = publish_fn(title_text, full_html) or {}
    except Exception as exc:
        stats.update(
            {
                "status": "publish_fail",
                "fail_code": _classify_tistory_publish_fail(exc),
                "error": repr(exc),
            }
        )
        return dict(stats)

    final_url = str(publish_result.get("url") or stats["url"])
    final_post_id = str(publish_result.get("post_id") or "")
    final_visibility = str(publish_result.get("visibility") or cfg.tistory_daily_visibility or "public")
    if not _is_valid_tistory_publish_url(final_url, cfg, final_visibility):
        stats.update(
            {
                "status": "publish_fail",
                "fail_code": "INVALID_PUBLISH_URL",
                "error": f"unexpected tistory publish url: {final_url}",
                "url": final_url,
                "post_id": final_post_id,
            }
        )
        return dict(stats)

    stats.update(
        {
            "status": "success",
            "url": final_url,
            "post_id": final_post_id,
        }
    )
    return dict(stats)
