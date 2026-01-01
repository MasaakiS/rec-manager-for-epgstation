#!/usr/bin/env python3
"""
EPGStation 録画データ管理ツール
docker-mirakurun-epgstationの録画データを一覧表示・削除するWebアプリケーション
"""

from flask import Flask, render_template, jsonify, request, send_from_directory, Response, stream_with_context
from flask_cors import CORS
import requests
import json
import os
from typing import List, Dict, Any

app = Flask(__name__)
CORS(app)

# 設定ファイルの読み込み
CONFIG_FILE = 'config.json'

def load_config() -> Dict[str, Any]:
    """設定ファイルを読み込む"""
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {
        'epgstation_url': 'http://localhost:8888',
        'api_version': 'v2'
    }

def save_config(config: Dict[str, Any]) -> None:
    """設定ファイルを保存する"""
    with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
        json.dump(config, f, ensure_ascii=False, indent=2)

config = load_config()

@app.route('/')
def index():
    """メインページを表示"""
    return send_from_directory('static', 'index.html')

@app.route('/api/config', methods=['GET'])
def get_config():
    """現在の設定を取得"""
    return jsonify(config)

@app.route('/api/config', methods=['POST'])
def update_config():
    """設定を更新"""
    global config
    data = request.json
    if 'epgstation_url' in data:
        config['epgstation_url'] = data['epgstation_url'].rstrip('/')
    if 'api_version' in data:
        config['api_version'] = data['api_version']
    save_config(config)
    return jsonify({'status': 'ok', 'config': config})

@app.route('/api/epgstation/version', methods=['GET'])
def get_epgstation_version():
    """EPGStationのバージョン情報を取得"""
    try:
        # バージョン情報を取得
        api_url = f"{config['epgstation_url']}/api/version"
        response = requests.get(api_url, timeout=10)
        response.raise_for_status()
        version_info = response.json()
        print(f"EPGStationバージョン: {version_info}")
        
        return jsonify({
            'status': 'ok',
            'version': version_info
        })
    except Exception as e:
        print(f"バージョン取得エラー: {str(e)}")
        return jsonify({
            'status': 'error',
            'message': f'バージョン情報取得エラー: {str(e)}'
        }), 500

@app.route('/api/recorded', methods=['GET'])
def get_recorded_list():
    """録画済み番組の一覧を取得"""
    try:
        # パラメータの取得
        offset = request.args.get('offset', 0, type=int)
        limit = request.args.get('limit', 100, type=int)
        is_half_width = request.args.get('isHalfWidth', 'false').lower() == 'true'
        
        # EPGStation APIにリクエスト
        api_url = f"{config['epgstation_url']}/api/recorded"
        params = {
            'offset': offset,
            'limit': limit,
            'isHalfWidth': is_half_width
        }
        
        print(f"録画一覧取得: {api_url}")
        response = requests.get(api_url, params=params, timeout=10)
        response.raise_for_status()
        
        data = response.json()
        
        # デバッグ: 最初の1件を出力
        if data.get('records') and len(data['records']) > 0:
            print(f"サンプル録画データ: {data['records'][0]}")
        
        # レスポンスデータを整形
        recorded_list = []
        for item in data.get('records', []):
            recorded_list.append({
                'id': item.get('id'),
                'name': item.get('name', '不明'),
                'description': item.get('description', ''),
                'extended': item.get('extended', ''),
                'genre1': item.get('genre1'),
                'genre2': item.get('genre2'),
                'channelId': item.get('channelId'),
                'channelName': item.get('channelName', ''),
                'startAt': item.get('startAt'),
                'endAt': item.get('endAt'),
                'duration': item.get('duration'),
                'fileSize': item.get('fileSize'),
                'videoFiles': item.get('videoFiles', []),
                'isEncoding': item.get('isEncoding', False),
                'isProtected': item.get('isProtected', False)
            })
        
        return jsonify({
            'status': 'ok',
            'total': data.get('total', 0),
            'records': recorded_list
        })
        
    except requests.exceptions.RequestException as e:
        return jsonify({
            'status': 'error',
            'message': f'EPGStationへの接続エラー: {str(e)}'
        }), 500
    except Exception as e:
        return jsonify({
            'status': 'error',
            'message': f'エラーが発生しました: {str(e)}'
        }), 500

