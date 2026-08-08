# EPGStation 録画データ管理ツール

docker-mirakurun-epgstationの録画データを一覧表示・削除管理するWebアプリケーションです。

## GitHubリポジトリ

https://github.com/MasaakiS/RecManager

## 特徴

- 📺 録画データの一覧表示
- 🔍 番組名による検索機能
- 📊 複数条件でのソート機能（日時、名前、サイズ、チャンネル）
- ✅ チェックボックスによる選択
- 🗑️ 選択した録画データの一括削除
- 🎬 選択した録画データの一括エンコード
- 🔒 選択した録画データの一括保護/保護解除
- ▶️ ブラウザ内での動画再生機能
- 🌐 Webブラウザから簡単操作
- 🎨 モダンでレスポンシブなUI

## 必要な環境

- Python 3.7以上
- docker-mirakurun-epgstation がインストール・起動されていること

## インストール

1. このディレクトリに移動
```bash
cd /home/hogehoge/RecManager
```

2. 必要なPythonパッケージをインストール
```bash
pip install -r requirements.txt
```

3. 設定ファイルの編集（必要に応じて）
```bash
nano config.json
```

`config.json` の内容:
```json
{
  "epgstation_url": "http://localhost:8888",
  "api_version": "v2"
}
```

EPGStationが別のホストやポートで動作している場合は、`epgstation_url` を適切に変更してください。

## 使い方

### 1. アプリケーションの起動

```bash
python3 app.py
```

または、起動スクリプトを使用:
```bash
./start.sh
```

### 2. Webブラウザでアクセス

ブラウザで以下のURLにアクセス:
```
http://localhost:5000
```

リモートからアクセスする場合:
```
http://<サーバーのIPアドレス>:5000
```

### 3. 基本操作

1. **EPGStation URLの設定**
   - 画面上部の入力欄にEPGStationのURLを入力
   - 「設定を保存」ボタンをクリック

2. **録画データの表示**
   - 自動的に録画データが一覧表示されます
   - 「再読み込み」ボタンで最新のデータを取得

3. **番組の検索**
   - 検索ボックスに番組名を入力
   - 「検索」ボタンまたはEnterキーで検索実行
   - 「クリア」ボタンで検索をリセット

4. **並び替え**
   - 「並び替え」ドロップダウンから条件を選択
   - 録画日時、番組名、サイズ、チャンネルで並び替え可能

5. **録画データの削除**
   - 削除したい録画のチェックボックスをオンにする
   - 「すべて選択」ボタンで表示中の全録画を選択可能
   - 「選択した録画を削除」ボタンをクリック
   - 確認ダイアログで「削除する」をクリック

6. **録画データのエンコード**
   - エンコードしたい録画のチェックボックスをオンにする
   - 「選択した録画をエンコード」ボタンをクリック
   - エンコードモードを選択
   - オプション（出力先、元ファイル削除）を設定
   - 「エンコード開始」ボタンをクリック

7. **録画データの保護設定**
   - 保護設定を変更したい録画のチェックボックスをオンにする
   - 「保護設定」ボタンをクリック
   - 「保護する」または「保護解除」ボタンをクリック
   - 保護された録画は誤削除を防ぐことができます

8. **動画の再生**
   - 各録画の「▶ 再生」ボタンをクリック
   - ブラウザ内のビデオプレーヤーで録画を視聴
   - 動画プレーヤーには再生/一時停止、シーク、音量調整などの標準機能が含まれます
   - プレーヤー右上の「×」ボタンで閉じる

### 4. 注意事項

- ⚠️ 削除した録画データは復元できません
- 🔒 **保護されている録画は削除できません**。削除するには先に保護を解除してください
- 🎬 エンコード中の録画は選択できません
- 💾 エンコード設定はEPGStationの設定ファイルに依存します
- 🔄 エンコード・保護設定実行後、録画データは再読み込みされます
- 🛡️ 保護機能はEPGStationの保護状態を変更します
- 🚫 一括削除時、保護された録画は自動的にスキップされます
- ▶️ 動画再生にはEPGStationのストリーミングAPIを使用します

## API エンドポイント

このツールは以下のAPIエンドポイントを提供します:

### 設定関連
- `GET /api/config` - 現在の設定を取得
- `POST /api/config` - 設定を更新
- `GET /api/epgstation/version` - EPGStationのバージョン情報を取得

### 録画データ関連
- `GET /api/recorded` - 録画データ一覧を取得
- `DELETE /api/recorded/<id>` - 指定した録画を削除
- `POST /api/recorded/batch-delete` - 複数の録画を一括削除

### エンコード関連
- `GET /api/encode/options` - エンコードモード一覧を取得
- `POST /api/recorded/<id>/encode` - 指定した録画をエンコード
- `POST /api/recorded/batch-encode` - 複数の録画を一括エンコード

