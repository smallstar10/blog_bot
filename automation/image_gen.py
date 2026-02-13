import base64
import datetime as dt
import json
import os
import re
import urllib.error
import urllib.request

from automation.config import AppConfig


def _slugify(text: str):
    s = re.sub(r"\s+", "-", (text or "").strip().lower())
    s = re.sub(r"[^a-z0-9\-가-힣]", "", s)
    return s[:50] or "topic"


def _build_image_prompt(topic: str):
    return (
        f"주제: {topic}\n"
        "네이버 블로그 본문 삽입용 대표 이미지를 만들어줘.\n"
        "요구사항:\n"
        "- 텍스트/로고/워터마크 없음\n"
        "- 사실적인 사진 스타일\n"
        "- 깔끔하고 선명한 구도\n"
        "- 자극적이지만 과장 없는 분위기\n"
    )


def _download_image(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}, method="GET")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read()


def generate_images_for_topic(cfg: AppConfig, topic: str):
    if not cfg.use_ai_images:
        return []
    if cfg.ai_image_provider != "openai":
        print("⚠️ 지원하지 않는 AI 이미지 provider:", cfg.ai_image_provider)
        return []
    if not cfg.openai_api_key:
        print("⚠️ OPENAI_API_KEY가 없어 AI 이미지 생성을 건너뜀")
        return []

    os.makedirs(cfg.ai_image_dir, exist_ok=True)
    prompt = _build_image_prompt(topic)
    url = f"{cfg.openai_base_url}/images/generations"
    payload = {
        "model": cfg.ai_image_model,
        "prompt": prompt,
        "size": cfg.ai_image_size,
        "n": max(1, int(cfg.ai_image_count)),
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {cfg.openai_api_key}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        print("⚠️ AI 이미지 생성 HTTP 오류:", e.code)
        return []
    except Exception as e:
        print("⚠️ AI 이미지 생성 실패:", repr(e))
        return []

    images = data.get("data") or []
    if not images:
        print("⚠️ AI 이미지 응답에 data가 없음")
        return []

    saved = []
    today = dt.date.today().strftime("%Y%m%d")
    slug = _slugify(topic)
    for idx, item in enumerate(images, start=1):
        raw = None
        if item.get("b64_json"):
            try:
                raw = base64.b64decode(item["b64_json"])
            except Exception:
                raw = None
        elif item.get("url"):
            try:
                raw = _download_image(item["url"])
            except Exception:
                raw = None

        if not raw:
            continue

        out = os.path.join(cfg.ai_image_dir, f"{today}_{slug}_{idx}.png")
        try:
            with open(out, "wb") as f:
                f.write(raw)
            saved.append(out)
        except Exception:
            pass

    return saved