@app.route('/api/recorded/<int:recorded_id>', methods=['DELETE'])
def delete_recorded(recorded_id: int):
    """録画済み番組を削除"""
    try:
        # 保護状態を確認
        check_url = f"{config['epgstation_url']}/api/recorded/{recorded_id}"
        check_response = requests.get(check_url, timeout=10)
        check_response.raise_for_status()
        
        recorded_info = check_response.json()
        if recorded_info.get('isProtected', False):
            return jsonify({
                'status': 'error',
                'message': f'録画ID {recorded_id} は保護されているため削除できません。先に保護を解除してください。',
                'is_protected': True
            }), 403
        
        api_url = f"{config['epgstation_url']}/api/recorded/{recorded_id}"
        
        response = requests.delete(api_url, timeout=10)
        response.raise_for_status()
        
        return jsonify({
            'status': 'ok',
            'message': f'録画ID {recorded_id} を削除しました'
        })
        
    except requests.exceptions.RequestException as e:
        return jsonify({
            'status': 'error',
            'message': f'削除エラー: {str(e)}'
        }), 500
    except Exception as e:
        return jsonify({
            'status': 'error',
            'message': f'エラーが発生しました: {str(e)}'
        }), 500

@app.route('/api/recorded/batch-delete', methods=['POST'])
def batch_delete_recorded():
    """複数の録画済み番組を一括削除"""
    try:
        data = request.json
        ids = data.get('ids', [])
        
        if not ids:
            return jsonify({
                'status': 'error',
                'message': '削除対象のIDが指定されていません'
            }), 400
        
        results = []
        success_count = 0
        error_count = 0
        protected_count = 0
        protected_ids = []
        
        for recorded_id in ids:
            try:
                # 保護状態を確認
                check_url = f"{config['epgstation_url']}/api/recorded/{recorded_id}"
                check_response = requests.get(check_url, timeout=10)
                check_response.raise_for_status()
                
                recorded_info = check_response.json()
                if recorded_info.get('isProtected', False):
                    results.append({
                        'id': recorded_id,
                        'status': 'protected',
                        'message': '保護されているため削除できません'
                    })
                    protected_count += 1
                    protected_ids.append({
                        'id': recorded_id,
                        'name': recorded_info.get('name', '不明')
                    })
                    continue
                
                api_url = f"{config['epgstation_url']}/api/recorded/{recorded_id}"
                response = requests.delete(api_url, timeout=10)
                response.raise_for_status()
                results.append({
                    'id': recorded_id,
                    'status': 'success'
                })
                success_count += 1
            except Exception as e:
                results.append({
                    'id': recorded_id,
                    'status': 'error',
                    'message': str(e)
                })
                error_count += 1
        
        return jsonify({
            'status': 'ok',
            'success_count': success_count,
            'error_count': error_count,
            'protected_count': protected_count,
            'protected_ids': protected_ids,
            'results': results
        })
        
    except Exception as e:
        return jsonify({
            'status': 'error',
            'message': f'エラーが発生しました: {str(e)}'
        }), 500

@app.route('/api/channels', methods=['GET'])
def get_channels():
    """チャンネル一覧を取得"""
    try:
        api_url = f"{config['epgstation_url']}/api/channels"
        response = requests.get(api_url, timeout=10)
        response.raise_for_status()
        
        return jsonify({
            'status': 'ok',
            'channels': response.json()
        })
        
    except requests.exceptions.RequestException as e:
        return jsonify({
            'status': 'error',
            'message': f'チャンネル情報取得エラー: {str(e)}'
        }), 500

@app.route('/api/encode/options', methods=['GET'])
def get_encode_options():
    """エンコードオプションを取得"""
    try:
        api_url = f"{config['epgstation_url']}/api/config"
        response = requests.get(api_url, timeout=10)
        response.raise_for_status()
        
        config_data = response.json()
        encode_options = config_data.get('encode', [])
        
        return jsonify({
            'status': 'ok',
            'options': encode_options
        })
        
    except requests.exceptions.RequestException as e:
        return jsonify({
            'status': 'error',
            'message': f'エンコードオプション取得エラー: {str(e)}'
        }), 500

@app.route('/api/recorded/<int:recorded_id>/encode', methods=['POST'])
def encode_recorded(recorded_id: int):
    """録画済み番組をエンコード"""
    try:
        data = request.json
        encode_mode = data.get('mode')
        
        if not encode_mode:
            return jsonify({
                'status': 'error',
                'message': 'エンコードモードが指定されていません'
            }), 400
        
        api_url = f"{config['epgstation_url']}/api/recorded/{recorded_id}/encode"
        payload = {
            'mode': encode_mode,
            'isOutputTheOriginalDirectory': data.get('isOutputTheOriginalDirectory', True),
            'removeOriginal': data.get('removeOriginal', False)
        }
        
        response = requests.post(api_url, json=payload, timeout=10)
        response.raise_for_status()
        
        return jsonify({
            'status': 'ok',
            'message': f'録画ID {recorded_id} のエンコードを開始しました'
        })
        
    except requests.exceptions.RequestException as e:
        return jsonify({
            'status': 'error',
            'message': f'エンコードエラー: {str(e)}'
        }), 500
    except Exception as e:
        return jsonify({
            'status': 'error',
            'message': f'エラーが発生しました: {str(e)}'
        }), 500

