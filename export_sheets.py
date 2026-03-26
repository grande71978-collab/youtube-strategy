#!/usr/bin/env python3
"""
export_sheets.py — CSV exporter for Yamato Zen Relaxing strategy data.

Converts JSON analysis outputs into spreadsheet-friendly CSV files under sheets/.

Generated files:
  sheets/01_competitor_overview.csv  — Channel-level comparison
  sheets/02_top_videos.csv           — Top performing competitor videos
  sheets/03_tag_analysis.csv         — Tag frequency & avg views
  sheets/04_title_suggestions.csv    — SEO-optimised title ideas
  sheets/05_own_channel.csv          — Own video diagnostics
  sheets/06_market_summary.csv       — Market-level KPIs & theme counts
  sheets/07_duration_distribution.csv — Video length breakdown
"""

import csv
import json
import os
import re
from datetime import datetime, timezone
from typing import Any

# ── Config ─────────────────────────────────────────────────────────────────────
CONFIG_PATH = os.path.join(os.path.dirname(__file__), "config.json")
with open(CONFIG_PATH) as f:
    CONFIG = json.load(f)

DIR_MARKET = CONFIG["output_dirs"]["market"]
DIR_COMP   = CONFIG["output_dirs"]["competitor"]
DIR_OWN    = CONFIG["output_dirs"]["own_channel"]
DIR_SHEETS = "sheets"


# ── Helpers ────────────────────────────────────────────────────────────────────

def load_json(path: str) -> Any:
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def write_csv(filename: str, rows: list[dict], fieldnames: list[str] | None = None) -> None:
    os.makedirs(DIR_SHEETS, exist_ok=True)
    path = os.path.join(DIR_SHEETS, filename)
    if not rows:
        print(f"  [skip] {filename} — no data")
        return
    fields = fieldnames or list(rows[0].keys())
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    size = os.path.getsize(path)
    print(f"  Saved {filename} ({len(rows)} rows, {size:,} bytes)")


def parse_duration_seconds(iso: str) -> int:
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    if not m:
        return 0
    return int(m.group(1) or 0) * 3600 + int(m.group(2) or 0) * 60 + int(m.group(3) or 0)


def fmt_duration(iso: str) -> str:
    secs = parse_duration_seconds(iso)
    if secs == 0:
        return ""
    h, rem = divmod(secs, 3600)
    m, s   = divmod(rem, 60)
    if h:
        return f"{h}h{m:02d}m"
    return f"{m}m{s:02d}s"


def duration_bucket(iso: str) -> str:
    secs = parse_duration_seconds(iso)
    if secs < 600:     return "< 10 min"
    if secs < 1800:    return "10–30 min"
    if secs < 3600:    return "30–60 min"
    if secs < 7200:    return "1–2 hrs"
    if secs < 18000:   return "2–5 hrs"
    return "5+ hrs"


def improvement_hints(v: dict) -> str:
    issues = []
    if len(v.get("tags", [])) < 10:
        issues.append(f"タグ少ない({len(v.get('tags',[]))}個→15〜25推奨)")
    if len(v.get("description", "")) < 300:
        issues.append("説明文が短い(300文字以上推奨)")
    if not any(kw in v.get("title", "").lower() for kw in ["hour", "min", "loop", "hours"]):
        issues.append("タイトルに尺の記載なし")
    return " | ".join(issues) if issues else "問題なし"


# ── Sheet builders ─────────────────────────────────────────────────────────────

def build_competitor_overview() -> None:
    """01 — One row per competitor channel."""
    data = load_json(f"{DIR_COMP}/competitor_summary.json")
    if not data:
        print("  [skip] competitor_summary.json not found — run collect_data.py first")
        return

    rows = []
    for ch in data.get("channels", []):
        rows.append({
            "種別":          "ベンチマーク" if ch.get("is_benchmark") else "競合",
            "ハンドル":      ch.get("handle", ""),
            "チャンネル名":  ch.get("title", ""),
            "登録者数":      ch.get("subscriber_count", "非公開"),
            "総再生数":      ch.get("view_count", 0),
            "動画本数":      ch.get("video_count", 0),
            "収集動画数":    ch.get("videos_collected", 0),
            "チャンネルID":  ch.get("channel_id", ""),
        })

    write_csv(
        "01_competitor_overview.csv",
        rows,
        ["種別", "ハンドル", "チャンネル名", "登録者数", "総再生数", "動画本数", "収集動画数", "チャンネルID"]
    )


