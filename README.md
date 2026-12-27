# rec-manager-for-epgstation（EPGStation 録画データ管理ツール）

`docker-mirakurun-epgstation`（EPGStation）の録画データを Web ブラウザから一覧表示・検索・番組名分析・動画再生・一括管理（削除 / エンコード / 保護）できる、非公式の連携 Web アプリケーションです。

![メイン画面（録画データ一覧・検索・ソート・一括管理）](docs/images/screenshot-main.png)

## 作成の背景

録画ファイルをファイルシステム上で直接操作して整理することも可能ですが、その場合 EPGStation のデータベース（DB）との整合性が合わなくなってしまう懸念がありました。

本ツールは、削除・エンコード・保護といった操作をすべて **EPGStation v2 API 経由** で実行することで、EPGStation の DB との整合性を保ったまま安全かつ効率的に録画データを検索・分析・一括整理できるようにするために作成しました。

```mermaid
flowchart LR
    Browser["Web ブラウザ"] <-->|"HTTP / REST API"| App["rec-manager-for-epgstation (Flask :5000)"]
    App <-->|"EPGStation v2 API (取得・削除・エンコード・保護・配信)"| EPG["EPGStation (:8888)"]
    EPG <--> DB["EPGStation DB / 録画ファイル"]
```

## GitHubリポジトリ

https://github.com/MasaakiS/rec-manager-for-epgstation

## 特徴

- 📺 **録画データ一覧表示**: 番組名・チャンネル・日時・録画時間・ファイルサイズ・形式・保護/エンコード状態、および総容量・選択容量を表示
- 🔍 **高度な番組名検索**: NFKC 正規化・放送フラグ（`[字][新][終]`等）除去・記号ゆれ吸収・ユーザー辞書のエイリアス連動検索に対応
- 📊 **柔軟な並び替え**: 一覧テーブルの**各列タイトルをクリック**して昇順/降順を切り替え可能（日時・番組名・チャンネル・時間・サイズ・形式・状態の7列、ドロップダウンとも双方向同期）
- 📈 **番組名分析（別ウィンドウ）**: 全録画データを「ユーザー辞書 → EPGStation予約ルール（連続ドラマ枠の作品別細分化対応） → 自動クラスタリング」の3段階で集計し、クリックでメイン画面に即座に絞り込み
- 📖 **ユーザー辞書管理**: 正規番組名・説明・別名エイリアスを Web UI から追加・編集・削除（分析画面からのワンクリック登録にも対応）
- ✅ **一括操作**: チェックボックス選択による一括削除（保護スキップ付き）・一括エンコード・一括保護/保護解除
- ▶️ **ブラウザ内動画再生**: エンコード済み MP4 の直接ストリーミング再生（Range 対応）、TS ファイルの MP4 プロキシ再生、4:3 系映像のアスペクト比自動補正、M3U プレイリスト出力に対応
- ⚙️ **自動設定検出**: EPGStation の `config.yml` から接続 URL を自動検出可能

## 画面イメージ

### 番組名分析ウィンドウ

全録画データを「📖 ユーザー辞書 → 📋 EPGStation 予約ルール（連続ドラマ枠は作品別に自動細分化） → 🔍 自動抽出」の3段階で集計し、クリックでメイン画面に即座に絞り込めます。辞書未登録の番組はその場からワンクリックで辞書へ追加できます。

![番組名分析ウィンドウ](docs/images/screenshot-analysis.png)

### ユーザー辞書管理

正規番組名・説明・別名（エイリアス）を Web UI から追加・編集・削除できます。別表記の番組タイトルを1つにまとめて分析・検索できるようになります。

![ユーザー辞書管理モーダル](docs/images/screenshot-user-dict.png)

> ※ スクリーンショット内の番組名・チャンネル名等はすべてサンプルデータです。

## 必要な環境

- Python 3.12 以上
- `docker-mirakurun-epgstation`（EPGStation v2 API）がインストール・起動されていること

## インストール

1. リポジトリのクローンとディレクトリ移動
```bash
git clone https://github.com/MasaakiS/rec-manager-for-epgstation.git
cd rec-manager-for-epgstation
```

2. 仮想環境の作成と依存パッケージのインストール（推奨）
```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

> 依存パッケージは `Flask`、`flask-cors`、`requests`、`PyYAML` のみです（外部形態素解析ライブラリは不要）。

3. 設定ファイルの作成と編集（必要に応じて）
```bash
cp config.json.example config.json
nano config.json
```

> `config.json` がない場合もデフォルト値（`http://localhost:8888` および `config.yml` 自動検出）で起動し、Web UI から保存すると自動生成されます。`config.json` と `user_dict.csv` は `.gitignore` の対象です。

