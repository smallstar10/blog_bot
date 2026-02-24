#!/usr/bin/env python3
import csv
import datetime as dt
import json
import os
from collections import Counter, defaultdict


BASE_DIR = "/home/hyeonbin/blog_bot"
OUTCOME_PATH = f"{BASE_DIR}/data/post_outcomes.jsonl"
STATS_PATH = f"{BASE_DIR}/reports/stats.csv"
REPORT_PATH = f"{BASE_DIR}/reports/weekly_report.md"
EXTERNAL_METRICS_PATH = f"{BASE_DIR}/data/external_metrics.csv"


def _read_jsonl(path):
    if not os.path.exists(path):
        return []
    rows = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except Exception:
                continue
    return rows


def _read_csv(path):
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _parse_int(value, default=0):
    try:
        return int(float(str(value).replace(",", "").strip()))
    except Exception:
        return default


def _to_dt(value: str):
    try:
        return dt.datetime.fromisoformat((value or "").replace("Z", "+00:00"))
    except Exception:
        return None


def _last_7_days(rows):
    cutoff = dt.datetime.now() - dt.timedelta(days=7)
    out = []
    for r in rows:
        d = _to_dt(r.get("timestamp", ""))
        if d and d >= cutoff:
            out.append(r)
    return out


def build_report():
    outcomes = _last_7_days(_read_jsonl(OUTCOME_PATH))
    stats_rows = _last_7_days(_read_csv(STATS_PATH))

    total = len(outcomes)
    success = sum(1 for x in outcomes if x.get("status") == "success")
    success_rate = (success / total * 100.0) if total else 0.0

    domain_cnt = Counter((x.get("domain") or "unknown") for x in outcomes)
    domain_ok = defaultdict(int)
    for x in outcomes:
        if x.get("status") == "success":
            domain_ok[x.get("domain") or "unknown"] += 1

    style_cnt = Counter((x.get("style_name") or "unknown") for x in outcomes)
    avg_body_len = int(sum(int(x.get("body_len") or 0) for x in outcomes) / max(1, total))
    avg_images = round(sum(int(x.get("image_count") or 0) for x in outcomes) / max(1, total), 2)
    fail_codes = Counter((x.get("fail_code") or "none") for x in outcomes if x.get("status") != "success")
    ext_rows = _read_csv(EXTERNAL_METRICS_PATH)
    ext_recent = _last_7_days(ext_rows)
    ext_views = sum(_parse_int(x.get("views", 0)) for x in ext_recent)
    ext_clicks = sum(_parse_int(x.get("clicks", 0)) for x in ext_recent)
    ext_revenue = sum(_parse_int(x.get("revenue_krw", 0)) for x in ext_recent)

    lines = []
    lines.append(f"# Weekly Blog Bot Report ({dt.datetime.now().strftime('%Y-%m-%d')})")
    lines.append("")
    lines.append("## Summary")
    lines.append(f"- Runs (7d): {total}")
    lines.append(f"- Success: {success}")
    lines.append(f"- Success rate: {success_rate:.1f}%")
    lines.append(f"- Avg body length: {avg_body_len} chars")
    lines.append(f"- Avg image count: {avg_images}")
    lines.append("")
    lines.append("## Domain Performance")
    if domain_cnt:
        for d, cnt in domain_cnt.most_common():
            ok = domain_ok.get(d, 0)
            rate = ok / max(1, cnt) * 100.0
            lines.append(f"- {d}: {ok}/{cnt} ({rate:.1f}%)")
    else:
        lines.append("- No data")
    lines.append("")
    lines.append("## Style Usage")
    if style_cnt:
        for s, cnt in style_cnt.most_common():
            lines.append(f"- {s}: {cnt}")
    else:
        lines.append("- No data")
    lines.append("")
    lines.append("## Failure Codes")
    if fail_codes:
        for code, cnt in fail_codes.most_common():
            lines.append(f"- {code}: {cnt}")
    else:
        lines.append("- No failures")
    lines.append("")
    lines.append("## Stats CSV Rows (7d)")
    lines.append(f"- {len(stats_rows)} rows")
    lines.append("")
    lines.append("## External Metrics (7d)")
    lines.append(f"- Views: {ext_views}")
    lines.append(f"- Clicks: {ext_clicks}")
    lines.append(f"- Revenue(KRW): {ext_revenue}")
    lines.append("")
    lines.append("CSV schema: `timestamp,views,clicks,revenue_krw`")
    lines.append(f"- Path: {EXTERNAL_METRICS_PATH}")
    lines.append("")
    lines.append("## Next Actions")
    lines.append("- Keep success rate > 90% and publish fail retries active")
    lines.append("- Prefer domains with sustained high success and enough volume")
    lines.append("- Rotate title openers if repeated patterns appear")

    os.makedirs(os.path.dirname(REPORT_PATH), exist_ok=True)
    with open(REPORT_PATH, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return REPORT_PATH


if __name__ == "__main__":
    path = build_report()
    print(path)
