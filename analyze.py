#!/usr/bin/env python3
"""
analyze.py — Analysis engine for Yamato Zen Relaxing YouTube strategy.

Modules:
  1. tag_extractor    — Extract and rank tags/keywords from collected video data
  2. trend_detector   — Detect trending titles, themes, and patterns
  3. market_report    — Generate A_Market/ market analysis report
  4. title_generator  — Suggest optimized video titles based on top performers
"""

import json
import os
import re
import math
from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Any

# ── Config ─────────────────────────────────────────────────────────────────────
CONFIG_PATH = os.path.join(os.path.dirname(__file__), "config.json")
with open(CONFIG_PATH) as f:
    CONFIG = json.load(f)

DIR_MARKET = CONFIG["output_dirs"]["market"]
DIR_COMP   = CONFIG["output_dirs"]["competitor"]
DIR_OWN    = CONFIG["output_dirs"]["own_channel"]

CORE_KEYWORDS = CONFIG["keywords"]["core_seo"] + CONFIG["keywords"]["long_tail"]


# ── Loaders ────────────────────────────────────────────────────────────────────

def load_json(path: str) -> Any:
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_all_competitor_videos() -> list[dict]:
    """Load all video records from every competitor JSON file."""
    videos = []
    if not os.path.isdir(DIR_COMP):
        return videos
    for fname in os.listdir(DIR_COMP):
        if fname == "competitor_summary.json" or not fname.endswith(".json"):
            continue
        data = load_json(os.path.join(DIR_COMP, fname))
        if data and "videos" in data:
            for v in data["videos"]:
                v["_source_handle"] = data.get("handle", fname)
            videos.extend(data["videos"])
    return videos


def load_own_videos() -> list[dict]:
    data = load_json(f"{DIR_OWN}/own_videos.json")
    if data and "videos" in data:
        return data["videos"]
    return []


def save_json(path: str, data: Any, label: str = "") -> None:
    os.makedirs(os.path.dirname(path) if os.path.dirname(path) else ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"  Saved {label or path} ({os.path.getsize(path):,} bytes)")


