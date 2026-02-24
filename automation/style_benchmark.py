import json
import os
import random
import re
import urllib.request

from automation.config import AppConfig
from automation.perf_loop import get_style_weights


STYLE_PRESETS = [
    {
        "name": "analysis_brief",
        "tone": "차분하고 분석적인 톤",
        "format": "문제 제기 -> 원인 -> 영향 -> 실천 포인트 -> 요약",
        "sentence": "짧은 문장 위주, 핵심 먼저",
    },
    {
        "name": "guide_step",
        "tone": "친절한 가이드 톤",
        "format": "상황 설명 -> 단계별 체크리스트 -> 실수 방지 팁 -> 결론",
        "sentence": "중간 길이 문장 + 행동 제안",
    },
    {
        "name": "trend_explainer",
        "tone": "트렌드 해설 톤",
        "format": "배경 -> 지금 왜 중요한지 -> 앞으로의 변수 -> 정리",
        "sentence": "핵심 키워드 반복 최소화, 문단 전환 명확",
    },
    {
        "name": "qa_style",
        "tone": "질문-답변형 톤",
        "format": "핵심 질문 4~6개를 소제목으로 사용",
        "sentence": "질문형 소제목 + 간결한 답변",
    },
]


def _read_json(path: str, default):
    if not os.path.exists(path):
        return default
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def _write_json(path: str, payload):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False)


def _next_cycle_index(cfg: AppConfig):
    state = _read_json(cfg.style_state_path, {"cycle": 0})
    cycle = int(state.get("cycle", 0)) + 1
    _write_json(cfg.style_state_path, {"cycle": cycle})
    return cycle


def _fetch_url_text(url: str, timeout=8):
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0",
            "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.6",
        },
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def _extract_structure_signals(html: str):
    text = re.sub(r"<script[\s\S]*?</script>", " ", html, flags=re.I)
    text = re.sub(r"<style[\s\S]*?</style>", " ", text, flags=re.I)
    headings = len(re.findall(r"<h[1-3][^>]*>", text, flags=re.I))
    lists = len(re.findall(r"<li[^>]*>", text, flags=re.I))

    # 문장 분석용 plain text
    plain = re.sub(r"<[^>]+>", " ", text)
    plain = re.sub(r"\s+", " ", plain).strip()
    sentences = [s.strip() for s in re.split(r"[.!?。！？]\s+", plain) if len(s.strip()) > 8]
    if not sentences:
        return {"headings": headings, "lists": lists, "avg_sentence_len": 22, "question_ratio": 0.1}

    avg_sentence_len = sum(len(s) for s in sentences[:120]) / max(1, len(sentences[:120]))
    question_ratio = sum(1 for s in sentences[:120] if "?" in s or "왜" in s or "어떻게" in s) / max(1, len(sentences[:120]))
    return {
        "headings": headings,
        "lists": lists,
        "avg_sentence_len": round(avg_sentence_len, 2),
        "question_ratio": round(question_ratio, 3),
    }


def _choose_style_from_signals(signals):
    if not signals:
        return random.choice(STYLE_PRESETS)
    avg_len = signals.get("avg_sentence_len", 22)
    q_ratio = signals.get("question_ratio", 0.1)
    lists = signals.get("lists", 0)

    if q_ratio >= 0.18:
        return next(x for x in STYLE_PRESETS if x["name"] == "qa_style")
    if lists >= 8:
        return next(x for x in STYLE_PRESETS if x["name"] == "guide_step")
    if avg_len >= 30:
        return next(x for x in STYLE_PRESETS if x["name"] == "trend_explainer")
    return next(x for x in STYLE_PRESETS if x["name"] == "analysis_brief")


def _weighted_style_pick(cfg: AppConfig):
    weights = get_style_weights(cfg)
    candidates = STYLE_PRESETS[:]
    vals = [max(0.5, weights.get(x["name"], 1.0)) for x in candidates]
    return random.choices(candidates, weights=vals, k=1)[0]


def build_style_context(cfg: AppConfig, topic_context: dict):
    cycle = _next_cycle_index(cfg)
    enabled = cfg.style_benchmark_enabled and (cycle % cfg.style_benchmark_every_cycles == 0)
    if not enabled:
        preset = _weighted_style_pick(cfg)
        return {
            "cycle": cycle,
            "benchmark_used": False,
            "style": preset,
            "signals": {},
            "sampled_urls": [],
        }

    urls = [u for u in (topic_context.get("benchmark_urls") or []) if u][: cfg.style_benchmark_sample_count]
    signals_list = []
    sampled = []
    for url in urls:
        try:
            html = _fetch_url_text(url)
            sig = _extract_structure_signals(html)
            signals_list.append(sig)
            sampled.append(url)
        except Exception:
            continue

    if signals_list:
        merged = {
            "headings": int(sum(x.get("headings", 0) for x in signals_list) / len(signals_list)),
            "lists": int(sum(x.get("lists", 0) for x in signals_list) / len(signals_list)),
            "avg_sentence_len": round(sum(x.get("avg_sentence_len", 22) for x in signals_list) / len(signals_list), 2),
            "question_ratio": round(sum(x.get("question_ratio", 0.1) for x in signals_list) / len(signals_list), 3),
        }
    else:
        merged = {}

    style = _choose_style_from_signals(merged)
    return {
        "cycle": cycle,
        "benchmark_used": bool(signals_list),
        "style": style,
        "signals": merged,
        "sampled_urls": sampled,
    }
