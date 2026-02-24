import datetime as dt
import json
import os
import re
import urllib.parse
import urllib.request

from automation.config import AppConfig


def _ddg_links(query: str, limit=15):
    url = "https://duckduckgo.com/html/?q=" + urllib.parse.quote(query)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}, method="GET")
    with urllib.request.urlopen(req, timeout=15) as resp:
        html = resp.read().decode("utf-8", errors="ignore")

    links = []
    for m in re.finditer(r'href="(/l/\?uddg=[^"]+)"', html):
        raw = m.group(1)
        full = "https://duckduckgo.com" + raw
        qs = urllib.parse.urlparse(full).query
        params = urllib.parse.parse_qs(qs)
        target = urllib.parse.unquote(params.get("uddg", [""])[0])
        if target.startswith("http") and target not in links:
            links.append(target)
        if len(links) >= limit:
            break
    return links


def _wiki_summary_image(topic: str):
    # Wikipedia summary API에서 대표 이미지 추출 (키 불필요)
    title = (topic or "").strip().replace(" ", "_")
    if not title:
        return ""
    url = "https://ko.wikipedia.org/api/rest_v1/page/summary/" + urllib.parse.quote(title)
    req = urllib.request.Request(url, headers={"User-Agent": "blog-bot/1.0"}, method="GET")
    with urllib.request.urlopen(req, timeout=12) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    thumb = data.get("thumbnail") or {}
    return thumb.get("source", "")


def _extract_og_image(page_url: str):
    req = urllib.request.Request(page_url, headers={"User-Agent": "Mozilla/5.0"}, method="GET")
    with urllib.request.urlopen(req, timeout=15) as resp:
        html = resp.read().decode("utf-8", errors="ignore")
    m = re.search(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']', html, re.I)
    if not m:
        return ""
    return m.group(1).strip()


def _download(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}, method="GET")
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read()


def _ext(url: str):
    u = (url or "").lower()
    for e in (".png", ".jpg", ".jpeg", ".webp", ".gif"):
        if e in u:
            return ".jpg" if e == ".jpeg" else e
    return ".jpg"


def fetch_web_images_with_sources(cfg: AppConfig, topic: str, limit: int):
    if not cfg.use_web_image_fallback:
        return []
    os.makedirs(cfg.web_image_dir, exist_ok=True)

    query = topic or "latest trend"
    # 0순위: 위키 대표 이미지 먼저 시도
    out = []
    try:
        img = _wiki_summary_image(query)
        if img:
            raw = _download(img)
            tag = dt.date.today().strftime("%Y%m%d")
            path = os.path.join(cfg.web_image_dir, f"{tag}_wiki_summary{_ext(img)}")
            with open(path, "wb") as f:
                f.write(raw)
            out.append(
                {
                    "path": path,
                    "image_url": img,
                    "source_url": f"https://ko.wikipedia.org/wiki/{urllib.parse.quote(query.replace(' ', '_'))}",
                    "caption": f"출처: Wikipedia 요약 이미지 | 원문: https://ko.wikipedia.org/wiki/{urllib.parse.quote(query.replace(' ', '_'))}",
                }
            )
    except Exception:
        pass

    if len(out) >= limit:
        return out[:limit]

    pages = _ddg_links(query, limit=20)
    tag = dt.date.today().strftime("%Y%m%d")

    for i, page in enumerate(pages, start=1):
        if len(out) >= limit:
            break
        try:
            image_url = _extract_og_image(page)
            if not image_url or not image_url.startswith("http"):
                continue
            raw = _download(image_url)
        except Exception:
            continue

        path = os.path.join(cfg.web_image_dir, f"{tag}_web_{i}{_ext(image_url)}")
        try:
            with open(path, "wb") as f:
                f.write(raw)
        except Exception:
            continue

        caption = f"출처: 웹 검색(원문 링크) | 원문: {page} | 이미지: {image_url}"
        out.append(
            {
                "path": path,
                "image_url": image_url,
                "source_url": page,
                "caption": caption,
            }
        )

    return out