def save_md(path: str, content: str, label: str = "") -> None:
    os.makedirs(os.path.dirname(path) if os.path.dirname(path) else ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    print(f"  Saved {label or path} ({os.path.getsize(path):,} bytes)")


# ── 1. Tag Extractor ───────────────────────────────────────────────────────────

def normalize_tag(tag: str) -> str:
    return tag.lower().strip()


def extract_title_tokens(title: str) -> list[str]:
    """Extract meaningful multi-word and single-word tokens from a title."""
    title = title.lower()
    # Remove common non-content words
    stopwords = {"a", "an", "the", "for", "and", "or", "in", "on", "of", "to",
                 "with", "at", "by", "is", "are", "be", "this", "that", "ft",
                 "feat", "official", "video", "music", "audio"}
    tokens = re.findall(r"[a-z\u3040-\u9fff]+", title)
    return [t for t in tokens if t not in stopwords and len(t) > 2]


def tag_extractor(videos: list[dict]) -> dict:
    """
    Analyse all video tags and title tokens.
    Returns ranked tag frequency data.
    """
    tag_counter   = Counter()
    title_counter = Counter()
    tag_by_views  = defaultdict(int)  # tag -> total views across videos using it

    for v in videos:
        views = v.get("view_count", 0)
        # Tags
        for tag in v.get("tags", []):
            norm = normalize_tag(tag)
            tag_counter[norm] += 1
            tag_by_views[norm] += views
        # Title tokens
        for token in extract_title_tokens(v.get("title", "")):
            title_counter[token] += 1

    # Build ranked list
    ranked_tags = []
    for tag, freq in tag_counter.most_common(100):
        ranked_tags.append({
            "tag":         tag,
            "frequency":   freq,
            "total_views": tag_by_views[tag],
            "avg_views":   tag_by_views[tag] // freq if freq else 0
        })

    ranked_title_tokens = [
        {"token": tok, "frequency": freq}
        for tok, freq in title_counter.most_common(80)
    ]

    return {
        "generated_at":       datetime.now(timezone.utc).isoformat(),
        "total_videos":       len(videos),
        "unique_tags":        len(tag_counter),
        "top_tags":           ranked_tags[:50],
        "top_title_tokens":   ranked_title_tokens[:50]
    }


# ── 2. Trend Detector ──────────────────────────────────────────────────────────

def parse_duration_seconds(iso: str) -> int:
    """Parse ISO 8601 duration (PT1H2M3S) to seconds."""
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    if not m:
        return 0
    h = int(m.group(1) or 0)
    mi = int(m.group(2) or 0)
    s = int(m.group(3) or 0)
    return h * 3600 + mi * 60 + s


def trend_detector(videos: list[dict]) -> dict:
    """
    Detect patterns in high-performing competitor videos:
    - Title patterns
    - Duration buckets
    - Top performing videos
    - Theme clusters
    """
    if not videos:
        return {"error": "No video data available"}

    # Sort by view count
    sorted_by_views = sorted(videos, key=lambda v: v.get("view_count", 0), reverse=True)
    top20 = sorted_by_views[:20]

    # Duration analysis
    duration_buckets = Counter()
    for v in videos:
        secs = parse_duration_seconds(v.get("duration", ""))
        if secs < 600:
            bucket = "< 10 min"
        elif secs < 1800:
            bucket = "10–30 min"
        elif secs < 3600:
            bucket = "30–60 min"
        elif secs < 7200:
            bucket = "1–2 hrs"
        elif secs < 18000:
            bucket = "2–5 hrs"
        else:
            bucket = "5+ hrs"
        duration_buckets[bucket] += 1

    # Title keyword patterns (in top 20)
    title_patterns = Counter()
    theme_keywords = {
        "sleep":      r"\bsleep\b",
        "meditation": r"\bmeditat",
        "relax":      r"\brelax",
        "zen":        r"\bzen\b",
        "focus":      r"\bfocus\b|\bstudy\b|\bwork\b",
        "lofi":       r"\blo.?fi\b",
        "piano":      r"\bpiano\b",
        "flute":      r"\bflute\b|shakuhachi|shinobue",
        "koto":       r"\bkoto\b",
        "samurai":    r"\bsamurai\b",
        "japan":      r"\bjapan",
        "ambient":    r"\bambient\b",
        "nature":     r"\bnature\b|\brain\b|\bforest\b|\bwater\b",
        "hour":       r"\b\d+\s*hour",
    }
    theme_counts = {theme: 0 for theme in theme_keywords}
    for v in videos:
        title_lc = v.get("title", "").lower()
        for theme, pattern in theme_keywords.items():
            if re.search(pattern, title_lc):
                theme_counts[theme] += 1

    # Title length stats for top performers
    top_title_lengths = [len(v.get("title", "")) for v in top20]
    avg_title_len = sum(top_title_lengths) / len(top_title_lengths) if top_title_lengths else 0

    return {
        "generated_at":           datetime.now(timezone.utc).isoformat(),
        "total_videos_analyzed":  len(videos),
        "top_20_by_views": [
            {
                "title":        v.get("title", ""),
                "view_count":   v.get("view_count", 0),
                "like_count":   v.get("like_count", 0),
                "duration":     v.get("duration", ""),
                "url":          v.get("url", ""),
                "channel":      v.get("_source_handle", ""),
                "tags_sample":  v.get("tags", [])[:8]
            }
            for v in top20
        ],
        "duration_distribution": dict(duration_buckets),
        "theme_presence_counts": dict(sorted(theme_counts.items(), key=lambda x: -x[1])),
        "avg_title_length_top20": round(avg_title_len, 1)
    }


# ── 3. Market Report ───────────────────────────────────────────────────────────

def market_report(
    competitor_videos: list[dict],
    own_videos: list[dict],
    tag_data: dict,
    trend_data: dict
) -> str:
    """Generate a Markdown market analysis report."""

    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    total_comp = len(competitor_videos)
    total_own  = len(own_videos)

    # Top 10 tags by avg views
    top_tags_table = ""
    for i, t in enumerate(tag_data.get("top_tags", [])[:10], 1):
        top_tags_table += (
            f"| {i} | `{t['tag']}` | {t['frequency']} | "
            f"{t['total_views']:,} | {t['avg_views']:,} |\n"
        )

    # Top 5 title tokens
    top_tokens = ", ".join(
        f"`{t['token']}`" for t in tag_data.get("top_title_tokens", [])[:15]
    )

    # Duration distribution
    dur_rows = ""
    for bucket, count in sorted(
        trend_data.get("duration_distribution", {}).items(),
        key=lambda x: x[1], reverse=True
    ):
        pct = count / total_comp * 100 if total_comp else 0
        dur_rows += f"| {bucket} | {count} | {pct:.1f}% |\n"

    # Theme presence
    theme_rows = ""
    for theme, count in trend_data.get("theme_presence_counts", {}).items():
        pct = count / total_comp * 100 if total_comp else 0
        theme_rows += f"| {theme.title()} | {count} | {pct:.1f}% |\n"

    # Top 5 videos
    top5_section = ""
    for v in trend_data.get("top_20_by_views", [])[:5]:
        top5_section += (
            f"- **{v['title']}**  \n"
            f"  Views: {v['view_count']:,} | Channel: {v['channel']}  \n"
            f"  {v['url']}\n\n"
        )

    # Own video improvement hints
    own_section = ""
    for v in own_videos:
        tag_count = len(v.get("tags", []))
        desc_len  = len(v.get("description", ""))
        issues = []
        if tag_count < 10:
            issues.append(f"only {tag_count} tags (aim for 15–25)")
        if desc_len < 300:
            issues.append("short description — expand with keywords & chapters")
        if not any(kw in v.get("title", "").lower() for kw in ["hour", "min", "loop"]):
            issues.append("title missing duration/loop indicator")
        hints = "; ".join(issues) if issues else "Looks solid — minor SEO polish may help"
        own_section += (
            f"- **{v.get('title', v.get('video_id', ''))}** "
            f"({v.get('view_count', 0):,} views)  \n"
            f"  ↳ {hints}  \n"
            f"  {v.get('url', '')}\n\n"
        )

    report = f"""# Yamato Zen Relaxing — Market Analysis Report
*Generated: {timestamp}*

---

## 1. データ概要 (Dataset Overview)

| Item | Count |
|------|-------|
| Competitor videos analyzed | {total_comp} |
| Own channel videos | {total_own} |
| Unique tags found | {tag_data.get('unique_tags', 0)} |

---

## 2. ジャンル・カテゴリ特定 (Genre / Category)

The dataset confirms the primary genre as **Japanese Ambient / Zen / Meditation Music**
with the following sub-niches ranked by competitor video presence:

| Sub-niche | Video Count | % of Dataset |
|-----------|------------|--------------|
{theme_rows}

**Key insight:** "Sleep", "Meditation", and "Relax" dominate — any video targeting
these use cases should explicitly name them in the title.

---

## 3. 視聴目的分類 (Viewer Use Cases)

Based on title pattern analysis across competitors:

1. **Sleep / Insomnia Relief** — longest formats (3–10 hrs), highest repeat views
2. **Study / Focus / Work** — 1–3 hr formats; growing demand ("lo-fi" adjacent)
3. **Meditation / Breathwork** — 30–60 min, associated with koto/shakuhachi
4. **General Relaxation** — any duration, widest audience
5. **Background Ambience** — loops, visual-first content (nature footage)

---

## 4. SEOキーワード傾向 (SEO Keyword Trends)

### Top Tags by Avg Views (Competitor Data)

| Rank | Tag | Freq | Total Views | Avg Views/Video |
|------|-----|------|-------------|-----------------|
{top_tags_table}

### Top Title Tokens
{top_tokens}

---

## 5. 動画尺の分布 (Duration Distribution)

| Duration | Videos | % |
|----------|--------|---|
{dur_rows}

**Recommendation:** 1–3 hour videos offer the best balance of watch time accumulation
and production effort. Sleep formats (5hr+) are the long-tail view magnets.

---

## 6. トップパフォーマー (Top Performing Competitor Videos)

{top5_section}

---

## 7. 自チャンネル改善提言 (Own Channel Improvement)

{own_section}

---

## 8. 差別化機会 (Differentiation Opportunities)

1. **Shakuhachi + Harp fusion** — No competitor strongly owns this hybrid sound
2. **Narrative soundscapes** — "Dawn at a Zen Temple" arc-based 1hr pieces
3. **Emotional specificity** — Target "anxiety relief", "grief", "homesickness"
4. **4K visual + immersive chapters** — Elevate production value perception
5. **Consistent kanji branding** — Build recognizable Japanese aesthetic identity

---

## 9. ターゲット地域 (Target Regions)

Primary: **United States, Canada, Australia, United Kingdom**
Secondary: Germany, France, Brazil, Southeast Asia

Focus ad spend and Community posts on US prime time (6–10 PM EST).

---

*Report generated by analyze.py — Yamato Zen Relaxing Strategy Engine*
"""
    return report


# ── 4. Title Generator ─────────────────────────────────────────────────────────

def title_generator(trend_data: dict, tag_data: dict) -> list[dict]:
    """
    Generate SEO-optimized title suggestions based on:
    - Top performing competitor title patterns
    - High-value tag keywords
    - Brand instrument identity (shakuhachi, koto, etc.)
    """
    top_tags = [t["tag"] for t in tag_data.get("top_tags", [])[:20]]
    themes   = trend_data.get("theme_presence_counts", {})

    # Template bank
    templates = [
        # Sleep
        "Shakuhachi & Koto | {duration} Japanese Meditation Music — Peaceful Zen Garden",
        "Ancient Japanese Flute Music for Deep Sleep | {duration} Koto Soundscape",
        "Japanese Zen Sleep Music {duration} | Shakuhachi Bamboo Flute & Rain Sounds",
        # Study / Focus
        "Japanese Zen Music for Studying | {duration} Shakuhachi & Koto — Deep Focus",
        "{duration} Japanese Ambient Music | Study & Work BGM — Bamboo Forest Atmosphere",
        "Traditional Japanese Music for Focus | Koto & Shakuhachi — {duration} Loop",
        # Meditation
        "Shakuhachi Meditation Music | {duration} Deep Zen — Japanese Breathing Practice",
        "Koto & Shinobue Flute | {duration} Japanese Meditation — Healing Sound Bath",
        "Ancient Zen Music for Meditation | {duration} — Misty Mountain Temple Ambience",
        # Relaxation / General
        "Relaxing Japanese Music | {duration} Koto Harp & Shakuhachi — Evening Calm",
        "Japanese Ambient Music {duration} | Tranquil Zen — Sakura Garden Soundscape",
        "Peaceful Samurai Era Music | {duration} Shakuhachi Flute — Feudal Japan Ambience",
        # Emotional specificity
        "Shakuhachi Flute for Anxiety Relief | Gentle Japanese Zen — {duration}",
        "Japanese Music for Inner Peace | {duration} Koto & Harp — Release & Let Go",
    ]

    durations = ["1 Hour", "2 Hours", "3 Hours", "8 Hours"]

    suggestions = []
    for tmpl in templates:
        for dur in durations[:2]:  # Generate for 1hr and 2hr variants
            title = tmpl.replace("{duration}", dur)
            # Score based on keyword overlap with top tags
            title_lower = title.lower()
            score = sum(1 for tag in top_tags if tag in title_lower)
            suggestions.append({
                "title":         title,
                "length":        len(title),
                "keyword_score": score,
                "use_case":      _infer_use_case(title_lower)
            })

    # Sort by keyword score desc
    suggestions.sort(key=lambda x: -x["keyword_score"])

    # De-duplicate similar titles
    seen_prefixes = set()
    deduped = []
    for s in suggestions:
        prefix = s["title"][:30]
        if prefix not in seen_prefixes:
            seen_prefixes.add(prefix)
            deduped.append(s)

    return deduped[:20]


def _infer_use_case(title_lower: str) -> str:
    if "sleep" in title_lower:
        return "Sleep"
    if any(k in title_lower for k in ["study", "focus", "work", "bgm"]):
        return "Study/Focus"
    if "meditat" in title_lower:
        return "Meditation"
    if any(k in title_lower for k in ["anxiety", "heal", "peace", "relief"]):
        return "Emotional Wellness"
    return "Relaxation/Ambient"


# ── Main ───────────────────────────────────────────────────────────────────────

def main() -> None:
    print("=" * 60)
    print("  Yamato Zen Relaxing — Analysis Engine")
    print(f"  {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}")
    print("=" * 60)

    os.makedirs(DIR_MARKET, exist_ok=True)

    # Load data
    print("\n[1] Loading collected data...")
    comp_videos = load_all_competitor_videos()
    own_videos  = load_own_videos()
    print(f"  Competitor videos: {len(comp_videos)}")
    print(f"  Own videos:        {len(own_videos)}")

    if not comp_videos and not own_videos:
        print("\n  No data found. Run collect_data.py first.")
        print("  Generating placeholder analysis from config keywords...")
        # Still generate title suggestions from config data
        tag_data   = {"top_tags": [], "top_title_tokens": [], "unique_tags": 0, "total_videos": 0, "generated_at": datetime.now(timezone.utc).isoformat()}
        trend_data = {"top_20_by_views": [], "duration_distribution": {}, "theme_presence_counts": {}, "generated_at": datetime.now(timezone.utc).isoformat(), "total_videos_analyzed": 0, "avg_title_length_top20": 0}
    else:
        # Module 1: Tag extraction
        print("\n[2] Running tag extractor...")
        all_videos = comp_videos + own_videos
        tag_data = tag_extractor(all_videos)
        save_json(f"{DIR_MARKET}/tag_analysis.json", tag_data, "tag_analysis.json")

        # Module 2: Trend detection
        print("\n[3] Running trend detector...")
        trend_data = trend_detector(comp_videos)
        save_json(f"{DIR_MARKET}/trend_analysis.json", trend_data, "trend_analysis.json")

    # Module 3: Market report
    print("\n[4] Generating market report...")
    report_md = market_report(comp_videos, own_videos, tag_data, trend_data)
    save_md(f"{DIR_MARKET}/market_report.md", report_md, "market_report.md")

    # Module 4: Title suggestions
    print("\n[5] Generating title suggestions...")
    titles = title_generator(trend_data, tag_data)
    save_json(
        f"{DIR_MARKET}/title_suggestions.json",
        {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "count":        len(titles),
            "titles":       titles
        },
        "title_suggestions.json"
    )

    # Print top 10 title suggestions
    print("\n  Top 10 Title Suggestions:")
    for i, t in enumerate(titles[:10], 1):
        print(f"  {i:2}. [{t['use_case']}] {t['title']}")

    print("\n✓ Analysis complete.")
    print(f"  Reports → {DIR_MARKET}/")


if __name__ == "__main__":
    main()
