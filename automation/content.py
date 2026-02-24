import json
import os
import random
import re
import time
import urllib.error
import urllib.request
from datetime import datetime

from automation.config import AppConfig
from automation.perf_loop import predict_title_success_score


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
    "왜 지금 {topic}가 주목받을까",
    "{topic} 핵심만 간결하게 정리",
    "{topic} 지금 꼭 알아둘 체크포인트",
    "{topic} 이슈 배경과 다음 흐름",
    "{topic} 현장에서 바로 쓰는 포인트",
    "{topic} 쉽게 이해하는 핵심 가이드",
]
EN_TITLE_TEMPLATES = [
    "Why {topic} Is Trending Right Now",
    "{topic}: What Changed and What to Do Next",
    "A Practical Guide to {topic}",
    "{topic}: Key Facts for First-Time Readers",
    "{topic}: Background, Impact, and Next Steps",
]
MIN_BODY_LEN = 4200

TITLE_PHRASE_ALTS = [
    "핵심만 간결하게 정리",
    "쉽게 이해하는 요약",
    "핵심 포인트 가이드",
    "지금 알아둘 체크포인트",
    "쟁점 정리",
]

KO_OPENERS = [
    "처음 시작하는 사람을 위한",
    "이번 달 기준으로 보는",
    "요즘 많이 찾는",
    "현실적으로 정리한",
    "바로 적용 가능한",
    "놓치기 쉬운 포인트를 담은",
    "실수 줄이는",
    "검색 전에 먼저 보는",
    "핵심만 뽑은",
    "필요한 것만 담은",
]

KO_TAILS = [
    "핵심 체크리스트",
    "실행 순서",
    "현실 가이드",
    "비용과 시간 정리",
    "초보자용 안내서",
    "실수 방지 포인트",
    "자주 묻는 질문 정리",
    "한 번에 이해하는 요약",
    "필수 준비사항",
    "실행 가능한 계획표",
]

EN_OPENERS = [
    "A Practical",
    "A Clear",
    "A Beginner-Friendly",
    "A Step-by-Step",
    "A No-Nonsense",
]

EN_TAILS = [
    "Guide",
    "Checklist",
    "Playbook",
    "Roadmap",
    "Explainer",
]

BANNED_TITLE_PHRASES = [
    "실전 대응",
]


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
    # 반복적으로 보이는 문구를 완화해 제목 다양성 확보
    t = t.replace("핵심만 5분 정리", random.choice(TITLE_PHRASE_ALTS))
    t = t.replace("5분 정리", random.choice(TITLE_PHRASE_ALTS))
    for bad in BANNED_TITLE_PHRASES:
        t = t.replace(bad, "").strip()
    t = re.sub(r"\s{2,}", " ", t).strip()
    return t[:90]


def _read_recent_titles(cfg: AppConfig, limit=120):
    path = cfg.post_outcome_path
    if not path or not os.path.exists(path):
        return []
    out = []
    try:
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except Exception:
                    continue
                title = (row.get("title") or "").strip()
                if title:
                    out.append(title)
    except Exception:
        return []
    return out[-limit:]


def _is_too_similar_title(candidate: str, recent_titles):
    c = re.sub(r"\s+", " ", (candidate or "").strip())
    if not c:
        return True
    c_head = c[:20]
    for t in recent_titles[-20:]:
        tt = re.sub(r"\s+", " ", (t or "").strip())
        if not tt:
            continue
        if c == tt:
            return True
        if c_head == tt[:20]:
            return True
    return False


def _templated_title(cfg: AppConfig, topic: str, fallback_title: str, english_only: bool = False):
    topic = (topic or "").strip()
    fallback = _sanitize_title(fallback_title)
    recent_titles = _read_recent_titles(cfg)
    candidates = []
    if fallback and len(fallback) >= 8:
        candidates.append(fallback)
    if topic:
        templates = EN_TITLE_TEMPLATES if english_only else TITLE_TEMPLATES
        samples = random.sample(templates, k=min(3, len(templates)))
        for tpl in samples:
            candidates.append(_sanitize_title(tpl.format(topic=topic)))
        if english_only:
            for _ in range(8):
                op = random.choice(EN_OPENERS)
                tail = random.choice(EN_TAILS)
                candidates.append(_sanitize_title(f"{op} {topic} {tail}"))
        else:
            for _ in range(12):
                op = random.choice(KO_OPENERS)
                tail = random.choice(KO_TAILS)
                form = random.choice(
                    [
                        f"{topic} {tail}",
                        f"{op} {topic} {tail}",
                        f"{topic}, {tail}",
                    ]
                )
                candidates.append(_sanitize_title(form))
    if not candidates:
        return fallback

    scored = []
    for c in candidates:
        if any(bad in c for bad in BANNED_TITLE_PHRASES):
            continue
        score = predict_title_success_score(cfg, c)
        score += random.uniform(0.0, 0.04)
        if _is_too_similar_title(c, recent_titles):
            score -= 0.25
        scored.append((score, c))
    if not scored:
        return fallback or (topic[:70] if topic else "오늘 이슈 정리")
    scored.sort(key=lambda x: x[0], reverse=True)
    return scored[0][1]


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


