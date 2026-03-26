#!/bin/bash
# ダブルクリックで複数タブを一括起動するランチャー
# このファイルをダブルクリックするだけで実行できます

# このスクリプトが置かれているフォルダに移動
cd "$(dirname "$0")"

# Pythonが存在するか確認し、起動
if command -v python3 &>/dev/null; then
    python3 launch_browsers.py --config browser_config.json
else
    osascript -e 'display alert "エラー" message "Python3 がインストールされていません。\nhttps://www.python.org からインストールしてください。"'
    exit 1
fi
