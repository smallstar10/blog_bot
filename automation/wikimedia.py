import datetime as dt
import html
import json
import os
import re
import urllib.parse
import urllib.request

from automation.config import AppConfig

STOPWORDS = {
    "도입",
    "기능",
    "사용자",
    "직접",
    "개별",
    "통제",
    "관련",
    "최신",
    "이슈",
    "핵심",
    "정리",
}

ALIASES = {
    "파이어폭스": "firefox",
    "모질라": "mozilla",
    "크롬": "chrome browser",
    "브라우저": "web browser",
    "인공지능": "artificial intelligence",
    "챗지피티": "chatgpt",
    "chatgpt": "chatgpt",
    "오픈ai": "openai",
    "테슬라": "tesla",
    "엔비디아": "nvidia",
    "비트코인": "bitcoin",
}


def _clean(value):
    if not value:
        return ""
    txt = re.sub(r"<[^>]+>", "", str(value))
    return html.unescape(txt).strip()


def _file_ext(url):
    u = (url or "").lower()
    for ext in (".png", ".jpg", ".jpeg", ".webp", ".gif"):
        if ext in u:
            return ".jpg" if ext == ".jpeg" else ext
    return ".jpg"


def _wiki_search(query, limit=8):
    params = {
        "action": "query",
        "format": "json",
        "generator": "search",
        "gsrsearch": query,
        "gsrnamespace": "6",
        "gsrlimit": str(limit),
        "prop": "imageinfo|info",
        "iiprop": "url|extmetadata",
        "iiurlwidth": "1400",
        "iiurlheight": "1400",
        "inprop": "url",
    }
    url = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "blog-bot/1.0 (image fetch)"},
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return list(((data.get("query") or {}).get("pages") or {}).values())

def _topic_keywords(topic: str):
    text = (topic or "").lower()
    text = re.sub(r"[\"'“”‘’\(\)\[\]\{\}\.,!?…:;]", " ", text)
    tokens = [t.strip() for t in re.split(r"\s+", text) if t.strip()]
    out = []
    for t in tokens:
        if len(t) < 2:
            continue
        if t in STOPWORDS:
            continue
        out.append(t)
    return out

def _build_queries(topic: str):
    keys = _topic_keywords(topic)
    queries = []

    if topic:
        queries.append(topic)

    for k in keys[:6]:
        if k in ALIASES:
            queries.append(ALIASES[k])
        queries.append(k)

    # 브라우저/AI/IT 키워드가 없으면 일반 IT 문맥 보강
    joined = " ".join(keys)
    if not any(x in joined for x in ["browser", "브라우저", "ai", "인공지능", "software", "소프트웨어"]):
        queries.append(f"{topic} technology")

    # 중복 제거
    dedup = []
    seen = set()
    for q in queries:
        qq = q.strip()
        if not qq or qq in seen:
            continue
        seen.add(qq)
        dedup.append(qq)

    return dedup[:10] or ["technology"]


def _download(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}, method="GET")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read()


def fetch_wikimedia_images(cfg: AppConfig, topic: str, limit: int):
    if not cfg.use_wikimedia_images:
        return []

    os.makedirs(cfg.wikimedia_image_dir, exist_ok=True)
    queries = _build_queries(topic)
    rows = []
    seen = set()

    for q in queries:
        try:
            pages = _wiki_search(q, limit=10)
        except Exception:
            continue
        for p in pages:
            title = p.get("title", "")
            if not title or title in seen:
                continue
            seen.add(title)
            ii = (p.get("imageinfo") or [{}])[0]
            # 원본 대신 썸네일 우선 사용(블로그 업로드 용량 초과 방지)
            image_url = ii.get("thumburl") or ii.get("url")
            if not image_url:
                continue
            meta = ii.get("extmetadata") or {}
            license_name = _clean((meta.get("LicenseShortName") or {}).get("value")) or "Unknown"
            page_url = p.get("fullurl") or ii.get("descriptionurl") or ""
            caption = f"출처: Wikimedia Commons | 라이선스: {license_name} | 원문: {page_url}"
            rows.append(
                {
                    "title": title,
                    "image_url": image_url,
                    "source_url": page_url,
                    "caption": caption,
                }
            )
            if len(rows) >= limit:
                break
        if len(rows) >= limit:
            break

    saved = []
    tag = dt.date.today().strftime("%Y%m%d")
    for i, row in enumerate(rows, start=1):
        try:
            raw = _download(row["image_url"])
        except Exception:
            continue
        ext = _file_ext(row["image_url"])
        out = os.path.join(cfg.wikimedia_image_dir, f"{tag}_wiki_{i}{ext}")
        try:
            with open(out, "wb") as f:
                f.write(raw)
        except Exception:
            continue
        saved.append(
            {
                "path": out,
                "image_url": row.get("image_url", ""),
                "source_url": row.get("source_url", ""),
                "caption": row["caption"],
            }
        )
    return saved
