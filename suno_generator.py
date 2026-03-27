#!/usr/bin/env python3
"""
suno_generator.py — Suno AI music prompt generator for Yamato Zen Relaxing.

Problem: Sunoで1〜3時間の音楽を作るには約2分のクリップを何度も生成・拡張する必要があり、
         プロンプトを毎回手動で考えると時間がかかる。

Solution:
  1. 使用目的（睡眠/勉強/瞑想など）ごとにSunoスタイルプロンプトをテンプレート化
  2. 生成→拡張のバッチプランを自動作成（クリップ数・セッション数を最小化）
  3. 類似スタイルをグループ化してコンテキスト切り替えを削減
  4. title_suggestions.json との連携でYouTubeタイトルとセットで出力

出力: A_Market/suno_prompts.json
"""

import json
import os
from datetime import datetime, timezone
from typing import Any

# ── Config ──────────────────────────────────────────────────────────────────────
CONFIG_PATH = os.path.join(os.path.dirname(__file__), "config.json")
with open(CONFIG_PATH) as f:
    CONFIG = json.load(f)

DIR_MARKET = CONFIG["output_dirs"]["market"]

# Suno generation constants
CLIP_DURATION_MIN          = 2   # Sunoが1回で生成するクリップ長（分）
EXTEND_DURATION_MIN        = 2   # 1回のExtendで追加される長さ（分）
PRACTICAL_LOOP_SEGMENT_MIN = 10  # 動画編集でループする単位クリップの目標長さ（分）
                                  # = base (2min) + 4 extends → ~10分

TARGET_DURATIONS = {  # YouTubeで公開する目標尺（分）
    "1 Hour":  60,
    "2 Hours": 120,
    "3 Hours": 180,
    "8 Hours": 480,
}


