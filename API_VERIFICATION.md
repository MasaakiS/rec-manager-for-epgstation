# EPGStation API エンドポイント検証結果

## 検証日時
2024年

## EPGStationバージョン
- **Version**: 2.7.3
- **Docker Image**: chinachu/mirakurun (カスタムビルド)
- **Docker Compose**: docker-mirakurun-epgstation

## 検証済みエンドポイント

### ✅ 正常動作確認済み

#### 1. バージョン情報
- **エンドポイント**: `GET /api/version`
- **ステータス**: ✅ 正常動作
- **レスポンス**: `{"version": "2.7.3"}`

#### 2. 録画一覧取得
- **エンドポイント**: `GET /api/recorded`
- **ステータス**: ✅ 正常動作
- **メソッド**: GET
- **パラメータ**:
  - `offset`: 開始位置 (デフォルト: 0)
  - `limit`: 取得件数 (デフォルト: 100)
  - `isHalfWidth`: 半角文字で取得 (デフォルト: false)
- **レスポンス**: 録画データリスト + total件数
- **重要フィールド**:
  - `isProtected`: 保護状態（true/false）
  - `isEncoding`: エンコード中か（true/false）
  - `videoFiles`: ビデオファイル配列

#### 3. 録画削除
- **エンドポイント**: `DELETE /api/recorded/{id}`
- **ステータス**: ✅ 正常動作
- **メソッド**: DELETE
- **注意事項**: 保護されている録画は削除不可（403エラー）

#### 4. エンコード開始
- **エンドポイント**: `POST /api/recorded/{id}/encode`
- **ステータス**: ✅ 正常動作
- **メソッド**: POST
- **リクエストボディ**:
  ```json
  {
    "mode": "エンコードモード名",
    "isOutputTheOriginalDirectory": true,
    "removeOriginal": false
  }
  ```

#### 5. 保護設定 (修正済み)
- **エンドポイント**: `PUT /api/recorded/{id}/protect`
- **ステータス**: ✅ 正常動作
- **メソッド**: PUT (以前のPATCHから変更)
- **修正履歴**: 2024年にPATCHからPUTに修正

#### 6. 保護解除 (修正済み)
- **エンドポイント**: `DELETE /api/recorded/{id}/protect`
- **ステータス**: ✅ 正常動作
- **メソッド**: DELETE
- **修正履歴**: 2024年に新規追加（以前は専用エンドポイントなし）

#### 7. 設定情報取得
- **エンドポイント**: `GET /api/config`
- **ステータス**: ✅ 正常動作
- **用途**: エンコードモード一覧、ストリーミング設定などを取得
- **主要フィールド**:
  - `encode`: エンコードモード配列
  - `recorded`: 録画ディレクトリ配列
  - `broadcast`: 放送波情報（GR/BS/CS/SKY）

#### 8. チャンネル一覧取得
- **エンドポイント**: `GET /api/channels`
- **ステータス**: ✅ 正常動作
- **レスポンス**: チャンネル情報配列

## 変更履歴

### 保護機能エンドポイントの変更
**変更日**: 2024年（EPGStation v2.x系）

#### 旧仕様（動作しない）
```http
PATCH /api/recorded/{id}
Content-Type: application/json

{
  "isProtected": true
}
```

#### 新仕様（正しい）
```http
# 保護設定
PUT /api/recorded/{id}/protect

# 保護解除
DELETE /api/recorded/{id}/protect
```

**理由**: RESTful APIの設計原則に従い、リソースの状態変更をより明確にするため専用エンドポイントに変更。

## カスタムエンドポイント（rec-manager-for-epgstation 独自）

このツールでは、EPGStation APIを複数回呼び出す処理をバックエンドで集約し、以下のカスタムエンドポイントを提供しています。

### 一括削除
- **エンドポイント**: `POST /api/recorded/batch-delete`
- **機能**: 複数の録画を一括削除
- **保護チェック**: 各録画の保護状態を事前確認
- **リクエストボディ**:
  ```json
  {
    "ids": [1, 2, 3]
  }
  ```

### 一括エンコード
- **エンドポイント**: `POST /api/recorded/batch-encode`
- **機能**: 複数の録画を一括エンコード
- **リクエストボディ**:
  ```json
  {
    "ids": [1, 2, 3],
    "mode": "H.264(vaapi)",
    "isOutputTheOriginalDirectory": true,
    "removeOriginal": false
  }
  ```

### 一括保護/保護解除
- **エンドポイント**: `POST /api/recorded/batch-protect`
- **機能**: 複数の録画を一括で保護/保護解除
- **リクエストボディ**:
  ```json
  {
    "ids": [1, 2, 3],
    "isProtected": true
  }
  ```

## 検証方法

### 1. バージョン確認
```bash
curl -s http://localhost:8888/api/version | python3 -m json.tool
```

### 2. 録画一覧確認
```bash
curl -s "http://localhost:8888/api/recorded?limit=1" | python3 -m json.tool
```

### 3. エンコードモード確認
```bash
curl -s http://localhost:8888/api/config | python3 -m json.tool | grep -A 10 '"encode"'
```

### 4. 保護機能確認
```bash
# 保護設定
curl -X PUT http://localhost:8888/api/recorded/1/protect

# 保護解除
curl -X DELETE http://localhost:8888/api/recorded/1/protect
```

## 既知の問題と対応

### 問題1: 保護状態が反映されない
**原因**: 古いPATCHメソッドを使用していた  
**対応**: PUT/DELETEメソッドに変更  
**実装日**: 2024年

### 問題2: 削除時に保護チェックがない
**原因**: 削除前の保護状態確認がなかった  
**対応**: 削除前にGETで保護状態を確認し、保護されている場合は403エラーを返す  
**実装日**: 2024年

## トラブルシューティング

### エンドポイント404エラー
1. EPGStationのバージョンを確認
   ```bash
   curl http://localhost:8888/api/version
   ```
2. docker-composeでEPGStationが起動しているか確認
   ```bash
   docker ps | grep epgstation
   ```

### 保護機能が動作しない
1. EPGStationのバージョンがv2.x以降か確認
2. PUT/DELETEメソッドを使用しているか確認
3. EPGStationのログを確認
   ```bash
   docker logs docker-mirakurun-epgstation-epgstation-1
   ```

## 結論

✅ **すべての主要エンドポイントが正常に動作しています**

- 録画一覧取得: ✅
- 録画削除: ✅
- エンコード: ✅
- 保護/保護解除: ✅ (修正済み)
- 設定情報: ✅
- チャンネル情報: ✅

**保護機能のエンドポイントのみ、PATCHからPUT/DELETEに変更する必要がありましたが、この修正は既に完了しています。**

その他のエンドポイントは初期実装から変更なく、正しく動作しています。

## 参考情報

- EPGStation GitHub: https://github.com/l3tnun/EPGStation
- EPGStation v2 ドキュメント: https://github.com/l3tnun/EPGStation/tree/v2
- Docker Mirakurun EPGStation: https://github.com/l3tnun/docker-mirakurun-epgstation
