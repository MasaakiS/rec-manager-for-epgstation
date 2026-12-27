#!/bin/bash

# EPGStation 録画データ管理ツール 起動スクリプト

echo "=========================================="
echo "EPGStation 録画データ管理ツール"
echo "=========================================="

# Pythonのバージョンチェック（3.12以上必須）
if ! command -v python3 &> /dev/null; then
    echo "エラー: Python 3.12 以上がインストールされていません"
    exit 1
fi

echo "Python バージョン: $(python3 --version)"

if ! python3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)"; then
    echo "エラー: Python 3.12 以上が必要です（現在: $(python3 --version)）"
    exit 1
fi

# 依存パッケージのインストール確認
if [ ! -d "venv" ]; then
    echo ""
    echo "仮想環境が見つかりません。作成しますか？ (y/n)"
    read -r answer
    if [ "$answer" = "y" ]; then
        echo "仮想環境を作成中..."
        python3 -m venv venv
        echo "依存パッケージをインストール中..."
        source venv/bin/activate
        pip install -r requirements.txt
    else
        echo "依存パッケージをインストール中..."
        pip install -r requirements.txt
    fi
else
    echo "仮想環境を有効化中..."
    source venv/bin/activate
fi

echo ""
echo "アプリケーションを起動します..."
echo "ブラウザで http://localhost:5000 にアクセスしてください"
echo "終了するには Ctrl+C を押してください"
echo "=========================================="
echo ""

# アプリケーションの起動
python3 app.py