`config.json` の設定例:
```json
{
  "epgstation_url": "http://localhost:8888",
  "api_version": "v2",
  "epgstation_config_path": "../docker-mirakurun-epgstation/epgstation/config/config.yml",
  "auto_detect_epgstation": true
}
```

- `epgstation_url`: EPGStation のベース URL（明示的に設定されている場合はこちらを優先）
- `epgstation_config_path`: EPGStation の `config.yml` パス（未指定時は典型的なパスから自動探索）
- `auto_detect_epgstation`: `epgstation_url` が未設定の場合に `config.yml` からポートを自動検出するフラグ

## 使い方

### 1. アプリケーションの起動

```bash
./venv/bin/python3 app.py
```

または起動スクリプトを使用:
```bash
./start.sh
```

### 2. Webブラウザでアクセス

ローカルからアクセスする場合:
```
http://localhost:5000
```

リモートからアクセスする場合:
```
http://<サーバーのIPアドレス>:5000
```

### 3. 基本操作

1. **EPGStation URL の設定**
   - 画面上部の入力欄に EPGStation の URL を入力し、「設定を保存」をクリック

2. **録画データの表示**
   - 起動時に録画データが一覧表示されます（「再読み込み」で最新化）
   - 画面上部に総件数・表示件数・選択件数・総容量・選択容量が表示されます

3. **番組の検索**
   - 検索ボックスに番組名を入力し、「検索」ボタンまたは Enter キーで実行
   - 全角/半角・放送フラグ・記号の表記ゆれを吸収して検索します
   - ユーザー辞書に登録した番組名または別名（エイリアス）で検索すると、紐づく全エイリアスも自動的に検索対象になります

4. **並び替え（ソート）**
   - **一覧テーブルの列タイトル**（番組名 / チャンネル / 日時 / 時間 / サイズ / 形式 / 状態）をクリックすると、その列で並び替えられます
   - 同じ列タイトルを再度クリックすると **昇順 (`▲`) ⇔ 降順 (`▼`)** が切り替わります
   - 上部の「並び替え」ドロップダウンからも選択でき、テーブルヘッダーの表示と双方向に同期します

5. **番組名分析（📊 番組名分析）**
   - 「📊 番組名分析」ボタンをクリックすると分析ウィンドウ（`analysis.html`）が開きます
   - すべての録画データを対象に、以下の3段階で番組名を抽出・集計します:
     1. **📖 辞書（優先度 3）**: `user_dict.csv` の正規名・エイリアスに一致
     2. **📋 ルール（優先度 2）**: EPGStation の予約ルールキーワードで分類。ただし `日曜劇場` や `火曜ドラマ` などの連続ドラマ枠ルール（または `枠名「作品名」` でシリーズ話数が主体の枠）は枠名で丸めず作品名ごとに自動細分化（`金曜ロードショー` や `NHKスペシャル` 等の単発枠は従来通り統合）
     3. **🔍 自動抽出（優先度 1）**: 放送タグ・ドラマ枠名・話数・サブタイトルを除去したうえで、共通接頭辞（LCP）および文字列類似度（0.78以上）でクラスタリング
   - 分析結果のカードをクリックすると、メイン画面の検索欄に番組名が反映され、該当録画を即座に絞り込めます
   - 辞書未登録の項目は「📖 辞書に追加」ボタンからワンクリックでユーザー辞書へ登録できます

6. **ユーザー辞書管理（📝 辞書を管理）**
   - 「📝 辞書を管理」モーダルから、正規番組名・説明・エイリアス（`|` または改行・読点区切り）を追加・編集・削除できます
   - 変更内容は `user_dict.csv` に保存され、番組名分析および検索に即時反映されます

7. **録画データの一括削除**
   - 削除したい録画のチェックボックスを選択（ヘッダーのチェックボックスで表示中の全件を選択可能）
   - 「選択した録画を削除」→ 確認ダイアログで「削除する」をクリック

8. **録画データの一括エンコード**
   - 対象の録画を選択し、「選択した録画をエンコード」をクリック
   - エンコードモード・出力先・元ファイル削除オプションを設定して「エンコード開始」をクリック

9. **録画データの一括保護 / 保護解除**
   - 対象の録画を選択し、「保護設定」から「保護する」または「保護解除」をクリック

