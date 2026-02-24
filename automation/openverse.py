import datetime as dt
import json
import os
import re
import urllib.parse
import urllib.request

from automation.config import AppConfig


def _clean_query(topic: str):
    q = re.sub(r"[\"'“”‘’\[\]\(\)\{\}]", " ", topic or "")
    q = re.sub(r"\s+", " ", q).strip()
    return q or "news"


def _search_openverse(query: str, page_size=10):
    params = {
        "q": query,
        "page_size": str(page_size),
        "license_type": "commercial,modification",
    }
    url = "https://api.openverse.org/v1/images/?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "blog-bot/1.0 (openverse fetch)"},
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _download(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}, method="GET")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read()


def _ext(url: str):
    u = (url or "").lower()
    for e in (".png", ".jpg", ".jpeg", ".webp", ".gif"):
        if e in u:
            return ".jpg" if e == ".jpeg" else e
    return ".jpg"


def fetch_openverse_images(cfg: AppConfig, topic: str, limit: int):
    if not cfg.use_openverse_images:
        return []

    os.makedirs(cfg.openverse_image_dir, exist_ok=True)
    q = _clean_query(topic)
    try:
        data = _search_openverse(q, page_size=max(8, limit * 3))
    except Exception:
        return []

    results = data.get("results") or []
    out_items = []
    date_tag = dt.date.today().strftime("%Y%m%d")

    for i, r in enumerate(results, start=1):
        if len(out_items) >= limit:
            break
        image_url = r.get("thumbnail") or r.get("url")
        if not image_url:
            continue
        try:
            raw = _download(image_url)
        except Exception:
            continue
        path = os.path.join(cfg.openverse_image_dir, f"{date_tag}_openverse_{i}{_ext(image_url)}")
        try:
            with open(path, "wb") as f:
                f.write(raw)
        except Exception:
            continue

        source = r.get("foreign_landing_url") or r.get("url") or ""
        creator = r.get("creator") or "Unknown"
        license_name = r.get("license") or "Unknown"
        caption = f"출처: Openverse | 제작자: {creator} | 라이선스: {license_name} | 원문: {source}"
        out_items.append(
            {
                "path": path,
                "image_url": image_url,
                "source_url": source,
                "caption": caption,
            }
        )

    return out_items