### 保護機能関連
- `PUT /api/recorded/<id>/protect` - 指定した録画を保護
- `PUT /api/recorded/<id>/unprotect` - 指定した録画の保護を解除
- `POST /api/recorded/batch-protect` - 複数の録画を一括保護/保護解除

### その他
- `GET /api/channels` - チャンネル一覧を取得

## EPGStation API仕様

このツールはEPGStation v2 APIを使用しています。

### EPGStation側のエンドポイント
- `GET /api/version` - バージョン情報
- `GET /api/recorded` - 録画一覧
- `DELETE /api/recorded/{id}` - 録画削除
- `POST /api/recorded/{id}/encode` - エンコード開始
- `PUT /api/recorded/{id}/protect` - 保護設定
- `DELETE /api/recorded/{id}/protect` - 保護解除
- `GET /api/config` - 設定情報（エンコードモード含む）
- `GET /api/channels` - チャンネル情報

> **注意**: EPGStation v2.7.3以降で動作確認済み。保護機能はPUT/DELETEメソッドを使用します。
- `POST /api/recorded/batch-delete` - 複数の録画を一括削除
- `GET /api/channels` - チャンネル一覧を取得
- `GET /api/encode/options` - エンコードオプションを取得
- `POST /api/recorded/<id>/encode` - 指定した録画をエンコード
- `POST /api/recorded/batch-encode` - 複数の録画を一括エンコード
- `PUT /api/recorded/<id>/protect` - 指定した録画を保護
- `PUT /api/recorded/<id>/unprotect` - 指定した録画の保護を解除
- `POST /api/recorded/batch-protect` - 複数の録画を一括保護/保護解除

## トラブルシューティング

### 録画データが表示されない

1. EPGStationが起動しているか確認
```bash
cd ../docker-mirakurun-epgstation
docker-compose ps
```

2. EPGStation URLが正しいか確認
   - デフォルト: `http://localhost:8888`
   - docker-compose.ymlで別のポートを指定している場合は変更が必要

3. EPGStationのログを確認
```bash
cd ../docker-mirakurun-epgstation
docker-compose logs epgstation
```

### 接続エラーが発生する

- ファイアウォールの設定を確認
- EPGStationのAPIアクセス設定を確認
- ネットワーク接続を確認

### 削除に失敗する

- EPGStationのAPIが削除を許可しているか確認
- 録画ファイルのパーミッションを確認
- EPGStationのログでエラー詳細を確認

### エンコードが開始されない

- EPGStationのエンコード設定を確認（config.yml）
- エンコード用のプリセット（モード）が正しく設定されているか確認
- エンコードキューの状態を確認
- ディスク容量を確認

## ファイル構成

```
RecManager/
├── app.py              # Flaskアプリケーション（バックエンド）
├── config.json         # 設定ファイル
├── requirements.txt    # Pythonパッケージ依存関係
├── start.sh           # 起動スクリプト
├── README.md          # このファイル
└── static/
    └── index.html     # Webインターフェース（フロントエンド）
```

## 開発者向け情報

### カスタマイズ

- UIのカスタマイズ: `static/index.html` を編集
- APIの追加・変更: `app.py` を編集
- デフォルト設定の変更: `config.json` を編集

### デバッグモード

`app.py` の最後の行で `debug=True` が設定されているため、コードの変更は自動的に反映されます。

本番環境では `debug=False` に変更することを推奨します。

## セキュリティに関する注意

- このツールは認証機能を持ちません
- 外部ネットワークに公開する場合は、リバースプロキシ（nginx等）で認証を設定することを推奨します
- EPGStation APIへのアクセスも適切に保護してください

## ライセンス

MIT License

## 参考リンク

- [EPGStation GitHub](https://github.com/l3tnun/EPGStation)
- [docker-mirakurun-epgstation](https://github.com/l3tnun/docker-mirakurun-epgstation)

## Gitリポジトリのセットアップ

このプロジェクトをGitで管理するには:

```bash
cd /home/hogehoge/RecManager

# Gitリポジトリを初期化
git init

# リモートリポジトリを追加
git remote add origin https://github.com/MasaakiS/RecManager.git

# ファイルをステージング
git add .

# 初回コミット
git commit -m "Initial commit: EPGStation recording manager"

# GitHubにプッシュ
git push -u origin main
```

## 更新履歴

- 2026-08-08: 動画再生時の表示比率調整を追加
  - 4:3寄りの映像を再生時に横幅を拡張して表示するように変更
  - 1440×1080i などのような 4:3 系ピクセル比の映像でも、より自然な表示になるように調整
  - 再生モーダル内でのレイアウト崩れを防ぐため、ビデオ表示領域のオーバーフロー設定を調整

- 2026-01-01: 初版リリース
  - 録画データ一覧表示機能
  - 録画データ削除機能
  - 録画データエンコード機能
  - 録画データ保護/保護解除機能
  - 番組名検索機能
  - ソート機能（日時、名前、サイズ、チャンネル）
  - ファイルサイズ表示の改善
  - Webインターフェース