10. **動画の再生**
    - 各行の「▶ 再生」ボタンをクリックするとブラウザ内のビデオプレーヤーが開きます
    - エンコード済みファイルがある場合は直接ストリーミング再生（Range 対応）、TS ファイルのみの場合は EPGStation の MP4 ストリーミングをプロキシ経由で再生します
    - 1440×1080i など 4:3 寄りのアスペクト比映像は表示幅を自動補正します

### 4. 注意事項

- ⚠️ 削除した録画データは復元できません
- 🔒 **保護されている録画は削除できません**。削除するには先に保護を解除してください
- 🚫 一括削除時、保護された録画は自動的にスキップされます
- 🎬 エンコード中の録画は選択できません
- 💾 エンコードプリセットは EPGStation 側の設定に依存します

## API エンドポイント

### 画面・静的ファイル
- `GET /` - メイン画面（`static/index.html`）
- `GET /analysis.html` - 番組名分析画面（`static/analysis.html`）
- `GET /js/<filename>` - JavaScript ファイル配信
- `GET /favicon.svg` - Favicon

### 設定関連
- `GET /api/config` - 現在の設定を取得
- `POST /api/config` - 設定を更新
- `GET /api/epgstation/version` - EPGStation のバージョン情報を取得

### 録画データ関連
- `GET /api/recorded` - 録画データ一覧を取得
- `DELETE /api/recorded/<id>` - 指定した録画を削除（保護チェック付き）
- `POST /api/recorded/batch-delete` - 複数の録画を一括削除

### エンコード関連
- `GET /api/encode/options` - エンコードモード一覧を取得
- `POST /api/recorded/<id>/encode` - 指定した録画をエンコード
- `POST /api/recorded/batch-encode` - 複数の録画を一括エンコード

### 保護機能関連
- `PUT /api/recorded/<id>/protect` - 指定した録画を保護
- `PUT /api/recorded/<id>/unprotect` - 指定した録画の保護を解除
- `POST /api/recorded/batch-protect` - 複数の録画を一括保護/保護解除

### ストリーミング・プロキシ関連
- `GET /api/recorded/<id>/stream` - 録画の再生情報取得 / ストリーミング配信（Range 対応）
- `GET /api/proxy/videos/<video_file_id>` - EPGStation ビデオファイル配信プロキシ（CORS 回避）
- `GET /api/proxy/streams/recorded/<video_file_id>/hls` - HLS ストリーミングプロキシ
- `GET /api/proxy/streams/recorded/<video_file_id>/mp4` - MP4 ストリーミングプロキシ（TS 再生用）
- `GET /api/recorded/<id>/playlist.m3u` - 外部プレーヤー（VLC 等）向け M3U プレイリスト生成

### 番組名分析・ユーザー辞書関連
- `GET /api/analyze/keywords` - 全録画の番組名分析を実行
- `GET /api/user_dict` - ユーザー辞書の全エントリを取得
- `POST /api/user_dict` - ユーザー辞書にエントリを追加（エイリアス対応）
- `PUT /api/user_dict` - ユーザー辞書の既存エントリを更新
- `DELETE /api/user_dict` - ユーザー辞書からエントリを削除

### その他
- `GET /api/channels` - チャンネル一覧を取得

## EPGStation API仕様

このツールは EPGStation v2 API を使用しています（v2.7.3 以降で動作確認済み）。

### 使用している EPGStation 側エンドポイント
- `GET /api/version` - バージョン情報
- `GET /api/recorded` / `GET /api/recorded/{id}` - 録画一覧・詳細（`isHalfWidth=false` 指定）
- `DELETE /api/recorded/{id}` - 録画削除
- `POST /api/recorded/{id}/encode` - エンコード開始
- `PUT /api/recorded/{id}/protect` - 保護設定
- `PUT /api/recorded/{id}/unprotect` - 保護解除
- `GET /api/rules` - 予約ルール一覧（番組名分析のルールマッチングに使用）
- `GET /api/config` - 設定情報（エンコードモード取得）
- `GET /api/channels` - チャンネル情報
- `GET /api/videos/{videoFileId}` - ビデオファイル直接配信
- `GET /api/streams/recorded/{videoFileId}/mp4` - MP4 ストリーミング配信
- `GET /api/streams/recorded/{videoFileId}/hls` - HLS ストリーミング配信

## トラブルシューティング

### 録画データが表示されない

1. EPGStation が起動しているか確認
```bash
cd ../docker-mirakurun-epgstation
docker compose ps
```

2. EPGStation URL が正しいか確認（デフォルト: `http://localhost:8888`）
3. EPGStation のログを確認
```bash
docker compose logs epgstation
```

### 接続エラーが発生する

