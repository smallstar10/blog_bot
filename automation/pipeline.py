import time
import os
import random

from automation.browser import (
    attach,
    click_final_publish_human,
    close_popup,
    fill_title_body,
    keep_only_one_tab,
    open_publish_layer,
    switch_to_mainframe,
    switch_to_publish_context,
    wait_editor_ready,
)
from automation.config import AppConfig
from automation.content import generate_post_with_gemma
from automation.image_gen import generate_images_for_topic
from automation.openverse import fetch_openverse_images
from automation.topics import build_daily_topic_context
from automation.web_images import fetch_web_images_with_sources
from automation.wikimedia import fetch_wikimedia_images


def build_post_content(cfg: AppConfig, topic_context):
    if not cfg.use_gemma:
        raise RuntimeError("USE_GEMMA=false 상태에서는 실행하지 않음")
    title_text, body_text = generate_post_with_gemma(cfg, topic_context=topic_context)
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


def run_blog_pipeline(cfg: AppConfig):
    driver = attach(cfg)
    keep_only_one_tab(driver)

    try:
        driver.set_window_size(cfg.browser_width, cfg.browser_height)
    except Exception:
        pass

    driver.get(f"https://blog.naver.com/{cfg.naver_id}?Redirect=Write")
    switch_to_mainframe(driver)
    wait_editor_ready(driver)
    close_popup(driver)

    topic_context = build_daily_topic_context(cfg)
    print("🔥 오늘 주제:", topic_context.get("topic", ""))
    if topic_context.get("trend_headlines"):
        print("📈 트렌드 반영 수:", len(topic_context["trend_headlines"]))
    if topic_context.get("headlines"):
        print("🗞️ 최신 이슈 반영 수:", len(topic_context["headlines"]))

    try:
        title_text, body_text = build_post_content(cfg, topic_context)
    except Exception as e:
        print("❌ Gemma 생성 실패로 작업 중단:", repr(e))
        driver.save_screenshot("FAIL_gemma_generation.png")
        return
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

    print("📝 이번 글:", title_text)
    print("🖼️ 이미지 개수:", len(image_items))
    fill_title_body(
        driver,
        title_text,
        body_text,
        image_paths=image_items,
        insert_every=cfg.image_insert_every_paragraphs,
    )

    ok = open_publish_layer(driver)
    driver.save_screenshot("AFTER_open_publish_layer.png")
    if ok:
        print("✅ 발행 레이어 열린 것으로 보임 (AFTER_open_publish_layer.png)")
    else:
        print("⚠️ 레이어 감지는 확실치 않음. 스샷(AFTER_open_publish_layer.png / WARN_publish_layer_uncertain.png) 확인")

    if cfg.do_final_publish:
        try:
            switch_to_publish_context(driver)
            click_final_publish_human(driver)
            driver.save_screenshot("AFTER_final_publish_click.png")
            print("✅ 최종 발행(hover->click) 시도 완료")
        except Exception as e:
            driver.save_screenshot("FAIL_final_publish.png")
            print("❌ 최종 발행 실패:", repr(e))

    print("✅ 이번 사이클 완료")