@app.route('/api/recorded/batch-encode', methods=['POST'])
def batch_encode_recorded():
    """複数の録画済み番組を一括エンコード"""
    try:
        data = request.json
        ids = data.get('ids', [])
        encode_mode = data.get('mode')
        
        if not ids:
            return jsonify({
                'status': 'error',
                'message': 'エンコード対象のIDが指定されていません'
            }), 400
        
        if not encode_mode:
            return jsonify({
                'status': 'error',
                'message': 'エンコードモードが指定されていません'
            }), 400
        
        results = []
        success_count = 0
        error_count = 0
        
        for recorded_id in ids:
            try:
                api_url = f"{config['epgstation_url']}/api/recorded/{recorded_id}/encode"
                payload = {
                    'mode': encode_mode,
                    'isOutputTheOriginalDirectory': data.get('isOutputTheOriginalDirectory', True),
                    'removeOriginal': data.get('removeOriginal', False)
                }
                response = requests.post(api_url, json=payload, timeout=10)
                response.raise_for_status()
                results.append({
                    'id': recorded_id,
                    'status': 'success'
                })
                success_count += 1
            except Exception as e:
                results.append({
                    'id': recorded_id,
                    'status': 'error',
                    'message': str(e)
                })
                error_count += 1
        
        return jsonify({
            'status': 'ok',
            'success_count': success_count,
            'error_count': error_count,
            'results': results
        })
        
    except Exception as e:
        return jsonify({
            'status': 'error',
            'message': f'エラーが発生しました: {str(e)}'
        }), 500

@app.route('/api/recorded/<int:recorded_id>/protect', methods=['PUT'])
def protect_recorded(recorded_id: int):
    """録画済み番組を保護する"""
    try:
        api_url = f"{config['epgstation_url']}/api/recorded/{recorded_id}/protect"
        
        print(f"保護リクエスト: URL={api_url}")
        response = requests.put(api_url, timeout=10)
        print(f"保護レスポンス: status={response.status_code}, body={response.text}")
        response.raise_for_status()
        
        return jsonify({
            'status': 'ok',
            'message': f'録画ID {recorded_id} を保護しました'
        })
        
    except requests.exceptions.RequestException as e:
        print(f"保護エラー: {str(e)}")
        return jsonify({
            'status': 'error',
            'message': f'保護エラー: {str(e)}'
        }), 500
    except Exception as e:
        print(f"保護エラー（その他）: {str(e)}")
        return jsonify({
            'status': 'error',
            'message': f'エラーが発生しました: {str(e)}'
        }), 500

@app.route('/api/recorded/<int:recorded_id>/unprotect', methods=['PUT'])
def unprotect_recorded(recorded_id: int):
    """録画済み番組の保護を解除する"""
    try:
        api_url = f"{config['epgstation_url']}/api/recorded/{recorded_id}/protect"
        
        print(f"保護解除リクエスト: URL={api_url}")
        response = requests.delete(api_url, timeout=10)
        print(f"保護解除レスポンス: status={response.status_code}, body={response.text}")
        response.raise_for_status()
        
        return jsonify({
            'status': 'ok',
            'message': f'録画ID {recorded_id} の保護を解除しました'
        })
        
    except requests.exceptions.RequestException as e:
        print(f"保護解除エラー: {str(e)}")
        return jsonify({
            'status': 'error',
            'message': f'保護解除エラー: {str(e)}'
        }), 500
    except Exception as e:
        print(f"保護解除エラー（その他）: {str(e)}")
        return jsonify({
            'status': 'error',
            'message': f'エラーが発生しました: {str(e)}'
        }), 500

@app.route('/api/recorded/batch-protect', methods=['POST'])
def batch_protect_recorded():
    """複数の録画済み番組を一括保護/保護解除"""
    try:
        data = request.json
        ids = data.get('ids', [])
        is_protected = data.get('isProtected', True)
        
        if not ids:
            return jsonify({
                'status': 'error',
                'message': '対象のIDが指定されていません'
            }), 400
        
        results = []
        success_count = 0
        error_count = 0
        
        for recorded_id in ids:
            try:
                api_url = f"{config['epgstation_url']}/api/recorded/{recorded_id}/protect"
                if is_protected:
                    response = requests.put(api_url, timeout=10)
                else:
                    response = requests.delete(api_url, timeout=10)
                print(f"一括保護 ID={recorded_id}: status={response.status_code}, body={response.text}")
                response.raise_for_status()
                results.append({
                    'id': recorded_id,
                    'status': 'success'
                })
                success_count += 1
            except Exception as e:
                results.append({
                    'id': recorded_id,
                    'status': 'error',
                    'message': str(e)
                })
                error_count += 1
        
        action = '保護' if is_protected else '保護解除'
        return jsonify({
            'status': 'ok',
            'success_count': success_count,
            'error_count': error_count,
            'results': results,
            'action': action
        })
        
    except Exception as e:
        return jsonify({
            'status': 'error',
            'message': f'エラーが発生しました: {str(e)}'
        }), 500

