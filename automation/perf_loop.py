import datetime as dt
import json
import os
from collections import defaultdict

from automation.config import AppConfig


def _read_jsonl(path: str, limit: int = 0):
    if not path or not os.path.exists(path):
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
    if limit > 0:
        return rows[-limit:]
    return rows


def append_outcome(cfg: AppConfig, row: dict):
    path = cfg.post_outcome_path
    os.makedirs(os.path.dirname(path), exist_ok=True)
    payload = dict(row or {})
    payload.setdefault("timestamp", dt.datetime.now().isoformat(timespec="seconds"))
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(payload, ensure_ascii=False) + "\n")


def _score_weight(success_rate: float, volume_ratio: float, strength: float):
    # 기준 1.0에서 성공률/샘플 수에 따라 완만히 조절
    centered = (success_rate - 0.5) * 2.0  # -1 ~ +1
    weighted = centered * volume_ratio * strength
    return max(0.5, min(1.8, 1.0 + weighted))


def _build_weights(cfg: AppConfig, key_name: str):
    rows = _read_jsonl(cfg.post_outcome_path, limit=cfg.adaptive_window)
    grouped = defaultdict(list)
    for row in rows:
        key = (row.get(key_name) or "").strip()
        if not key:
            continue
        grouped[key].append(row)

    weights = {}
    for key, items in grouped.items():
        if len(items) < cfg.adaptive_min_samples:
            continue
        success = sum(1 for x in items if x.get("status") == "success")
        success_rate = success / max(1, len(items))
        volume_ratio = min(1.0, len(items) / max(1, cfg.adaptive_window * 0.3))
        weights[key] = round(
            _score_weight(success_rate, volume_ratio, cfg.adaptive_weight_strength),
            4,
        )
    return weights


def get_domain_weights(cfg: AppConfig):
    return _build_weights(cfg, "domain")


def get_style_weights(cfg: AppConfig):
    return _build_weights(cfg, "style_name")


def predict_title_success_score(cfg: AppConfig, title: str):
    rows = _read_jsonl(cfg.post_outcome_path, limit=cfg.adaptive_window)
    if not rows:
        return 0.55

    head = (title or "").strip()[:16]
    if not head:
        return 0.5

    matched = [r for r in rows if (r.get("title_head") or "") == head]
    if len(matched) < cfg.adaptive_min_samples:
        # 샘플이 적으면 중립 + 약한 탐색 보너스
        return 0.52

    ok = sum(1 for r in matched if r.get("status") == "success")
    return ok / max(1, len(matched))


def build_feedback_hint(cfg: AppConfig):
    rows = _read_jsonl(cfg.post_outcome_path, limit=min(cfg.adaptive_window, 150))
    if len(rows) < cfg.adaptive_min_samples:
        return {}

    by_domain = defaultdict(lambda: {"all": 0, "ok": 0})
    by_title_phrase = defaultdict(lambda: {"all": 0, "ok": 0})

    for row in rows:
        status = row.get("status", "")
        domain = (row.get("domain") or "").strip()
        title = (row.get("title") or "").strip()
        if domain:
            by_domain[domain]["all"] += 1
            if status == "success":
                by_domain[domain]["ok"] += 1
        if title:
            key = title[:16]
            by_title_phrase[key]["all"] += 1
            if status == "success":
                by_title_phrase[key]["ok"] += 1

    top_domains = sorted(
        by_domain.items(),
        key=lambda kv: kv[1]["ok"] / max(1, kv[1]["all"]),
        reverse=True,
    )[:2]
    weak_phrases = sorted(
        by_title_phrase.items(),
        key=lambda kv: kv[1]["ok"] / max(1, kv[1]["all"]),
    )[:2]

    return {
        "top_domains": [k for k, _ in top_domains],
        "avoid_title_heads": [k for k, _ in weak_phrases if k],
    }