def build_top_videos() -> None:
    """02 — All competitor videos, sorted by view count."""
    videos = []
    if not os.path.isdir(DIR_COMP):
        print("  [skip] B_Competitor/ not found")
        return
    for fname in sorted(os.listdir(DIR_COMP)):
        if fname == "competitor_summary.json" or not fname.endswith(".json"):
            continue
        d = load_json(os.path.join(DIR_COMP, fname))
        if d and "videos" in d:
            handle = d.get("handle", fname.replace(".json", ""))
            ch_title = d.get("channel_info", {}).get("title", handle)
            for v in d["videos"]:
                videos.append({
                    "チャンネル":   ch_title,
                    "ハンドル":     handle,
                    "タイトル":     v.get("title", ""),
                    "再生数":       v.get("view_count", 0),
                    "いいね数":     v.get("like_count", 0),
                    "コメント数":   v.get("comment_count", 0),
                    "尺":           fmt_duration(v.get("duration", "")),
                    "尺カテゴリ":   duration_bucket(v.get("duration", "")),
                    "タグ数":       len(v.get("tags", [])),
                    "タグ(先頭5個)": ", ".join(v.get("tags", [])[:5]),
                    "公開日":       v.get("published_at", "")[:10],
                    "URL":          v.get("url", ""),
                })

    videos.sort(key=lambda x: x["再生数"], reverse=True)
    write_csv(
        "02_top_videos.csv",
        videos,
        ["チャンネル", "ハンドル", "タイトル", "再生数", "いいね数", "コメント数",
         "尺", "尺カテゴリ", "タグ数", "タグ(先頭5個)", "公開日", "URL"]
    )


def build_tag_analysis() -> None:
    """03 — Tag frequency + avg views from tag_analysis.json."""
    data = load_json(f"{DIR_MARKET}/tag_analysis.json")
    if not data:
        print("  [skip] tag_analysis.json not found — run analyze.py first")
        return

    rows = []
    for i, t in enumerate(data.get("top_tags", []), 1):
        rows.append({
            "順位":             i,
            "タグ":             t.get("tag", ""),
            "登場頻度":         t.get("frequency", 0),
            "累計再生数":       t.get("total_views", 0),
            "平均再生数/動画":  t.get("avg_views", 0),
        })

    write_csv(
        "03_tag_analysis.csv",
        rows,
        ["順位", "タグ", "登場頻度", "累計再生数", "平均再生数/動画"]
    )


def build_title_suggestions() -> None:
    """04 — SEO title candidates with scores."""
    data = load_json(f"{DIR_MARKET}/title_suggestions.json")
    if not data:
        print("  [skip] title_suggestions.json not found — run analyze.py first")
        return

    rows = []
    for i, t in enumerate(data.get("titles", []), 1):
        rows.append({
            "候補番号":         i,
            "タイトル案":       t.get("title", ""),
            "用途カテゴリ":     t.get("use_case", ""),
            "文字数":           t.get("length", 0),
            "キーワードスコア": t.get("keyword_score", 0),
            "採用":             "",   # ユーザーが○×を記入する列
            "メモ":             "",
        })

    write_csv(
        "04_title_suggestions.csv",
        rows,
        ["候補番号", "タイトル案", "用途カテゴリ", "文字数", "キーワードスコア", "採用", "メモ"]
    )


