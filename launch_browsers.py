#!/usr/bin/env python3
"""
Multi-tab browser launcher.
Opens all URLs listed in browser_config.json as tabs in a single Chrome window.

Usage:
    python launch_browsers.py
    python launch_browsers.py --config path/to/browser_config.json
"""

import json
import subprocess
import sys
import shutil
import argparse
from pathlib import Path


CHROME_CANDIDATES = {
    "linux": [
        "google-chrome",
        "google-chrome-stable",
        "chromium-browser",
        "chromium",
    ],
    "darwin": [
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    ],
    "win32": [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ],
}


def find_chrome() -> str:
    """Return the path to the Chrome executable, or raise if not found."""
    platform = sys.platform
    candidates = CHROME_CANDIDATES.get(platform, CHROME_CANDIDATES["linux"])

    for candidate in candidates:
        if Path(candidate).is_file():
            return candidate
        found = shutil.which(candidate)
        if found:
            return found

    raise FileNotFoundError(
        "Google Chrome が見つかりませんでした。\n"
        "Chrome をインストールするか、browser_config.json に "
        "\"chrome_path\" を追記してください。"
    )


def load_config(config_path: str) -> dict:
    """Load and validate the browser config JSON."""
    path = Path(config_path)
    if not path.exists():
        raise FileNotFoundError(f"設定ファイルが見つかりません: {config_path}")

    with open(path, encoding="utf-8") as f:
        config = json.load(f)

    urls = config.get("urls", [])
    if not urls:
        raise ValueError("browser_config.json に urls が1件も設定されていません。")

    return config


def launch(config: dict) -> None:
    """Launch Chrome with all URLs as tabs in a single window."""
    urls: list[str] = config["urls"]

    # Use explicit chrome_path if provided in config
    chrome = config.get("chrome_path") or find_chrome()

    print(f"Chrome: {chrome}")
    print(f"タブ数: {len(urls)}")
    for i, url in enumerate(urls, 1):
        print(f"  [{i}] {url}")

    # Passing multiple URLs to Chrome opens them as tabs in one window.
    # --new-window ensures a fresh window even if Chrome is already running.
    cmd = [chrome, "--new-window"] + urls
    subprocess.Popen(cmd)
    print("\nChrome を起動しました。")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="browser_config.json に記載された URL を Chrome の複数タブで一括起動します。"
    )
    parser.add_argument(
        "--config",
        default="browser_config.json",
        help="設定ファイルのパス (デフォルト: browser_config.json)",
    )
    args = parser.parse_args()

    try:
        config = load_config(args.config)
        launch(config)
    except (FileNotFoundError, ValueError) as e:
        print(f"エラー: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
