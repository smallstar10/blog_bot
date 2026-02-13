import datetime as dt
import json
import os
import random
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

from automation.config import AppConfig


TOPIC_POOL = [
    "이번 주 장바구니 물가가 바뀐 진짜 이유",
    "수면의 질을 높이는 생활 루틴, 무엇부터 바꿔야 할까",
    "전세·월세 시장 변화가 체감되는 순간들",
    "초보 투자자가 요즘 시장에서 꼭 보는 지표",
    "직장인 생산성을 올리는 도구 선택 기준",
    "중소사업자에게 실제로 필요한 디지털 전환 포인트",
    "기후와 에너지 이슈가 가계비에 미치는 영향",
    "AI 기능 확산이 일상 서비스 경험을 바꾸는 방식",
    "소비자 입장에서 보는 플랫폼 정책 변화",
    "라즈베리 파이와 SBC 시장 수급 이슈 정리",
]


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
                rows.append(json.loads(line))
    except Exception:
        return []
    return rows


def _append_history(path: str, topic: str):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    row = {"datetime": dt.datetime.now().isoformat(timespec="seconds"), "topic": topic}
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def _headline_to_topic(headline: str):
    t = (headline or "").strip()
    # "제목 - 매체명" 꼬리 제거
    t = re.sub(r"\s*-\s*[^-]{1,30}$", "", t)
    # 불필요 부호 정리
    t = re.sub(r"\s+", " ", t).strip(" -|")
    return t

def _is_risky_person_topic(topic: str):
    t = (topic or "").strip()
    if not t:
        return True
    # 단일 짧은 토큰(예: 인명/닉네임) 회피
    if " " not in t and len(t) <= 6:
        return True
    # 인물성 기사 키워드 회피
    person_like = ["배우", "가수", "감독", "선수", "유튜버", "인플루언서", "사망", "결혼", "열애"]
    if any(k in t for k in person_like):
        return True
    return False


def pick_trend_topic(cfg: AppConfig, headlines=None):
    history = _read_history(cfg.topic_history_path)
    recent = {r.get("topic") for r in history[-10:]}

    headline_topics = []
    for h in headlines or []:
        t = _headline_to_topic(h)
        if t and t not in headline_topics:
            headline_topics.append(t)

    fresh_headline_topics = [t for t in headline_topics if t not in recent and not _is_risky_person_topic(t)]
    if fresh_headline_topics:
        topic = random.choice(fresh_headline_topics[:7])
    else:
        candidates = [t for t in TOPIC_POOL if t not in recent and not _is_risky_person_topic(t)] or TOPIC_POOL[:]
        topic = random.choice(candidates)

    _append_history(cfg.topic_history_path, topic)
    return topic


def fetch_news_headlines(query: str, limit=5):
    encoded = urllib.parse.quote(query)
    url = f"https://news.google.com/rss/search?q={encoded}&hl=ko&gl=KR&ceid=KR:ko"
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0"},
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=12) as resp:
        xml_text = resp.read().decode("utf-8", errors="ignore")

    root = ET.fromstring(xml_text)
    items = root.findall(".//item")
    headlines = []
    for item in items[:limit]:
        title = (item.findtext("title") or "").strip()
        if title:
            headlines.append(title)
    return headlines

def fetch_google_trends_headlines(limit=10):
    # Google Trends daily trending RSS (KR)
    url = "https://trends.google.com/trending/rss?geo=KR"
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0"},
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=12) as resp:
        xml_text = resp.read().decode("utf-8", errors="ignore")

    root = ET.fromstring(xml_text)
    items = root.findall(".//item")
    out = []
    for item in items[:limit]:
        t = (item.findtext("title") or "").strip()
        if t:
            out.append(t)
    return out


def build_daily_topic_context(cfg: AppConfig):
    headlines = []
    trend_headlines = []
    if cfg.use_news_topics:
        try:
            headlines = fetch_news_headlines(cfg.news_query, limit=12)
        except Exception as e:
            print("⚠️ 뉴스 수집 실패:", repr(e))
        try:
            trend_headlines = fetch_google_trends_headlines(limit=12)
        except Exception as e:
            print("⚠️ 트렌드 수집 실패:", repr(e))

    seed = trend_headlines + headlines
    topic = pick_trend_topic(cfg, headlines=seed)
    return {
        "topic": topic,
        "headlines": headlines,
        "trend_headlines": trend_headlines,
    }
