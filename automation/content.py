import json
import random
import re
import time
import urllib.error
import urllib.request
from datetime import datetime

from automation.config import AppConfig


TITLE_CANDIDATES = [
    "원격디버그 세션 점검 기록",
    "포스팅 루틴 점검 기록",
    "네이버 블로그 작성 플로우 점검 메모",
]

BODY_CANDIDATES = [
    "본문 입력은 정상입니다. 이어서 발행 직전 동작을 점검합니다.",
    "작성 흐름은 문제없고, 이제 발행 단계만 확인하면 됩니다.",
    "오늘 기록은 여기까지 정리하고 발행 단계로 넘어갑니다.",
]

TITLE_TEMPLATES = [
    "왜 지금 {topic}가 다시 뜨는가",
    "{topic} 핵심만 5분 정리",
    "{topic} 바뀐 점 3가지와 실전 대응",
]
MIN_BODY_LEN = 4200


def pick_fallback_post():
    return random.choice(TITLE_CANDIDATES), random.choice(BODY_CANDIDATES)


def parse_generated_post(raw_text: str):
    text = (raw_text or "").strip()
    if not text:
        raise RuntimeError("Gemma 응답 본문이 비어 있음")

    title = None
    body = None
    lines = text.splitlines()

    for i, line in enumerate(lines):
        s = line.strip()
        if s.startswith("제목:"):
            title = s.replace("제목:", "", 1).strip()
        if s.startswith("본문:"):
            body = "\n".join(lines[i + 1 :]).strip()
            break

    if not title:
        title = lines[0].strip()[:70]
    title = _sanitize_title(title)
    if not body:
        body = text
    body = _sanitize_body(body)

    return title, body


def _sanitize_title(title: str):
    t = (title or "").strip()
    # markdown heading 제거 (예: ## 제목)
    t = t.lstrip("#").strip()
    # 앞뒤 따옴표 정리
    t = t.strip("\"'“”‘’")
    # 불필요한 마크다운 강조 정리
    t = t.replace("**", "").strip()
    return t[:90]


def _templated_title(topic: str, fallback_title: str):
    topic = (topic or "").strip()
    if not topic:
        return fallback_title
    tpl = random.choice(TITLE_TEMPLATES)
    return _sanitize_title(tpl.format(topic=topic))


def _call_generate_api(cfg: AppConfig, model: str, payload: dict, timeout_sec=None):
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={cfg.google_api_key}"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=(timeout_sec or cfg.gemma_timeout_sec)) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data["candidates"][0]["content"]["parts"][0]["text"]


def _read_http_error_body(e: urllib.error.HTTPError):
    try:
        body = e.read()
        if isinstance(body, bytes):
            return body.decode("utf-8", errors="ignore")
        return str(body)
    except Exception:
        return ""