def _expand_post_if_short(cfg: AppConfig, model: str, topic: str, title: str, body: str, english_only: bool = False):
    if len(body) >= MIN_BODY_LEN:
        return title, body

    if english_only:
        expand_prompt = (
            f"Expand the following blog post while keeping one consistent topic.\n"
            f"Topic: {topic}\n"
            "Requirements:\n"
            "- English only\n"
            "- No fake interviews or first-hand claims\n"
            "- Keep or strengthen subheadings\n"
            "- Keep readability with clear paragraph breaks\n"
            "Format:\n"
            "Title: one line\n"
            "Body:\n"
            f"Title: {title}\n"
            f"Body:\n{body}\n"
        )
    else:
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
        etitle = _templated_title(cfg, topic, etitle, english_only=english_only)
        return etitle, ebody
    except Exception:
        return title, body


def _sanitize_body(body: str):
    related_section_markers = {
        "함께 보면 좋은 글",
        "함께 보기 좋은 글",
        "related posts",
        "recommended posts",
    }
    ai_disclosure_markers = {
        "이 블로그 글은 ai 자동 봇에 의하여 작성되었습니다.",
        "ai 자동 봇에 의하여 작성되었습니다.",
        "ai가 작성",
        "자동 생성",
    }

    out = []
    skipping_related = False
    for line in (body or "").splitlines():
        s = line.strip()
        if not s:
            if not skipping_related:
                out.append("")
            continue

        low = s.lower()
        if any(marker in low for marker in ai_disclosure_markers):
            continue

        if skipping_related:
            if re.match(r"^\d+\s*[.)]\s+\S+", s):
                skipping_related = False
            else:
                continue

        if any(marker in low for marker in related_section_markers):
            skipping_related = True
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
    text = "\n".join(out).strip()
    # 연속 빈 줄 축소
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text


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


def _validate_english_only(title: str, body: str):
    text = f"{title}\n{body}"
    return re.search(r"[가-힣]", text) is None


def _build_depth_requirements(topic: str, english_only: bool):
    t = (topic or "").lower()
    if ("다이어트" in t) or ("diet" in t) or ("운동" in t) or ("workout" in t):
        if english_only:
            return (
                "- Do not stay generic. Pick one concrete path (e.g., 4-week fat-loss walking plan).\n"
                "- Include exact workout types, weekly frequency, set/rep/time, and progression.\n"
                "- Include a sample 1-day meal framework and common mistakes.\n"
            )
        return (
            "- 일반론 금지. 한 가지 구체 경로(예: 4주 체지방 감량 걷기 루틴)로 좁혀 작성.\n"
            "- 운동 종류, 주간 빈도, 세트/횟수/시간, 점진적 증가 방법을 수치로 제시.\n"
            "- 하루 식단 예시와 실패 패턴/수정법 포함.\n"
        )
    if ("여행" in t) or ("travel" in t):
        if english_only:
            return (
                "- Build a concrete itinerary (time slots, transport, budget range, backup plan).\n"
                "- Include at least one realistic route and one budget table in plain text.\n"
            )
        return (
            "- 구체 일정표(시간대/이동수단/예산대/대안 동선) 중심으로 작성.\n"
            "- 실제 가능한 동선 1개와 비용 범위를 텍스트 표 형태로 포함.\n"
        )
    if ("재테크" in t) or ("투자" in t) or ("finance" in t):
        if english_only:
            return (
                "- Use one scenario with numbers (income, savings, allocation ratio, risk control).\n"
                "- Provide a monthly checklist and rebalancing trigger conditions.\n"
            )
        return (
            "- 소득/저축/배분비율/리스크 기준을 숫자로 제시한 1개 시나리오 포함.\n"
            "- 월간 점검 체크리스트와 리밸런싱 조건 제시.\n"
        )
    if english_only:
        return (
            "- Avoid broad advice. Narrow to one concrete subtopic and explain practical steps with examples.\n"
            "- Include at least 3 actionable items with clear conditions.\n"
        )
    return (
        "- 두루뭉술한 설명 금지. 한 단계 더 좁힌 세부 주제로 작성.\n"
        "- 실행 가능한 단계 3개 이상과 조건/예시를 포함.\n"
    )


