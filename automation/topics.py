import datetime as dt
import email.utils
import json
import os
import random
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter

from automation.config import AppConfig
from automation.perf_loop import get_domain_weights


# 운영 경로에서는 실시간 전용을 사용하고, 이 풀은 디버그/강제 fallback용으로만 유지
TOPIC_POOL = [
    "생활비를 줄이는 현실적인 습관",
    "직장인 수면 루틴 개선 포인트",
    "가계 재무 관리 점검 체크리스트",
    "운동 지속을 위한 주간 루틴",
]

DOMAIN_ORDER = ["생활", "경제", "건강", "커리어", "여행", "문화", "테크", "스포츠"]

DOMAIN_KEYWORDS = {
    "생활": ["생활", "물가", "집밥", "요리", "가전", "청소", "육아", "집안", "소비", "절약"],
    "경제": ["경제", "금리", "환율", "증시", "주식", "부동산", "물가", "예산", "세금", "투자"],
    "건강": ["건강", "다이어트", "수면", "운동", "영양", "병원", "질환", "면역", "정신건강"],
    "커리어": ["채용", "이직", "면접", "연봉", "커리어", "직장", "업무", "생산성", "자격증", "학습"],
    "여행": ["여행", "항공", "숙소", "호텔", "관광", "휴가", "비자", "국내여행", "해외여행"],
    "문화": ["영화", "드라마", "공연", "전시", "음악", "책", "문화", "OTT", "개봉", "콘서트"],
    "테크": ["AI", "인공지능", "반도체", "스마트폰", "앱", "보안", "클라우드", "IT", "테크", "플랫폼"],
    "스포츠": ["축구", "야구", "농구", "배구", "골프", "리그", "경기", "선수", "스포츠", "올림픽"],
}

GOOGLE_NEWS_QUERY_BY_DOMAIN = {
    "생활": "생활 OR 소비 OR 물가",
    "경제": "경제 OR 금리 OR 환율 OR 주식",
    "건강": "건강 OR 수면 OR 운동 OR 영양",
    "커리어": "채용 OR 이직 OR 커리어 OR 연봉",
    "여행": "여행 OR 항공 OR 숙소 OR 관광",
    "문화": "영화 OR 드라마 OR 공연 OR 전시",
    "테크": "AI OR IT OR 반도체 OR 플랫폼",
    "스포츠": "스포츠 OR 축구 OR 야구 OR 농구",
}

PERSON_RISK_KEYWORDS = [
    "열애",
    "결별",
    "사망",
    "논란",
    "폭로",
    "불륜",
    "혐의",
    "체포",
    "고소",
    "실형",
    "루머",
]

CLICKBAIT_KEYWORDS = ["충격", "경악", "실화", "난리", "대박", "폭망", "역대급", "XX", "헉"]

SEARCH_INTENT_KEYWORDS = ["이유", "정리", "전망", "방법", "가이드", "비교", "체크", "핵심", "포인트"]
GENERIC_TOPIC_WORDS = [
    "다이어트",
    "운동",
    "건강",
    "경제",
    "재테크",
    "여행",
    "공부",
    "취업",
    "자기계발",
]


def _http_get(url: str, timeout_sec=12):
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0",
            "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.6",
        },
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def _strip_media_suffix(title: str):
    t = (title or "").strip()
    t = re.sub(r"\s*-\s*[^-]{1,30}$", "", t)
    t = re.sub(r"\s*\|\s*[^|]{1,30}$", "", t)
    t = re.sub(r"\s+", " ", t).strip(" -|")
    return t