def _expand_post_if_short(cfg: AppConfig, model: str, topic: str, title: str, body: str):
    if len(body) >= MIN_BODY_LEN:
        return title, body

    expand_prompt = (
        f"아래 블로그 글을 주제 일치성을 유지한 채 5000자 내외로 확장해줘.\n"
        f"주제: {topic}\n"
        "요건:\n"
        "- 허위 인터뷰/체험 표현 금지\n"
        "- 소제목 유지 또는 보강\n"
        "- 문단 가독성 유지\n"
        "형식:\n"
        "제목: 한 줄\n"
        "본문:\n"
        f"제목: {title}\n"
        f"본문:\n{body}\n"
    )
    payload = {
        "contents": [{"parts": [{"text": expand_prompt}]}],
        "generationConfig": {
            "temperature": 0.7,
            "topP": 0.9,
            "maxOutputTokens": 8192,
        },
    }
    try:
        # 확장은 보험 로직이므로 본 생성보다 짧은 타임아웃으로 빠르게 포기 가능하게 한다.
        expand_timeout = max(35, min(70, cfg.gemma_timeout_sec // 3))
        raw = _call_generate_api(cfg, model, payload, timeout_sec=expand_timeout)
        etitle, ebody = parse_generated_post(raw)
        etitle = _templated_title(topic, etitle)
        return etitle, ebody
    except Exception:
        return title, body


def _sanitize_body(body: str):
    out = []
    for line in (body or "").splitlines():
        s = line.strip()
        if not s:
            out.append("")
            continue
        # markdown heading 제거
        s = s.lstrip("#").strip()
        # 굵게 표기 제거
        s = s.replace("**", "")
        # 허위 체험/인터뷰 뉘앙스 완화
        s = s.replace("담당자분께 여쭤보니", "보도와 공개 자료를 보면")
        s = s.replace("직접 확인해보니", "확인된 자료를 보면")
        s = s.replace("제가 현장에서", "자료 기준으로")
        out.append(s)
    return "\n".join(out).strip()


def _enforce_date_consistency(text: str):
    now = datetime.now()
    year = now.year
    month = now.month

    def _replace(match):
        y = int(match.group(1))
        m = int(match.group(2))
        if y == year and m == month:
            return match.group(0)
        return f"{year}년 {month}월 기준"

    return re.sub(r"(\d{4})년\s*(\d{1,2})월\s*현재", _replace, text or "")


def _topic_keywords(topic: str):
    txt = re.sub(r"[^\w가-힣\s]", " ", topic or "")
    tokens = [t.strip().lower() for t in re.split(r"\s+", txt) if t.strip()]
    stop = {
        "최신",
        "발표",
        "도입",
        "가능성",
        "이슈",
        "핵심",
        "정리",
        "그리고",
        "대한",
        "관련",
    }
    out = []
    for t in tokens:
        if len(t) < 2:
            continue
        if t in stop:
            continue
        out.append(t)
    return out


def _validate_post_relevance(topic: str, title: str, body: str):
    topic = topic or ""
    title = title or ""
    body = body or ""
    merged = f"{title}\n{body}".lower()
    keys = _topic_keywords(topic)
    if not keys:
        return

    # 주제 핵심 키워드가 최소 2개 이상 본문/제목에서 확인되어야 통과
    matched = [k for k in keys if k in merged]
    if len(set(matched)) < min(2, len(set(keys))):
        raise RuntimeError(
            f"주제 일치성 검증 실패: topic='{topic}', matched={sorted(set(matched))}"
        )

    # 주제와 무관한 라즈베리파이/자동화 문구가 끼어드는 현상 방지
    topic_has_rpi = any(k in topic.lower() for k in ["라즈베리", "raspberry"])
    if (not topic_has_rpi) and ("라즈베리" in merged or "raspberry" in merged):
        raise RuntimeError("주제 무관 키워드(라즈베리파이)가 본문에 포함됨")


def generate_post_with_gemma(cfg: AppConfig, topic_context=None, style_context=None):
    if not cfg.google_api_key:
        raise RuntimeError("GOOGLE_API_KEY 환경변수가 비어 있음")

    topic_context = topic_context or {}
    style_context = style_context or {}
    daily_topic = topic_context.get("topic", "라즈베리파이로 일상 자동화 루틴 만들기")
    now = datetime.now()
    month_ref = f"{now.year}년 {now.month}월 기준"
    style = style_context.get("style", {})
    style_block = ""
    if style:
        style_block = (
            "\n문체/포맷 가이드(벤치마크 기반):\n"
            f"- 톤: {style.get('tone', '자연스러운 한국어')}\n"
            f"- 글 구조: {style.get('format', '도입-본론-정리')}\n"
            f"- 문장 스타일: {style.get('sentence', '짧고 명료한 문장 중심')}\n"
            "- 주의: 외부 글의 문장/표현을 그대로 복제하지 말고, 구조만 참고해 독창적으로 작성.\n"
        )
    headlines = topic_context.get("headlines", [])
    news_block = ""
    if headlines:
        joined = "\n".join(f"- {h}" for h in headlines[:5])
        news_block = f"\n참고 최신 이슈(사실관계 점검 후 반영):\n{joined}\n"

    prompt = (
        "한국어 네이버 블로그 글을 작성해줘.\n"
        f"작성 시점: {month_ref}\n"
        f"주제: {daily_topic}\n"
        "조건: 하나의 주제만 깊게 다룰 것(주제 분산 금지)\n"
        "톤: 자연스럽고 사람다운 경험담, 과장 금지\n"
        "길이: 본문 4600~5600자 (목표 5000자)\n"
        "목표: 검색 의도에 맞는 제목/소제목으로 클릭 유도, 과장/허위/낚시 금지\n"
        "중요: 직접 인터뷰/현장 경험처럼 보이는 표현 금지 (예: '담당자분께 여쭤보니', '직접 확인해보니').\n"
        "중요: 사실 기반 중립 문장으로만 작성.\n"
        "중요: 날짜/시점 표기는 'YYYY년 M월 기준'처럼 월 단위로만 작성하고, 일(day) 단위 표기는 피할 것.\n"
        "중요: 주제와 무관한 다른 제품/브랜드 사례를 섞지 말 것.\n"
        "형식:\n"
        "제목: 한 줄\n"
        "본문:\n"
        "- 소제목 7개 이상\n"
        "- 문단 간 가독성 있게 줄바꿈\n"
        "- 검색 키워드 3~5개를 자연스럽게 포함\n"
        "- 마지막에 짧은 정리 3줄\n"
        "금지: 'AI가 작성', '자동 생성', 광고성 과장 표현\n"
        f"{style_block}"
        f"{news_block}"
    )

    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.9,
            "topP": 0.95,
            "maxOutputTokens": 8192,
        },
    }
    sequence = ["gemma"]
    if cfg.use_gemini_fallback:
        sequence.append("gemini")
    sequence.extend(["gemma"] * max(0, cfg.gemma_retry_count - 1))

    last_error = None
    short_count = 0
    for idx, provider in enumerate(sequence, start=1):
        model = cfg.gemma_model if provider == "gemma" else cfg.gemini_model
        try:
            raw = _call_generate_api(cfg, model, payload)
            title, body = parse_generated_post(raw)
            title = _templated_title(daily_topic, title)
            title, body = _expand_post_if_short(cfg, model, daily_topic, title, body)
            body = _enforce_date_consistency(body)
            _validate_post_relevance(daily_topic, title, body)

            if len(body) < MIN_BODY_LEN:
                short_count += 1
                # 3회까지는 더 긴 본문을 기대하고 재시도
                if short_count < 3:
                    raise RuntimeError(
                        f"생성 본문 길이가 기준({MIN_BODY_LEN}자)보다 짧음: {len(body)}"
                    )
                # 3회 이상 짧으면 주제 특성으로 보고 허용
                print(f"ℹ️ 본문이 짧지만(길이 {len(body)}) 3회 시도 후 허용")

            if provider == "gemini":
                print("ℹ️ Gemini 2.5 Flash fallback 성공")
            return title, body
        except urllib.error.HTTPError as e:
            body = _read_http_error_body(e)
            msg = f"{provider} HTTP 오류(시도 {idx}/{len(sequence)}): {e.code}"
            if body:
                msg += f" | {body[:180]}"
            last_error = RuntimeError(msg)

            # 429/403(쿼터) 또는 일시적 5xx는 다음 provider/재시도로 진행
            transient_or_quota = (
                e.code in {403, 408, 409, 429, 500, 502, 503, 504}
                or "RESOURCE_EXHAUSTED" in body
                or "quota" in body.lower()
                or "rate" in body.lower()
            )
            if not transient_or_quota and 400 <= e.code < 500:
                raise last_error from e
        except Exception as e:
            last_error = RuntimeError(f"{provider} 호출 실패(시도 {idx}/{len(sequence)}): {e}")
        if idx < len(sequence):
            time.sleep(1.0 * idx)

    raise last_error or RuntimeError("Gemma/Gemini 생성 실패")