def generate_post_with_gemma(cfg: AppConfig, topic_context=None, style_context=None):
    if not cfg.google_api_key:
        raise RuntimeError("GOOGLE_API_KEY 환경변수가 비어 있음")

    topic_context = topic_context or {}
    style_context = style_context or {}
    daily_topic = topic_context.get("topic", "라즈베리파이로 일상 자동화 루틴 만들기")
    preserve_input_title = bool(topic_context.get("preserve_input_title"))
    input_title = str(topic_context.get("input_title") or daily_topic).strip()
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
    feedback_hint = topic_context.get("feedback_hint") or {}
    news_block = ""
    if headlines:
        joined = "\n".join(f"- {h}" for h in headlines[:5])
        news_block = f"\n참고 최신 이슈(사실관계 점검 후 반영):\n{joined}\n"

    feedback_block = ""
    top_domains = feedback_hint.get("top_domains") or []
    avoid_heads = feedback_hint.get("avoid_title_heads") or []
    if top_domains or avoid_heads:
        lines = ["\n최근 성과 기반 작성 힌트:"]
        if top_domains:
            lines.append(f"- 반응이 좋은 도메인 톤 참고: {', '.join(top_domains[:2])}")
        if avoid_heads:
            lines.append(f"- 제목 시작 표현 반복 금지: {', '.join(avoid_heads[:2])}")
        feedback_block = "\n".join(lines) + "\n"

    force_english = os.getenv("FORCE_ENGLISH_MODE", "").strip().lower() in {"1", "true", "yes"}
    language_mode = (topic_context.get("language_mode") or "").strip().lower()
    topic_has_korean = re.search(r"[가-힣]", daily_topic or "") is not None
    if force_english:
        english_only = True
    elif language_mode in {"en", "english"}:
        english_only = True
    elif language_mode in {"ko", "korean"}:
        english_only = False
    else:
        # 한국어 주제는 기본 한국어 모드로 생성해 content_fail을 줄인다.
        english_only = (not topic_has_korean) and (random.random() < 0.30)
    language_block = ""
    if english_only:
        language_block = (
            "Language mode:\n"
            "- Write 100% in English only. Do not use any Korean words or Korean characters.\n"
            "- If the topic is in Korean, translate it naturally into English first.\n"
            "- Keep practical guidance for foreign visitors to Korea.\n"
        )

    if english_only:
        depth_block = _build_depth_requirements(daily_topic, english_only=True)
        prompt = (
            "Write a Naver blog post in English.\n"
            f"Reference month: {month_ref}\n"
            f"Topic: {daily_topic}\n"
            "Rules:\n"
            "- Focus deeply on one topic only.\n"
            "- Natural human-like tone, no exaggeration.\n"
            "- Body length target: around 5000 Korean-char equivalent (long-form depth).\n"
            "- Click-worthy but factual title and headings. No clickbait, no rumors.\n"
            "- No fake interviews or first-hand claims.\n"
            "- Use month-level date expressions only.\n"
            "- Do not mix unrelated products/brands.\n"
            "Format:\n"
            "Title: one line\n"
            "Body:\n"
            "- At least 7 subheadings\n"
            "- Clear paragraph breaks\n"
            "- Naturally include 3-5 search keywords\n"
            "- End with 3-line concise summary\n"
            "Strict language constraint:\n"
            "- English only. Absolutely no Korean text or Hangul characters.\n"
            "Depth requirements:\n"
            f"{depth_block}"
            f"{style_block}"
            f"{news_block}"
            f"{feedback_block}"
            f"{language_block}"
        )
    else:
        depth_block = _build_depth_requirements(daily_topic, english_only=False)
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
            "중요: '함께 보면 좋은 글' 같은 내부링크 섹션, 링크 모음, 출처 링크 목록을 본문에 넣지 말 것.\n"
            "형식:\n"
            "제목: 한 줄\n"
            "본문:\n"
            "- 소제목 7개 이상\n"
            "- 문단 간 가독성 있게 줄바꿈\n"
            "- 검색 키워드 3~5개를 자연스럽게 포함\n"
            "- 마지막에 짧은 정리 3줄\n"
            "금지: 'AI가 작성', '자동 생성', 광고성 과장 표현\n"
            "세부성 요구:\n"
            f"{depth_block}"
            f"{style_block}"
            f"{news_block}"
            f"{feedback_block}"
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
            if preserve_input_title and input_title:
                title = input_title
            else:
                title = _templated_title(cfg, daily_topic, title, english_only=english_only)
            title, body = _expand_post_if_short(
                cfg,
                model,
                daily_topic,
                title,
                body,
                english_only=english_only,
            )
            if preserve_input_title and input_title:
                title = input_title
            body = _enforce_date_consistency(body)
            _validate_post_relevance(daily_topic, title, body)
            if english_only:
                if not _validate_english_only(title, body):
                    print("⚠️ 영어 전용 모드 요청이었지만 한글이 포함되어 혼합 언어 결과를 허용합니다.")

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