def build_own_channel() -> None:
    """05 — Own videos with SEO diagnostics."""
    data = load_json(f"{DIR_OWN}/own_videos.json")
    if not data:
        print("  [skip] own_videos.json not found — run collect_data.py first")
        return

    rows = []
    for v in data.get("videos", []):
        rows.append({
            "タイトル":         v.get("title", ""),
            "再生数":           v.get("view_count", 0),
            "いいね数":         v.get("like_count", 0),
            "コメント数":       v.get("comment_count", 0),
            "尺":               fmt_duration(v.get("duration", "")),
            "尺カテゴリ":       duration_bucket(v.get("duration", "")),
            "タグ数":           len(v.get("tags", [])),
            "説明文字数":       len(v.get("description", "")),
            "改善ヒント":       improvement_hints(v),
            "公開日":           v.get("published_at", "")[:10],
            "URL":              v.get("url", ""),
        })

    rows.sort(key=lambda x: x["再生数"], reverse=True)
    write_csv(
        "05_own_channel.csv",
        rows,
        ["タイトル", "再生数", "いいね数", "コメント数", "尺", "尺カテゴリ",
         "タグ数", "説明文字数", "改善ヒント", "公開日", "URL"]
    )


def build_market_summary() -> None:
    """06 — High-level KPIs and theme presence."""
    trend = load_json(f"{DIR_MARKET}/trend_analysis.json")
    tag   = load_json(f"{DIR_MARKET}/tag_analysis.json")

    rows = []

    # KPI block
    rows.append({"カテゴリ": "=== データ概要 ===", "指標": "", "値": "", "備考": ""})
    if trend:
        rows.append({"カテゴリ": "データ概要", "指標": "分析対象競合動画数", "値": trend.get("total_videos_analyzed", 0), "備考": ""})
        rows.append({"カテゴリ": "データ概要", "指標": "トップ20平均タイトル文字数", "値": trend.get("avg_title_length_top20", 0), "備考": ""})
    if tag:
        rows.append({"カテゴリ": "データ概要", "指標": "ユニークタグ数", "値": tag.get("unique_tags", 0), "備考": ""})

    # Theme block
    if trend:
        rows.append({"カテゴリ": "=== テーマ別動画数 ===", "指標": "", "値": "", "備考": ""})
        total = trend.get("total_videos_analyzed", 1)
        for theme, count in sorted(
            trend.get("theme_presence_counts", {}).items(),
            key=lambda x: -x[1]
        ):
            pct = f"{count / total * 100:.1f}%"
            rows.append({"カテゴリ": "テーマ別", "指標": theme.title(), "値": count, "備考": pct})

    write_csv(
        "06_market_summary.csv",
        rows,
        ["カテゴリ", "指標", "値", "備考"]
    )


def build_duration_distribution() -> None:
    """07 — Duration bucket breakdown."""
    trend = load_json(f"{DIR_MARKET}/trend_analysis.json")
    if not trend:
        print("  [skip] trend_analysis.json not found")
        return

    total = trend.get("total_videos_analyzed", 1)
    dur   = trend.get("duration_distribution", {})

    order = ["< 10 min", "10–30 min", "30–60 min", "1–2 hrs", "2–5 hrs", "5+ hrs"]
    rows  = []
    for bucket in order:
        count = dur.get(bucket, 0)
        rows.append({
            "尺カテゴリ":   bucket,
            "動画数":       count,
            "割合":         f"{count / total * 100:.1f}%" if total else "0%",
        })

    write_csv(
        "07_duration_distribution.csv",
        rows,
        ["尺カテゴリ", "動画数", "割合"]
    )


# ── Main ───────────────────────────────────────────────────────────────────────

def main() -> None:
    print("=" * 60)
    print("  Yamato Zen Relaxing — Spreadsheet Exporter")
    print(f"  {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}")
    print("=" * 60)
    print(f"\n  Output directory: {DIR_SHEETS}/\n")

    build_competitor_overview()
    build_top_videos()
    build_tag_analysis()
    build_title_suggestions()
    build_own_channel()
    build_market_summary()
    build_duration_distribution()

    print(f"\n✓ Export complete → {DIR_SHEETS}/")
    print("  Googleスプレッドシートへは「ファイル→インポート→CSVをアップロード」で読み込めます。")
    print("  Excelの場合はファイルをそのままダブルクリックで開けます。")


if __name__ == "__main__":
    main()