def extends_to_loop_segment() -> int:
    """ループ用セグメント（約10分）を作るために必要なExtend回数。"""
    remaining = PRACTICAL_LOOP_SEGMENT_MIN - CLIP_DURATION_MIN
    return max(0, -(-remaining // EXTEND_DURATION_MIN))  # ceiling div


def loops_needed(target_minutes: int) -> int:
    """ループ用セグメントを動画編集で繰り返す回数（切り上げ）。"""
    return max(1, -(-target_minutes // PRACTICAL_LOOP_SEGMENT_MIN))  # ceiling div


# ── Sunoスタイルプロンプト定義 ────────────────────────────────────────────────────

# Sunoが理解しやすいスタイルタグ + 詳細プロンプトのセット
# 各エントリ:
#   style_tags  : Suno「Style of Music」欄に貼るテキスト（カンマ区切り）
#   title_prompt: Suno「Title」欄（任意）
#   description : 生成内容の説明（人間向けメモ）
#   use_case    : 対応するYouTube用途
#   base_key    : 同じbase_keyを持つプロンプトは同じベースクリップから拡張可能
STYLE_PRESETS: list[dict] = [
    # ── 睡眠 ──
    {
        "id": "sleep_shakuhachi_rain",
        "use_case": "Sleep",
        "description": "尺八＋雨音の深い睡眠用アンビエント",
        "style_tags": (
            "shakuhachi flute, japanese ambient, rain sounds, deep sleep, "
            "drone, meditative, slow tempo, no percussion, peaceful, "
            "traditional japanese, koto undertones, 432hz healing"
        ),
        "title_prompt": "Shakuhachi Rain — Deep Sleep",
        "base_key": "shakuhachi_rain",
        "suggested_yt_durations": ["3 Hours", "8 Hours"],
    },
    {
        "id": "sleep_koto_night",
        "use_case": "Sleep",
        "description": "琴＋夜の自然音・睡眠誘導",
        "style_tags": (
            "koto, japanese traditional, night ambience, crickets, "
            "sleep music, slow, gentle, no vocals, no drums, "
            "pentatonic scale, zen garden, minimal, healing frequency"
        ),
        "title_prompt": "Koto Night Garden — Sleep",
        "base_key": "koto_night",
        "suggested_yt_durations": ["3 Hours", "8 Hours"],
    },
    # ── 瞑想 ──
    {
        "id": "meditation_shakuhachi_bowl",
        "use_case": "Meditation",
        "description": "尺八＋シンギングボウル・呼吸瞑想",
        "style_tags": (
            "shakuhachi flute, singing bowl, tibetan bells, japanese meditation, "
            "zen, breathing rhythm, slow, no lyrics, instrumental, "
            "temple ambience, reverb, mindfulness, 528hz"
        ),
        "title_prompt": "Shakuhachi & Singing Bowl — Meditation",
        "base_key": "shakuhachi_bowl",
        "suggested_yt_durations": ["1 Hour", "2 Hours"],
    },
    {
        "id": "meditation_shinobue_forest",
        "use_case": "Meditation",
        "description": "篠笛＋森の音・禅の朝",
        "style_tags": (
            "shinobue flute, japanese traditional, forest sounds, morning zen, "
            "birds, gentle breeze, meditation, serene, no percussion, "
            "pentatonic, bamboo forest, soft echo, peaceful"
        ),
        "title_prompt": "Shinobue Forest — Zen Morning",
        "base_key": "shinobue_forest",
        "suggested_yt_durations": ["1 Hour", "2 Hours"],
    },
    # ── 勉強・集中 ──
    {
        "id": "focus_lofi_koto",
        "use_case": "Study/Focus",
        "description": "琴ベース・Lo-fi風 勉強BGM",
        "style_tags": (
            "koto, lo-fi, japanese ambient, study music, focus, "
            "soft beats, chill, instrumental, no lyrics, "
            "warm tone, background music, concentration, light percussion"
        ),
        "title_prompt": "Koto Lo-fi — Study BGM",
        "base_key": "lofi_koto",
        "suggested_yt_durations": ["1 Hour", "2 Hours"],
    },
    {
        "id": "focus_shamisen_ambient",
        "use_case": "Study/Focus",
        "description": "三味線＋アンビエントパッド・作業集中",
        "style_tags": (
            "shamisen, japanese traditional, ambient pads, work music, "
            "concentration, steady tempo, instrumental, no vocals, "
            "edo period influence, subtle percussion, focus flow"
        ),
        "title_prompt": "Shamisen Ambient — Work Focus",
        "base_key": "shamisen_ambient",
        "suggested_yt_durations": ["1 Hour", "2 Hours"],
    },
    # ── リラックス・総合 ──
    {
        "id": "relax_koto_harp",
        "use_case": "Relaxation/Ambient",
        "description": "琴＋ハープ・夕暮れの庭",
        "style_tags": (
            "koto, harp, japanese ambient, relaxing, evening garden, "
            "gentle, no percussion, instrumental, zen, "
            "cherry blossom, soft reverb, warm, peaceful atmosphere"
        ),
        "title_prompt": "Koto & Harp — Evening Calm",
        "base_key": "koto_harp",
        "suggested_yt_durations": ["1 Hour", "2 Hours"],
    },
    {
        "id": "relax_samurai_era",
        "use_case": "Relaxation/Ambient",
        "description": "武士時代の情景・琵琶＋尺八",
        "style_tags": (
            "biwa lute, shakuhachi, samurai era, feudal japan, "
            "cinematic, ambient, no lyrics, traditional japanese, "
            "misty mountains, historical atmosphere, slow epic, koto accent"
        ),
        "title_prompt": "Samurai Era — Biwa & Shakuhachi",
        "base_key": "samurai_biwa",
        "suggested_yt_durations": ["1 Hour", "2 Hours"],
    },
    # ── 感情的ウェルネス ──
    {
        "id": "wellness_anxiety_relief",
        "use_case": "Emotional Wellness",
        "description": "不安解消・癒しの尺八ソロ",
        "style_tags": (
            "shakuhachi flute solo, healing, anxiety relief, japanese zen, "
            "slow breath-like phrasing, no percussion, soft, "
            "emotional, introspective, 396hz liberation frequency, nature background"
        ),
        "title_prompt": "Shakuhachi Healing — Anxiety Relief",
        "base_key": "shakuhachi_healing",
        "suggested_yt_durations": ["1 Hour", "2 Hours"],
    },
]


# ── バッチプラン生成 ──────────────────────────────────────────────────────────────

def build_generation_plan(presets: list[dict]) -> list[dict]:
    """
    各プリセットについて、Sunoでの生成→拡張ステップを計算したバッチプランを返す。

    効率化ポイント（2ステップ戦略）:
      Step A — Sunoで ~10分のループセグメントを作る（= base 1回 + extend 4回）
      Step B — 動画編集ソフトでそのセグメントをループして目標尺に伸ばす

    これにより、1時間動画でも必要なSunoクリック数は5回のみ（= 60回ではなく）。
    """
    plan = []
    n_extends_for_segment = extends_to_loop_segment()

    # base_keyごとにグループ化
    base_groups: dict[str, list[dict]] = {}
    for p in presets:
        base_groups.setdefault(p["base_key"], []).append(p)

    session_num = 1
    for base_key, group in base_groups.items():
        base_preset = group[0]

        # Step A-1: ベースクリップ生成
        plan.append({
            "session":             session_num,
            "phase":               "base_generation",
            "preset_id":           base_preset["id"],
            "base_key":            base_key,
            "use_case":            base_preset["use_case"],
            "action":              "Generate (Suno)",
            "style_tags":          base_preset["style_tags"],
            "title_prompt":        base_preset["title_prompt"],
            "output_duration_min": CLIP_DURATION_MIN,
            "note": (
                "2〜3バリエーションを生成して最良の1本を選ぶ。"
                " 気に入った音質・雰囲気のものを次のExtendへ進める。"
            ),
        })
        session_num += 1

        # Step A-2: ループセグメント作成（~10分まで拡張）
        plan.append({
            "session":              session_num,
            "phase":                "extend_to_loop_segment",
            "preset_id":            base_preset["id"],
            "base_key":             base_key,
            "use_case":             base_preset["use_case"],
            "action":               f"Extend × {n_extends_for_segment} (Suno)",
            "style_tags":           base_preset["style_tags"],
            "title_prompt":         base_preset["title_prompt"],
            "extends_needed":       n_extends_for_segment,
            "segment_duration_min": PRACTICAL_LOOP_SEGMENT_MIN,
            "note": (
                f"同じ style_tags を維持しながら {n_extends_for_segment} 回 Extend。"
                f" 完成した ~{PRACTICAL_LOOP_SEGMENT_MIN}分セグメントを保存する。"
            ),
        })
        session_num += 1

        # Step B: 動画編集でのループ指示
        for dur_label in base_preset["suggested_yt_durations"]:
            target_min = TARGET_DURATIONS.get(dur_label, 60)
            n_loops    = loops_needed(target_min)

            plan.append({
                "session":         session_num,
                "phase":           "video_edit_loop",
                "preset_id":       base_preset["id"],
                "base_key":        base_key,
                "use_case":        base_preset["use_case"],
                "action":          "Loop in video editor (DaVinci / Premiere / CapCut)",
                "target_duration": dur_label,
                "target_min":      target_min,
                "loops_needed":    n_loops,
                "segment_min":     PRACTICAL_LOOP_SEGMENT_MIN,
                "suno_clicks":     1 + n_extends_for_segment,  # 合計Sunoクリック数
                "note": (
                    f"~{PRACTICAL_LOOP_SEGMENT_MIN}分セグメントを {n_loops} 回ループ"
                    f" → 約 {n_loops * PRACTICAL_LOOP_SEGMENT_MIN} 分 (目標: {target_min} 分)。"
                    f" Sunoでの作業は {1 + n_extends_for_segment} クリックのみ。"
                ),
            })
            session_num += 1

    return plan


# ── YouTube タイトルとの連携 ────────────────────────────────────────────────────

def load_title_suggestions() -> list[dict]:
    path = os.path.join(DIR_MARKET, "title_suggestions.json")
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return data.get("titles", [])


def match_titles_to_presets(presets: list[dict], titles: list[dict]) -> dict[str, list[str]]:
    """プリセットのuse_caseに対応するYouTubeタイトル候補を紐付ける。"""
    mapping: dict[str, list[str]] = {p["id"]: [] for p in presets}
    for p in presets:
        for t in titles:
            if t.get("use_case") == p["use_case"]:
                mapping[p["id"]].append(t["title"])
    return mapping


# ── サマリー統計 ────────────────────────────────────────────────────────────────

def compute_summary(plan: list[dict]) -> dict:
    base_sessions    = sum(1 for s in plan if s["phase"] == "base_generation")
    extend_sessions  = sum(1 for s in plan if s["phase"] == "extend_to_loop_segment")
    video_edit_steps = sum(1 for s in plan if s["phase"] == "video_edit_loop")
    total_suno_clicks = sum(
        s.get("suno_clicks", 0)
        for s in plan if s["phase"] == "video_edit_loop"
    )
    # base生成分も加算（1プリセットにつき1クリック）
    total_suno_clicks_all = base_sessions + sum(
        s.get("extends_needed", 0)
        for s in plan if s["phase"] == "extend_to_loop_segment"
    )
    use_cases = list({s["use_case"] for s in plan})
    unique_bases = len({s["base_key"] for s in plan})

    return {
        "unique_styles":           unique_bases,
        "suno_generate_sessions":  base_sessions,
        "suno_extend_sessions":    extend_sessions,
        "total_suno_clicks":       total_suno_clicks_all,
        "video_edit_steps":        video_edit_steps,
        "use_cases_covered":       sorted(use_cases),
        "efficiency_note": (
            f"Sunoでの操作は合計 {total_suno_clicks_all} クリックのみ。"
            f" {unique_bases} スタイルのベースクリップを生成後、"
            f" 各 {extends_to_loop_segment()} 回 Extend して ~{PRACTICAL_LOOP_SEGMENT_MIN}分セグメントを作成。"
            f" あとは動画編集ソフトでループするだけで {video_edit_steps} 本の長尺動画が完成します。"
        ),
    }


# ── メイン ──────────────────────────────────────────────────────────────────────

def main() -> None:
    print("=" * 60)
    print("  Yamato Zen Relaxing — Suno Generation Optimizer")
    print(f"  {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}")
    print("=" * 60)

    os.makedirs(DIR_MARKET, exist_ok=True)

    # タイトル候補を読み込んで紐付け
    titles       = load_title_suggestions()
    title_map    = match_titles_to_presets(STYLE_PRESETS, titles)

    # 生成プランを構築
    plan = build_generation_plan(STYLE_PRESETS)

    # プリセット情報にタイトル候補を追加
    presets_with_titles = []
    for p in STYLE_PRESETS:
        entry = dict(p)
        entry["matched_yt_titles"] = title_map.get(p["id"], [])[:4]  # 最大4候補
        presets_with_titles.append(entry)

    summary = compute_summary(plan)

    output = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "summary":      summary,
        "style_presets": presets_with_titles,
        "generation_plan": plan,
        "usage_tips": [
            "1. SunoのStyle of Musicに style_tags をそのまま貼り付けてください。",
            "2. base_generation フェーズで2〜3バリエーションを生成し、最良のものを選択。",
            "3. 選んだクリップを Extend する際、同じ style_tags を維持すると音楽的一貫性が保たれます。",
            "4. extends_needed 回 Extend すれば target_duration に到達します。",
            "5. 同じ base_key のクリップは同一ベースから拡張できるため、再生成不要です。",
            "6. 長尺（3時間以上）は複数の短いセグメントを動画編集ソフトで結合する方が効率的です。",
        ],
    }

    out_path = os.path.join(DIR_MARKET, "suno_prompts.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print(f"\n  Saved {out_path} ({os.path.getsize(out_path):,} bytes)")

    # サマリーを表示
    print(f"\n  {summary['efficiency_note']}")
    print(f"\n  カバーする用途: {', '.join(summary['use_cases_covered'])}")
    print(f"\n  合計Sunoクリック数: {summary['total_suno_clicks']}")
    print("\n  生成プラン（セッション順）:")
    for step in plan:
        phase = step["phase"]
        if phase == "base_generation":
            print(f"\n  [{step['session']}] GENERATE  {step['preset_id']}")
            print(f"       スタイル: {step['style_tags'][:70]}...")
        elif phase == "extend_to_loop_segment":
            print(
                f"  [{step['session']}] EXTEND×{step['extends_needed']} "
                f"{step['preset_id']} → ~{step['segment_duration_min']}分セグメント"
            )
        else:
            print(
                f"  [{step['session']}] LOOP(動画編集) {step['preset_id']} "
                f"→ {step['target_duration']} ({step['loops_needed']}回ループ)"
            )

    print("\n✓ Suno最適化プラン生成完了。")
    print(f"  出力 → {out_path}")


if __name__ == "__main__":
    main()