- ファイアウォールや Tailscale / VPN 等のネットワーク設定を確認
- EPGStation の API アクセス設定を確認

### 削除・エンコードに失敗する

- 保護状態が有効になっていないか確認（保護中は削除不可）
- EPGStation 側のファイルパーミッション・エンコードプリセット設定・ディスク空き容量を確認

## ファイル構成

```text
rec-manager-for-epgstation/
├── app.py                   # Flask アプリケーション（バックエンド API・番組名分析ロジック）
├── config.json.example      # アプリケーション設定ファイルのテンプレート（config.json にコピーして使用）
├── user_dict.csv.example    # ユーザー辞書のテンプレート（user_dict.csv は Web UI からも自動作成）
├── requirements.txt         # Python パッケージ依存関係
├── start.sh                 # 起動スクリプト
├── LICENSE                  # ライセンス（MIT）
├── README.md                # このファイル
├── docs/
│   └── images/              # README 用スクリーンショット画像
└── static/
    ├── index.html           # メイン画面（録画一覧・操作 UI・辞書管理モーダル）
    ├── analysis.html        # 番組名分析ウィンドウ
    ├── favicon.svg          # Favicon
    └── js/
        ├── main.js          # メイン画面ロジック（検索・ソート・再生・一括操作・辞書管理）
        ├── analysis.js      # 番組名分析ウィンドウロジック
        └── common.js        # 共通ユーティリティ（HTML エスケープ・サイズ整形・通知等）
```

## 開発者向け情報

### カスタマイズ

- メイン UI / スタイル: `static/index.html`、`static/js/main.js`
- 番組名分析 UI: `static/analysis.html`、`static/js/analysis.js`
- バックエンド API・番組名抽出/クラスタリング: `app.py`
- ユーザー辞書データ: `user_dict.csv`
- デフォルト接続設定: `config.json`

### デバッグモード

`app.py` の起動設定は本番運用を想定して `debug=False` になっています。開発時に自動リロードが必要な場合は一時的に `debug=True` に変更してください。

## セキュリティに関する注意

- このツールは認証機能を持ちません
- 外部ネットワークに公開する場合は、リバースプロキシ（nginx 等）や VPN（Tailscale 等）でアクセス制御・認証を設定することを推奨します
- EPGStation API へのアクセスも適切に保護してください

## ライセンス

MIT License

## 参考リンク

- [EPGStation GitHub](https://github.com/l3tnun/EPGStation)
- [docker-mirakurun-epgstation](https://github.com/l3tnun/docker-mirakurun-epgstation)

## 更新履歴

- **2026-12-13**: 一覧ソート強化・番組名分析のドラマ枠細分化
  - 録画一覧テーブルの列タイトル（番組名・チャンネル・日時・時間・サイズ・形式・状態）クリックによる昇順/降順ソート切り替えを追加（ドロップダウンと双方向同期）
  - 番組名分析にて `日曜劇場`・`火曜ドラマ` 等の連続ドラマ枠を枠名でまとめず作品名ごとに自動細分化するように改善
- **2026-12-12**: 番組名分析・ユーザー辞書機能の大幅強化
  - ユーザー辞書をエイリアス（別名）対応・編集機能付きに拡張し、検索時のエイリアス連動に対応
  - 番組名分析を「ユーザー辞書 → EPGStation 予約ルール → 抽出名・LCP・類似度クラスタリング」の3段階方式へ刷新し、ページングによる全録画分析に対応
  - 分析ウィンドウに種別フィルタ（辞書/ルール/自動抽出）およびワンクリック辞書登録モーダルを追加
- **2026-08-08**: 動画再生時の表示比率調整を追加
  - 4:3 寄りの映像（1440×1080i 等）再生時に横幅を拡張して自然な表示になるように調整
  - 再生モーダル内でのオーバーフロー設定を調整
- **2026-01**: 再生・一覧表示・検索・分析機能の拡充
  - TS ファイルの MP4 プロキシ再生、HLS プロキシ、M3U プレイリスト生成、Range リクエスト対応を追加
  - 保護解除 API エンドポイント（`PUT /api/recorded/{id}/unprotect`）を修正
  - 録画時間・ファイル形式・総容量/選択容量表示を追加
  - 検索時の NFKC 正規化・放送フラグ除去・記号統一を実装
  - 番組名分析ウィンドウの分離とユーザー辞書機能を追加
- **2026-01-01**: 初版リリース
  - 録画データ一覧表示、番組名検索、ソート、一括削除・エンコード・保護機能、基本 Web インターフェース
