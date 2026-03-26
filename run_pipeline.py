#!/usr/bin/env python3
"""
run_pipeline.py — One-command analysis pipeline for Yamato Zen Relaxing.

実行順序:
  Step 1: collect_data.py  — YouTube API からデータ取得
  Step 2: analyze.py       — タグ抽出・トレンド分析・レポート生成
  Step 3: export_sheets.py — CSV スプレッドシート出力

使い方:
  python run_pipeline.py             # 全ステップ実行
  python run_pipeline.py --analyze   # 分析+出力のみ (データ収集スキップ)
  python run_pipeline.py --export    # CSV出力のみ
  python run_pipeline.py --dry-run   # 実行せずに手順を表示
"""

import argparse
import subprocess
import sys
import time
from datetime import datetime, timezone

STEPS = [
    ("collect", "collect_data.py",  "データ収集 (YouTube API)"),
    ("analyze", "analyze.py",       "分析エンジン"),
    ("export",  "export_sheets.py", "スプレッドシート出力"),
]


def run_step(script: str, label: str, dry_run: bool = False) -> bool:
    print(f"\n{'='*60}")
    print(f"  ▶ {label}")
    print(f"    python {script}")
    print(f"{'='*60}")

    if dry_run:
        print("  [dry-run] スキップ")
        return True

    start = time.time()
    result = subprocess.run(
        [sys.executable, script],
        capture_output=False,
        text=True
    )
    elapsed = time.time() - start

    if result.returncode != 0:
        print(f"\n  [ERROR] {script} が終了コード {result.returncode} で失敗しました")
        return False

    print(f"\n  完了 ({elapsed:.1f}秒)")
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description="Yamato Zen Relaxing — 分析パイプライン")
    parser.add_argument("--collect",  action="store_true", help="データ収集のみ")
    parser.add_argument("--analyze",  action="store_true", help="分析+出力のみ (収集スキップ)")
    parser.add_argument("--export",   action="store_true", help="CSV出力のみ")
    parser.add_argument("--dry-run",  action="store_true", help="実行せずに手順を表示")
    args = parser.parse_args()

    # どのステップを実行するか決定
    if args.collect:
        steps_to_run = ["collect"]
    elif args.analyze:
        steps_to_run = ["analyze", "export"]
    elif args.export:
        steps_to_run = ["export"]
    else:
        steps_to_run = ["collect", "analyze", "export"]

    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    print(f"\n{'#'*60}")
    print(f"  Yamato Zen Relaxing — 分析パイプライン")
    print(f"  実行開始: {now}")
    print(f"  ステップ: {' → '.join(steps_to_run)}")
    print(f"{'#'*60}")

    total_start = time.time()
    success_count = 0

    for key, script, label in STEPS:
        if key not in steps_to_run:
            continue
        ok = run_step(script, label, dry_run=args.dry_run)
        if ok:
            success_count += 1
        else:
            print(f"\n  パイプラインを中断しました ({key} ステップで失敗)")
            sys.exit(1)

    total = time.time() - total_start
    print(f"\n{'#'*60}")
    print(f"  ✓ 全ステップ完了 ({success_count}/{len(steps_to_run)})")
    print(f"  総所要時間: {total:.1f}秒")
    print(f"{'#'*60}")
    print()
    print("  出力ファイル:")
    print("    sheets/01_competitor_overview.csv  ← 競合チャンネル一覧")
    print("    sheets/02_top_videos.csv           ← 再生数上位動画")
    print("    sheets/03_tag_analysis.csv         ← タグ分析")
    print("    sheets/04_title_suggestions.csv    ← タイトル案")
    print("    sheets/05_own_channel.csv          ← 自チャンネル診断")
    print("    sheets/06_market_summary.csv       ← 市場サマリー")
    print("    sheets/07_duration_distribution.csv ← 動画尺の分布")
    print()
    print("  Googleスプレッドシートへのインポート手順:")
    print("    1. sheets/ フォルダのCSVファイルをGoogleドライブにアップロード")
    print("    2. ファイルを右クリック → 「アプリで開く」→「Googleスプレッドシート」")
    print("    または:")
    print("    1. 新規スプレッドシートを開く")
    print("    2. ファイル → インポート → アップロード → CSVを選択")


if __name__ == "__main__":
    main()