def _normalize_text(text: str):
    t = (text or "").lower()
    t = re.sub(r"[^0-9a-z가-힣\s]", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def _tokenize(text: str):
    norm = _normalize_text(text)
    return [x for x in norm.split(" ") if len(x) >= 2]


def _char_ngrams(text: str, n=3):
    s = _normalize_text(text).replace(" ", "")
    if len(s) < n:
        return {s} if s else set()
    return {s[i : i + n] for i in range(len(s) - n + 1)}


def _similarity(a: str, b: str):
    ta, tb = set(_tokenize(a)), set(_tokenize(b))
    j_tok = len(ta & tb) / max(1, len(ta | tb))
    ga, gb = _char_ngrams(a), _char_ngrams(b)
    j_chr = len(ga & gb) / max(1, len(ga | gb))
    return max(j_tok, j_chr)


def _headline_to_topic(headline: str):
    t = _strip_media_suffix(headline)
    t = re.sub(r"\[[^\]]+\]", "", t)
    t = re.sub(r"\([^\)]*사진[^\)]*\)", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def _is_korean_heavy(text: str):
    t = text or ""
    ko = len(re.findall(r"[가-힣]", t))
    en = len(re.findall(r"[A-Za-z]", t))
    return ko >= max(3, en)


def classify_domain(title: str):
    t = (title or "").lower()
    hits = {}
    for d, keywords in DOMAIN_KEYWORDS.items():
        hits[d] = sum(1 for k in keywords if k.lower() in t)
    best_domain = max(hits, key=hits.get)
    return best_domain if hits[best_domain] > 0 else "misc"


def _is_medium_risk_topic(topic: str):
    t = (topic or "").strip()
    if not t:
        return True
    if len(t) < 8:
        return True
    if " " not in t and len(t) <= 6:
        return True
    if any(k in t for k in PERSON_RISK_KEYWORDS):
        return True
    return False


def _is_too_generic_topic(topic: str):
    t = (topic or "").strip()
    if not t:
        return True
    tokens = _tokenize(t)
    if len(tokens) <= 1 and any(g in t for g in GENERIC_TOPIC_WORDS):
        return True
    if len(tokens) <= 2 and any(g == t for g in GENERIC_TOPIC_WORDS):
        return True
    return False


def _search_intent_score(title: str):
    t = title or ""
    return sum(1 for k in SEARCH_INTENT_KEYWORDS if k in t)


def _parse_pub_date(value: str):
    if not value:
        return None
    try:
        d = email.utils.parsedate_to_datetime(value)
        if d.tzinfo is None:
            d = d.replace(tzinfo=dt.timezone.utc)
        return d.astimezone(dt.timezone.utc)
    except Exception:
        return None


def _normalize_item(title: str, source: str, url: str = "", published_at=None):
    topic = _headline_to_topic(title)
    domain = classify_domain(topic)
    lang = "ko" if _is_korean_heavy(topic) else "mixed"
    if isinstance(published_at, str):
        parsed = _parse_pub_date(published_at)
        published_iso = parsed.isoformat() if parsed else ""
    elif isinstance(published_at, dt.datetime):
        published_iso = published_at.astimezone(dt.timezone.utc).isoformat()
    else:
        published_iso = ""
    return {
        "title": topic,
        "source": source,
        "domain": domain,
        "lang": lang,
        "published_at": published_iso,
        "url": url or "",
    }


def fetch_google_trends(limit=20):
    url = "https://trends.google.com/trending/rss?geo=KR"
    xml_text = _http_get(url, timeout_sec=15)
    root = ET.fromstring(xml_text)
    items = root.findall(".//item")
    out = []
    now = dt.datetime.now(dt.timezone.utc)
    for item in items[:limit]:
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        if not title:
            continue
        out.append(_normalize_item(title, source="google_trends", url=link, published_at=now))
    return out


def fetch_google_news_rss(query_by_domain, limit_per_domain=8):
    out = []
    for domain, query in query_by_domain.items():
        encoded = urllib.parse.quote(query)
        url = f"https://news.google.com/rss/search?q={encoded}&hl=ko&gl=KR&ceid=KR:ko"
        try:
            xml_text = _http_get(url, timeout_sec=15)
            root = ET.fromstring(xml_text)
            items = root.findall(".//item")
            for item in items[:limit_per_domain]:
                title = (item.findtext("title") or "").strip()
                link = (item.findtext("link") or "").strip()
                pub_date = (item.findtext("pubDate") or "").strip()
                if not title:
                    continue
                norm = _normalize_item(title, source="google_news", url=link, published_at=pub_date)
                if norm["domain"] == "misc":
                    norm["domain"] = domain
                out.append(norm)
        except Exception:
            continue
    return out


def fetch_naver_ranking_news(limit=40):
    # 비공식 HTML 파싱: 구조 변경 가능성이 있어 실패 허용
    urls = [
        "https://news.naver.com/main/ranking/popularDay.naver",
        "https://news.naver.com/main/ranking/popularMemo.naver",
    ]
    out = []
    seen = set()
    for url in urls:
        try:
            html = _http_get(url, timeout_sec=15)
        except Exception:
            continue

        found = []
        # 1) title attribute가 있는 경우
        for m in re.finditer(r'<a[^>]+href="([^"]+)"[^>]+title="([^"]+)"', html):
            found.append((m.group(1), m.group(2)))
        # 2) inner text만 있는 경우
        for m in re.finditer(r'<a[^>]+href="([^"]+)"[^>]*>([^<]{8,200})</a>', html):
            found.append((m.group(1), m.group(2)))

        for link, title in found:
            if not title:
                continue
            key = _normalize_text(title)
            if key in seen:
                continue
            seen.add(key)
            full_url = link if link.startswith("http") else urllib.parse.urljoin("https://news.naver.com", link)
            out.append(_normalize_item(title, source="naver_ranking", url=full_url, published_at=dt.datetime.now(dt.timezone.utc)))
            if len(out) >= limit:
                break
        if len(out) >= limit:
            break
    return out


def _read_history(path: str):
    if not os.path.exists(path):
        return []
    rows = []
    try:
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    rows.append(json.loads(line))
                except Exception:
                    continue
    except Exception:
        return []
    return rows


def _append_history(path: str, topic: str, domain: str = ""):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    row = {
        "datetime": dt.datetime.now().isoformat(timespec="seconds"),
        "topic": topic,
        "domain": domain,
    }
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def _recency_score(item):
    pub = item.get("published_at") or ""
    if not pub:
        return 0.4
    try:
        p = dt.datetime.fromisoformat(pub.replace("Z", "+00:00"))
        if p.tzinfo is None:
            p = p.replace(tzinfo=dt.timezone.utc)
        hours = (dt.datetime.now(dt.timezone.utc) - p.astimezone(dt.timezone.utc)).total_seconds() / 3600.0
        if hours <= 6:
            return 1.0
        if hours <= 24:
            return 0.8
        if hours <= 48:
            return 0.6
        return 0.3
    except Exception:
        return 0.4


def _score_candidates(candidates):
    by_key = {}
    for c in candidates:
        key = _normalize_text(c.get("title", ""))
        if not key:
            continue
        by_key.setdefault(key, []).append(c)

    scored = []
    for key, items in by_key.items():
        base = items[0].copy()
        source_count = len({x.get("source", "") for x in items})
        base["source_mix"] = sorted({x.get("source", "") for x in items})

        score = 0.0
        score += _recency_score(base) * 2.0
        score += min(1.0, source_count / 3.0) * 1.3
        score += min(2.0, _search_intent_score(base.get("title", "")) * 0.4)

        title = base.get("title", "")
        if any(k in title for k in CLICKBAIT_KEYWORDS):
            score -= 1.0
        if _is_medium_risk_topic(title):
            score -= 1.2
        if not _is_korean_heavy(title):
            score -= 0.8

        base["score"] = round(score, 4)
        scored.append(base)
    return scored


def _parse_domains(cfg: AppConfig):
    raw = [x.strip() for x in (cfg.topic_domains or "").split(",") if x.strip()]
    valid = [x for x in raw if x in DOMAIN_ORDER]
    return valid or DOMAIN_ORDER[:]


def _recent_domain_counts(history_rows, window):
    recent = history_rows[-window:]
    cnt = Counter()
    for r in recent:
        topic = r.get("topic", "")
        domain = r.get("domain") or classify_domain(topic)
        if domain in DOMAIN_ORDER:
            cnt[domain] += 1
    return cnt


def _select_balanced_candidate(candidates, history_rows, cfg: AppConfig):
    domain_cnt = _recent_domain_counts(history_rows, cfg.topic_dedup_window)
    domain_perf_weights = get_domain_weights(cfg)
    buckets = {}
    for c in candidates:
        d = c.get("domain", "misc")
        if d == "misc":
            continue
        buckets.setdefault(d, []).append(c)

    if not buckets:
        return None

    # 최근에 적게 나온 도메인 가중치↑
    weighted_domains = []
    for d in buckets.keys():
        w = 1.0 / (1 + domain_cnt.get(d, 0))
        w *= max(0.5, domain_perf_weights.get(d, 1.0))
        weighted_domains.append((d, w))

    domains, weights = zip(*weighted_domains)
    chosen_domain = random.choices(domains, weights=weights, k=1)[0]
    bucket = sorted(buckets[chosen_domain], key=lambda x: x.get("score", 0.0), reverse=True)

    # 완전 랜덤 대신 상위 점수 우선 + 약한 랜덤성
    top_k = bucket[: min(5, len(bucket))]
    pick = random.choices(top_k, weights=[max(0.1, x.get("score", 0.1)) for x in top_k], k=1)[0]
    return pick


def _is_near_duplicate(topic: str, recent_topics, threshold: float):
    t = topic or ""
    if not t:
        return True
    for h in recent_topics:
        if not h:
            continue
        if _normalize_text(t) == _normalize_text(h):
            return True
        if _similarity(t, h) >= threshold:
            return True
    return False


def _is_archive_duplicate(topic: str, history_topics, threshold: float):
    t = topic or ""
    if not t:
        return True
    norm_t = _normalize_text(t)
    for h in history_topics:
        if not h:
            continue
        norm_h = _normalize_text(h)
        if norm_t == norm_h:
            return True
        if _similarity(t, h) >= threshold:
            return True
    return False


def _collect_realtime_items(cfg: AppConfig):
    items = []
    errors = []

    if cfg.topic_source_google_trends:
        try:
            items.extend(fetch_google_trends(limit=24))
        except Exception as e:
            errors.append(f"google_trends:{e}")

    if cfg.topic_source_google_news:
        try:
            items.extend(fetch_google_news_rss(GOOGLE_NEWS_QUERY_BY_DOMAIN, limit_per_domain=10))
        except Exception as e:
            errors.append(f"google_news:{e}")

    if cfg.topic_source_naver_ranking:
        try:
            items.extend(fetch_naver_ranking_news(limit=50))
        except Exception as e:
            errors.append(f"naver_ranking:{e}")

    return items, errors


def build_daily_topic_context(cfg: AppConfig):
    allowed_domains = set(_parse_domains(cfg))
    history = _read_history(cfg.topic_history_path)
    recent_rows = history[-cfg.topic_dedup_window :]
    recent_topics = [r.get("topic", "") for r in recent_rows if r.get("topic")]
    all_topics = [r.get("topic", "") for r in history if r.get("topic")]

    rejection_stats = {
        "misc_domain": 0,
        "risk_filtered": 0,
        "non_korean": 0,
        "duplicate": 0,
        "low_score": 0,
        "too_generic": 0,
    }

    source_errors = []
    all_items = []
    for attempt in range(1, cfg.topic_fetch_retry + 1):
        items, errors = _collect_realtime_items(cfg)
        all_items = items
        source_errors = errors
        if items:
            break
        if attempt < cfg.topic_fetch_retry:
            time.sleep(cfg.topic_fetch_backoff_sec)

    if not all_items:
        if cfg.topic_realtime_only:
            raise RuntimeError(f"실시간 주제 수집 실패: {source_errors}")
        # 실시간 전용 해제 시에만 디버그 fallback 허용
        topic = random.choice(TOPIC_POOL)
        _append_history(cfg.topic_history_path, topic, domain=classify_domain(topic))
        return {
            "topic": topic,
            "candidates_count": 0,
            "selected_domain": classify_domain(topic),
            "source_mix": ["fallback_pool"],
            "rejection_stats": rejection_stats,
            "headlines": [],
            "trend_headlines": [],
        }

    scored = _score_candidates(all_items)

    filtered = []
    for c in scored:
        title = c.get("title", "")
        if c.get("domain") not in allowed_domains:
            rejection_stats["misc_domain"] += 1
            continue
        if _is_medium_risk_topic(title):
            rejection_stats["risk_filtered"] += 1
            continue
        if _is_too_generic_topic(title):
            rejection_stats["too_generic"] += 1
            continue
        if c.get("lang") == "mixed" and not _is_korean_heavy(title):
            rejection_stats["non_korean"] += 1
            continue
        if _is_near_duplicate(title, recent_topics, cfg.topic_similarity_threshold):
            rejection_stats["duplicate"] += 1
            continue
        if cfg.topic_dedup_full_history and _is_archive_duplicate(
            title,
            all_topics,
            cfg.topic_similarity_threshold_archive,
        ):
            rejection_stats["duplicate"] += 1
            continue
        if c.get("score", 0.0) < 0.2:
            rejection_stats["low_score"] += 1
            continue
        filtered.append(c)

    if not filtered:
        raise RuntimeError(
            "주제 후보가 모두 필터링됨"
            f" | rejection={rejection_stats}"
            f" | source_errors={source_errors}"
        )

    chosen = _select_balanced_candidate(filtered, history, cfg)
    if not chosen:
        raise RuntimeError("균형 선택 실패: 유효 도메인 후보 없음")

    topic = chosen.get("title", "").strip()
    domain = chosen.get("domain", "misc")
    _append_history(cfg.topic_history_path, topic, domain=domain)

    # 기존 코드 호환을 위해 headlines/trend_headlines도 유지
    headlines = [x.get("title", "") for x in filtered[:12]]
    trend_headlines = [x.get("title", "") for x in all_items if x.get("source") == "google_trends"][:12]

    source_mix = sorted({x.get("source", "") for x in filtered})
    benchmark_urls = [x.get("url", "") for x in filtered if x.get("url", "")][:8]
    return {
        "topic": topic,
        "candidates_count": len(filtered),
        "selected_domain": domain,
        "source_mix": source_mix,
        "benchmark_urls": benchmark_urls,
        "rejection_stats": rejection_stats,
        "headlines": headlines,
        "trend_headlines": trend_headlines,
    }