@app.route('/api/recorded/<int:recorded_id>/stream', methods=['GET'])
def stream_recorded(recorded_id: int):
    """録画済み番組をストリーミング再生"""
    try:
        # 録画情報を取得（isHalfWidthパラメータは必須）
        info_url = f"{config['epgstation_url']}/api/recorded/{recorded_id}"
        params = {'isHalfWidth': False}
        print(f"録画情報取得: {info_url}?isHalfWidth=false")
        
        info_response = requests.get(info_url, params=params, timeout=10)
        
        if info_response.status_code == 404:
            print(f"録画ID {recorded_id} が見つかりません")
            return jsonify({
                'status': 'error',
                'message': f'録画ID {recorded_id} が見つかりません'
            }), 404
        
        info_response.raise_for_status()
        recorded_info = info_response.json()
        print(f"録画情報: {recorded_info.get('name', '不明')}")
        
        # videoFilesから最初のファイルのIDを取得
        video_files = recorded_info.get('videoFiles', [])
        if not video_files:
            print("ビデオファイルが見つかりません")
            return jsonify({
                'status': 'error',
                'message': 'この録画にはビデオファイルがありません'
            }), 404
        
        video_file_id = video_files[0]['id']
        video_file_size = video_files[0].get('size', 0)
        print(f"ビデオファイルID: {video_file_id}, サイズ: {video_file_size}")
        
        # EPGStationのビデオファイルAPIからストリーミング
        stream_url = f"{config['epgstation_url']}/api/videos/{video_file_id}"
        print(f"ストリーミングURL: {stream_url}")
        
        # Rangeリクエストのヘッダーを取得
        range_header = request.headers.get('Range')
        headers = {}
        
        if range_header:
            # Rangeリクエストがある場合はそれを転送
            headers['Range'] = range_header
            print(f"Range リクエスト: {range_header}")
        
        # ストリーミングリクエストを送信
        stream_response = requests.get(stream_url, headers=headers, stream=True, timeout=30)
        stream_response.raise_for_status()
        
        print(f"ストリーミング開始: Content-Type={stream_response.headers.get('Content-Type')}, Status={stream_response.status_code}")
        
        # レスポンスをプロキシ
        def generate():
            try:
                for chunk in stream_response.iter_content(chunk_size=1024*1024):  # 1MBチャンク
                    if chunk:
                        yield chunk
            except Exception as e:
                print(f"ストリーミング中断: {str(e)}")
        
        # レスポンスヘッダーを構築
        response_headers = {
            'Accept-Ranges': 'bytes',
        }
        
        # Content-Lengthを追加（Rangeリクエストの場合は元のレスポンスから）
        if stream_response.headers.get('Content-Length'):
            response_headers['Content-Length'] = stream_response.headers.get('Content-Length')
        
        # Content-Rangeを追加（Rangeリクエストの場合）
        if stream_response.headers.get('Content-Range'):
            response_headers['Content-Range'] = stream_response.headers.get('Content-Range')
        
        return Response(
            stream_with_context(generate()),
            status=stream_response.status_code,  # 206 Partial Content or 200 OK
            content_type=stream_response.headers.get('Content-Type', 'video/mp2t'),
            headers=response_headers
        )
        
    except requests.exceptions.HTTPError as e:
        print(f"HTTPエラー: {e.response.status_code} - {str(e)}")
        return jsonify({
            'status': 'error',
            'message': f'ストリーミングエラー: {e.response.status_code}'
        }), e.response.status_code if hasattr(e, 'response') else 500
    except requests.exceptions.RequestException as e:
        print(f"リクエストエラー: {str(e)}")
        return jsonify({
            'status': 'error',
            'message': f'接続エラー: {str(e)}'
        }), 500
    except Exception as e:
        print(f"予期しないエラー: {str(e)}")
        import traceback
        traceback.print_exc()
        return jsonify({
            'status': 'error',
            'message': f'エラーが発生しました: {str(e)}'
        }), 500

if __name__ == '__main__':
    # 静的ファイルディレクトリの作成
    os.makedirs('static', exist_ok=True)
    
    # デフォルト設定の保存
    if not os.path.exists(CONFIG_FILE):
        save_config(config)
    
    print("=" * 60)
    print("EPGStation 録画データ管理ツール")
    print("=" * 60)
    print(f"EPGStation URL: {config['epgstation_url']}")
    print("Webサーバーを起動します...")
    print("ブラウザで http://localhost:5000 にアクセスしてください")
    print("=" * 60)
    
    app.run(host='0.0.0.0', port=5000, debug=True)
