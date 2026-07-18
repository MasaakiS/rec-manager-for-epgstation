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
import yaml
from pathlib import Path
from typing import List, Dict, Any, Optional
from janome.tokenizer import Tokenizer

app = Flask(__name__)
CORS(app)

# 設定ファイルの読み込み
CONFIG_FILE = 'config.json'

def find_epgstation_config() -> Optional[str]:
    """EPGStation config.ymlを探す（典型的な場所）"""
    possible_paths = [
        '/app/config/config.yml',  # docker-mirakurun-epgstation標準
        '../config/config.yml',
        './config/config.yml',
        '~/docker-mirakurun-epgstation/config/config.yml',
    ]
    for path_str in possible_paths:
        path = Path(path_str).expanduser()
        if path.exists():
            return str(path)
    return None

def load_epgstation_config(config_path: str) -> Optional[Dict[str, Any]]:
    """EPGStation config.ymlを読み込む"""
    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f)
    except Exception as e:
        print(f"EPGStation config.yml読み込みエラー: {e}")
        return None

def detect_epgstation_url(epg_config: Dict[str, Any]) -> str:
    """EPGStation設定からURLを構築"""
    port = epg_config.get('port', 8888)
    # ホスト名は通常localhostだが、環境変数や設定で変わる可能性がある
    # docker環境では通常サービス名を使う
    return f"http://localhost:{port}"

def load_config() -> Dict[str, Any]:
    """設定ファイルを読み込む（EPGStation config.ymlも考慮）"""
    # デフォルト設定
    default_config = {
        'epgstation_url': 'http://localhost:8888',
        'api_version': 'v2',
        'epgstation_config_path': '',
        'auto_detect_epgstation': True
    }
    
    # config.jsonを読み込み
    user_config = {}
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
            user_config = json.load(f)
            default_config.update(user_config)
    
    # EPGStation config.ymlから自動検出
    if default_config.get('auto_detect_epgstation', True):
        epg_config_path = default_config.get('epgstation_config_path', '')
        
        # パスが指定されていない場合は自動検出
        if not epg_config_path:
            epg_config_path = find_epgstation_config()
        
        # EPGStation設定を読み込んでURLを更新
        if epg_config_path:
            epg_config = load_epgstation_config(epg_config_path)
            if epg_config:
                detected_url = detect_epgstation_url(epg_config)
                print(f"EPGStation config.ymlから検出: {detected_url}")
                # ユーザーがconfig.jsonでepgstation_urlを明示的に設定している場合は
                # そちらを優先、未設定なら自動検出結果を使用
                if 'epgstation_url' not in user_config or not user_config.get('epgstation_url'):
                    default_config['epgstation_url'] = detected_url
    
    return default_config

def save_config(config: Dict[str, Any]) -> None:
    """設定ファイルを保存する"""
    with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
        json.dump(config, f, ensure_ascii=False, indent=2)

config = load_config()

@app.route('/')
def index():
    """メインページを表示"""
    return send_from_directory('static', 'index.html')

@app.route('/favicon.svg')
def favicon():
    """Faviconを提供"""
    return send_from_directory('static', 'favicon.svg', mimetype='image/svg+xml')

@app.route('/js/<path:filename>')
def serve_js(filename):
    """JavaScriptファイルを提供"""
    return send_from_directory('static/js', filename, mimetype='application/javascript')

@app.route('/analysis.html')
def analysis():
    """分析ウィンドウページを提供"""
    return send_from_directory('static', 'analysis.html')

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
            # ビデオファイルの形式情報を抽出
            video_files = item.get('videoFiles', [])
            file_format = ''
            if video_files and len(video_files) > 0:
                # 最初のビデオファイルから拡張子を取得
                file_name = video_files[0].get('name', '')
                if '.' in file_name:
                    file_format = file_name.split('.')[-1].upper()  # 拡張子を大文字で
                # type情報も追加（encoded, ts, etc.）
                file_type = video_files[0].get('type', '')
                if file_type:
                    file_format = f"{file_format} ({file_type})"
            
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
                'fileFormat': file_format,  # ファイル形式情報を追加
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
        # 保護状態を確認（isHalfWidthパラメータが必須）
        check_url = f"{config['epgstation_url']}/api/recorded/{recorded_id}"
        check_response = requests.get(check_url, params={'isHalfWidth': False}, timeout=10)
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
        
        print(f"[DELETE] 削除リクエスト受信: {len(ids)}件")
        print(f"[DELETE] 削除対象ID: {ids}")
        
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
                # 保護状態を確認（isHalfWidthパラメータが必須）
                check_url = f"{config['epgstation_url']}/api/recorded/{recorded_id}"
                print(f"[DELETE] ID {recorded_id} の保護状態を確認: {check_url}?isHalfWidth=false")
                check_response = requests.get(check_url, params={'isHalfWidth': False}, timeout=10)
                check_response.raise_for_status()
                
                recorded_info = check_response.json()
                is_protected = recorded_info.get('isProtected', False)
                print(f"[DELETE] ID {recorded_id}: 保護状態={is_protected}, タイトル={recorded_info.get('name', '不明')[:50]}")
                
                if is_protected:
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
                    print(f"[DELETE] ID {recorded_id} はスキップ（保護中）")
                    continue
                
                # 削除実行
                api_url = f"{config['epgstation_url']}/api/recorded/{recorded_id}"
                print(f"[DELETE] ID {recorded_id} を削除: DELETE {api_url}")
                response = requests.delete(api_url, timeout=10)
                response.raise_for_status()
                print(f"[DELETE] ID {recorded_id} 削除成功: ステータスコード={response.status_code}")
                results.append({
                    'id': recorded_id,
                    'status': 'success'
                })
                success_count += 1
            except Exception as e:
                print(f"[DELETE] ID {recorded_id} 削除エラー: {str(e)}")
                results.append({
                    'id': recorded_id,
                    'status': 'error',
                    'message': str(e)
                })
                error_count += 1
        
        print(f"[DELETE] 削除完了: 成功={success_count}, エラー={error_count}, 保護={protected_count}")
        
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
        api_url = f"{config['epgstation_url']}/api/recorded/{recorded_id}/unprotect"
        
        print(f"保護解除リクエスト: URL={api_url}")
        response = requests.put(api_url, timeout=10)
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
                # isProtected フラグに基づいて正しいエンドポイントを使い分ける
                endpoint = 'protect' if is_protected else 'unprotect'
                api_url = f"{config['epgstation_url']}/api/recorded/{recorded_id}/{endpoint}"
                response = requests.put(api_url, timeout=10)
                print(f"一括{endpoint} ID={recorded_id}: status={response.status_code}, body={response.text}")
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
        info_only = request.args.get('format') == 'json'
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
        
        # ビデオファイルの情報を取得
        video_files = recorded_info.get('videoFiles', [])
        print(f"ビデオファイル数: {len(video_files)}")
        
        if not video_files:
            print("再生可能なビデオファイルが見つかりません")
            return jsonify({
                'status': 'error',
                'message': '再生可能なビデオファイルが見つかりません'
            }), 404
        
        # エンコード済みファイルを優先し、なければTSを使用
        encoded_files = [f for f in video_files if f.get('type') == 'encoded' and f.get('size', 0) > 0]
        ts_files = [f for f in video_files if f.get('type') == 'ts' or f.get('filename', '').lower().endswith('.ts')]

        if encoded_files:
            video_file = encoded_files[0]
            print(f"[DEBUG] エンコード済みファイルを使用: ID {video_file.get('id')}")
        elif ts_files:
            video_file = ts_files[0]
            print(f"[DEBUG] TSファイルを使用: ID {video_file.get('id')}")
        else:
            # 形式不明のファイルのみ
            video_file = video_files[0]
            print(f"[DEBUG] 既知でないタイプのファイルを使用: ID {video_file.get('id')}")

        video_file_id = video_file.get('id')
        video_file_type = video_file.get('type')
        video_file_name = video_file.get('name', '')
        print(f"ビデオファイルID: {video_file_id}, タイプ: {video_file_type}, 名前: {video_file_name}")
        
        # TSファイルの場合、EPGStationのmp4ストリーミングをプロキシ経由で再生（HLSの代替）
        if video_file_type == 'ts' or video_file.get('filename', '').lower().endswith('.ts'):
            print(f"[DEBUG] TSファイル検出: mp4ストリーミングで再生（プロキシ経由）")
            # EPGStation の /streams/recorded/{id}/mp4 をプロキシし、CORS を解決する
            proxy_mp4_url = f"{request.host_url.rstrip('/')}/api/proxy/streams/recorded/{video_file_id}/mp4?ss=0&mode=1"
            print(f"[DEBUG] MP4 ストリーミングURL（プロキシ）: {proxy_mp4_url}")
            
            return jsonify({
                'status': 'encoded',
                'url': proxy_mp4_url,
                'type': 'video/mp4'
            })
        else:
            # MP4などのエンコード済みファイルはEPGStationのビデオファイル直接配信APIを使用
            stream_url = f"{config['epgstation_url']}/api/videos/{video_file_id}"

            # 再生情報のみ要求された場合はJSONを返す
            if info_only:
                playback_url = f"{request.host_url.rstrip('/')}/api/recorded/{recorded_id}/stream"
                print(f"[DEBUG] エンコード済みファイルの再生情報を返却: {playback_url}")
                return jsonify({
                    'status': 'encoded',
                    'url': playback_url,
                    'type': 'video/mp4'
                })
        
        print(f"[DEBUG] ストリーミングURL: {stream_url}")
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
        
        if stream_response.status_code == 404:
            print("ビデオファイルが見つかりません")
            return jsonify({
                'status': 'error',
                'message': 'ビデオファイルが見つかりません'
            }), 404
            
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
            content_type=stream_response.headers.get('Content-Type', 'video/mp4'),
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

@app.route('/api/proxy/videos/<int:video_file_id>')
def proxy_video(video_file_id: int):
    """EPGStationのビデオファイルをプロキシする（CORS回避のため）"""
    try:
        # EPGStationのビデオAPIにリクエストを転送
        video_url = f"{config['epgstation_url']}/api/videos/{video_file_id}"
        print(f"[PROXY] ビデオプロキシ開始: {video_url}")
        
        # Rangeリクエストのヘッダーを取得
        range_header = request.headers.get('Range')
        headers = {}
        
        if range_header:
            headers['Range'] = range_header
            print(f"[PROXY] Range リクエスト: {range_header}")
        
        # EPGStationにリクエストを送信
        video_response = requests.get(video_url, headers=headers, stream=True, timeout=30)
        video_response.raise_for_status()
        
        # レスポンスヘッダーを設定
        response_headers = {
            'Accept-Ranges': 'bytes',
            'Cache-Control': 'no-cache',
            'Access-Control-Allow-Origin': '*',
            'Access-Control-Allow-Methods': 'GET, HEAD, OPTIONS',
            'Access-Control-Allow-Headers': 'Content-Type, Range'
        }
        
        # Content-Typeを転送
        if video_response.headers.get('Content-Type'):
            content_type = video_response.headers.get('Content-Type')
        else:
            content_type = 'video/mp2t'  # デフォルトはTSファイル
        
        # Content-Lengthを転送
        if video_response.headers.get('Content-Length'):
            response_headers['Content-Length'] = video_response.headers.get('Content-Length')
        
        # Content-Rangeを転送（Rangeリクエストの場合）
        if video_response.headers.get('Content-Range'):
            response_headers['Content-Range'] = video_response.headers.get('Content-Range')
        
        # ストリーミングレスポンスを生成
        def generate():
            try:
                for chunk in video_response.iter_content(chunk_size=65536):  # 64KB chunks
                    if chunk:
                        yield chunk
            except Exception as e:
                print(f"[PROXY] ストリーミングエラー: {str(e)}")
        
        print(f"[PROXY] レスポンス開始: Status={video_response.status_code}, Content-Type={content_type}")
        
        return Response(
            stream_with_context(generate()),
            status=video_response.status_code,
            content_type=content_type,
            headers=response_headers
        )
        
    except requests.exceptions.HTTPError as e:
        print(f"[PROXY] HTTPエラー: {e.response.status_code if hasattr(e, 'response') else 'unknown'}")
        return jsonify({
            'status': 'error',
            'message': f'プロキシエラー: {e.response.status_code if hasattr(e, 'response') else str(e)}'
        }), e.response.status_code if hasattr(e, 'response') else 500
    except requests.exceptions.RequestException as e:
        print(f"[PROXY] リクエストエラー: {str(e)}")
        return jsonify({
            'status': 'error',
            'message': f'EPGStationへの接続エラー: {str(e)}'
        }), 500
    except Exception as e:
        print(f"[PROXY] 予期しないエラー: {str(e)}")
        import traceback
        traceback.print_exc()
        return jsonify({
            'status': 'error',
            'message': f'プロキシエラー: {str(e)}'
        }), 500


@app.route('/api/proxy/streams/recorded/<int:video_file_id>/hls')
@app.route('/api/proxy/streams/recorded/<int:video_file_id>/hls/<path:subpath>')
def proxy_hls(video_file_id: int, subpath: str = ''):
    """EPGStation の HLS (m3u8, ts) をプロキシし、CORS を解決する"""
    try:
        # ベースURLを組み立て
        epg_base = f"{config['epgstation_url']}/api/streams/recorded/{video_file_id}/hls"
        # クエリとパスをそのまま転送
        upstream_url = epg_base
        if subpath:
            upstream_url = f"{epg_base}/{subpath}"

        # クエリストリングも転送
        params = request.args.to_dict(flat=True)

        print(f"[PROXY-HLS] 転送先: {upstream_url} params={params}")

        # m3u8/ts を取得
        upstream_resp = requests.get(upstream_url, params=params, stream=True, timeout=30)
        upstream_resp.raise_for_status()

        # ヘッダーをコピーしつつ CORS 付与
        headers = {
            'Access-Control-Allow-Origin': '*',
            'Access-Control-Allow-Methods': 'GET, HEAD, OPTIONS',
            'Access-Control-Allow-Headers': 'Content-Type, Range'
        }

        content_type = upstream_resp.headers.get('Content-Type', '')

        # m3u8 の場合、プレイリスト内の絶対 URL をプロキシ URL に書き換え
        if 'application/vnd.apple.mpegurl' in content_type or upstream_url.endswith('.m3u8'):
            text = upstream_resp.text
            proxy_base = f"{request.host_url.rstrip('/')}/api/proxy/streams/recorded/{video_file_id}/hls"
            # EPGStation のベースをプロキシベースに置換
            text = text.replace(config['epgstation_url'], proxy_base)
            return Response(text, status=200, content_type='application/vnd.apple.mpegurl', headers=headers)

        # それ以外（ts など）はストリーミング転送
        def generate():
            try:
                for chunk in upstream_resp.iter_content(chunk_size=65536):
                    if chunk:
                        yield chunk
            except Exception as e:
                print(f"[PROXY-HLS] ストリーミングエラー: {str(e)}")

        # Content-Length を転送
        if upstream_resp.headers.get('Content-Length'):
            headers['Content-Length'] = upstream_resp.headers.get('Content-Length')

        return Response(
            stream_with_context(generate()),
            status=upstream_resp.status_code,
            content_type=content_type or 'video/mp2t',
            headers=headers
        )

    except requests.exceptions.HTTPError as e:
        status_code = e.response.status_code if hasattr(e, 'response') else 500
        print(f"[PROXY-HLS] HTTPエラー: {status_code}")
        return jsonify({'status': 'error', 'message': f'プロキシエラー: {status_code}'}), status_code
    except requests.exceptions.RequestException as e:
        print(f"[PROXY-HLS] リクエストエラー: {str(e)}")
        return jsonify({'status': 'error', 'message': f'EPGStationへの接続エラー: {str(e)}'}), 500
    except Exception as e:
        print(f"[PROXY-HLS] 予期しないエラー: {str(e)}")
        import traceback
        traceback.print_exc()
        return jsonify({'status': 'error', 'message': f'プロキシエラー: {str(e)}'}), 500


@app.route('/api/proxy/streams/recorded/<int:video_file_id>/mp4')
def proxy_mp4(video_file_id: int):
    """EPGStation 録画の mp4 ストリーミングをプロキシ（CORS回避・Range対応）"""
    try:
        epg_url = f"{config['epgstation_url']}/api/streams/recorded/{video_file_id}/mp4"
        params = request.args.to_dict(flat=True)

        print(f"[PROXY-MP4] 転送先: {epg_url} params={params}")

        headers = {}
        range_header = request.headers.get('Range')
        if range_header:
            headers['Range'] = range_header
            print(f"[PROXY-MP4] Range: {range_header}")

        upstream = requests.get(epg_url, params=params, headers=headers, stream=True, timeout=30)
        upstream.raise_for_status()

        resp_headers = {
            'Access-Control-Allow-Origin': '*',
            'Access-Control-Allow-Methods': 'GET, HEAD, OPTIONS',
            'Access-Control-Allow-Headers': 'Content-Type, Range'
        }

        if upstream.headers.get('Content-Length'):
            resp_headers['Content-Length'] = upstream.headers.get('Content-Length')
        if upstream.headers.get('Content-Range'):
            resp_headers['Content-Range'] = upstream.headers.get('Content-Range')
        content_type = upstream.headers.get('Content-Type', 'video/mp4')

        def generate():
            try:
                for chunk in upstream.iter_content(chunk_size=65536):
                    if chunk:
                        yield chunk
            except Exception as e:
                print(f"[PROXY-MP4] ストリーミングエラー: {str(e)}")

        return Response(
            stream_with_context(generate()),
            status=upstream.status_code,
            content_type=content_type,
            headers=resp_headers
        )

    except requests.exceptions.HTTPError as e:
        status_code = e.response.status_code if hasattr(e, 'response') else 500
        print(f"[PROXY-MP4] HTTPエラー: {status_code}")
        return jsonify({'status': 'error', 'message': f'プロキシエラー: {status_code}'}), status_code
    except requests.exceptions.RequestException as e:
        print(f"[PROXY-MP4] リクエストエラー: {str(e)}")
        return jsonify({'status': 'error', 'message': f'EPGStationへの接続エラー: {str(e)}'}), 500
    except Exception as e:
        print(f"[PROXY-MP4] 予期しないエラー: {str(e)}")
        import traceback
        traceback.print_exc()
        return jsonify({'status': 'error', 'message': f'プロキシエラー: {str(e)}'}), 500

@app.route('/api/recorded/<int:recorded_id>/playlist.m3u', methods=['GET'])
def generate_playlist(recorded_id: int):
    """M3U プレイリストファイルを生成してVLCで再生させる"""
    try:
        # 録画情報を取得（タイムアウト短い）
        info_url = f"{config['epgstation_url']}/api/recorded/{recorded_id}"
        params = {'isHalfWidth': False}
        
        print(f"[M3U] リクエスト開始: {info_url}")
        print(f"[M3U] パラメータ: {params}")
        
        # タイムアウトを5秒に設定（短時間）
        info_response = requests.get(info_url, params=params, timeout=5)
        
        print(f"[M3U] EPGStation応答: Status {info_response.status_code}")
        
        if info_response.status_code == 404:
            error_msg = "プレイリスト生成エラー: 録画が見つかりません"
            print(f"[M3U] {error_msg}")
            return error_msg, 404
        
        if info_response.status_code != 200:
            error_msg = f"プレイリスト生成エラー: EPGStation応答コード {info_response.status_code}"
            print(f"[M3U] {error_msg}")
            return error_msg, 500
            
        recorded_info = info_response.json()
        
        # タイトルを取得
        title = recorded_info.get('name', f'Recording_{recorded_id}')
        print(f"[M3U] タイトル: {title}")
        
        # ビデオファイルの情報を取得
        video_files = recorded_info.get('videoFiles', [])
        print(f"[M3U] ビデオファイル数: {len(video_files)}")
        
        if not video_files:
            error_msg = "プレイリスト生成エラー: ビデオファイルが見つかりません"
            print(f"[M3U] {error_msg}")
            return error_msg, 404
        
        # エンコード済みファイルを優先し、なければTSを使用
        encoded_files = [f for f in video_files if f.get('type') == 'encoded' and f.get('size', 0) > 0]
        ts_files = [f for f in video_files if f.get('type') == 'ts' or f.get('filename', '').lower().endswith('.ts')]
        
        if encoded_files:
            video_file = encoded_files[0]
            file_type = "encoded"
        elif ts_files:
            video_file = ts_files[0]
            file_type = "ts"
        else:
            video_file = video_files[0]
            file_type = "unknown"
        
        video_file_id = video_file.get('id')
        print(f"[M3U] 選択ファイル: ID {video_file_id}, Type {file_type}")
        
        # ストリーミングURLを生成
        if file_type == 'ts' or (file_type == 'unknown' and video_file.get('filename', '').lower().endswith('.ts')):
            stream_url = f"{request.host_url.rstrip('/')}/api/proxy/videos/{video_file_id}"
        else:
            stream_url = f"{config['epgstation_url']}/api/videos/{video_file_id}"
        
        print(f"[M3U] ストリーミングURL: {stream_url}")
        
        # M3Uプレイリストを生成
        m3u_content = f"""#EXTM3U
#EXT-X-VERSION:3
#EXTINF:-1,{title}
{stream_url}
"""
        
        # ファイル名を生成（ASCII文字のみに限定）
        # 日本語や特殊文字は除外
        safe_title = "".join(
            c for c in title 
            if ord(c) < 128 and (c.isalnum() or c in (' ', '-', '_', '.'))
        ).rstrip()
        
        # ファイル名が空の場合はIDを使用
        if not safe_title or safe_title.isspace():
            safe_title = f"recording_{recorded_id}"
        
        # スペースをアンダースコアに置換
        playlist_filename = safe_title.replace(' ', '_') + '.m3u'
        
        print(f"[M3U] プレイリスト生成完了: {playlist_filename}")
        
        # M3Uファイルをダウンロードとして返す
        # HTTP ヘッダーのエンコーディング問題を避けるため、ASCII限定ファイル名を使用
        response = Response(
            m3u_content.encode('utf-8'),
            mimetype='application/vnd.apple.mpegurl',
            headers={
                'Content-Disposition': f'attachment; filename="{playlist_filename}"',
                'Cache-Control': 'no-cache, no-store, must-revalidate',
                'Pragma': 'no-cache',
                'Expires': '0',
                'X-Content-Type-Options': 'nosniff'
            }
        )
        response.headers['Access-Control-Allow-Origin'] = '*'
        return response
        
    except requests.exceptions.Timeout:
        error_msg = "プレイリスト生成エラー: EPGStationの応答がタイムアウトしました"
        print(f"[M3U] {error_msg}")
        return error_msg, 504
    except requests.exceptions.ConnectionError as e:
        error_msg = f"プレイリスト生成エラー: EPGStationに接続できません"
        print(f"[M3U] {error_msg}: {str(e)}")
        return error_msg, 503
    except requests.exceptions.HTTPError as e:
        error_msg = f"プレイリスト生成エラー: HTTPエラー {str(e)}"
        print(f"[M3U] {error_msg}")
        return error_msg, 500
    except Exception as e:
        error_msg = f"プレイリスト生成エラー: {str(e)}"
        print(f"[M3U] {error_msg}")
        import traceback
        traceback.print_exc()
        return error_msg, 500

def load_user_dictionary():
    """ユーザー辞書から番組名を読み込む"""
    user_dict_path = os.path.join(os.path.dirname(__file__), 'user_dict.csv')
    program_names = []
    
    if os.path.exists(user_dict_path):
        try:
            with open(user_dict_path, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith('#'):
                        parts = line.split(',')
                        if len(parts) >= 2:
                            # CSVの最初のカラムが番組名
                            program_name = parts[0].strip()
                            program_names.append(program_name)
        except Exception as e:
            print(f"ユーザー辞書読み込みエラー: {e}")
    
    return program_names

@app.route('/api/user_dict', methods=['GET'])
def get_user_dictionary():
    """ユーザー辞書の全エントリを取得"""
    user_dict_path = os.path.join(os.path.dirname(__file__), 'user_dict.csv')
    entries = []
    
    if os.path.exists(user_dict_path):
        try:
            with open(user_dict_path, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith('#'):
                        parts = line.split(',')
                        if len(parts) >= 2:
                            entries.append({
                                'program_name': parts[0].strip(),
                                'description': parts[1].strip() if len(parts) > 1 else ''
                            })
        except Exception as e:
            return jsonify({'status': 'error', 'message': str(e)}), 500
    
    return jsonify({'status': 'ok', 'entries': entries})

@app.route('/api/user_dict', methods=['POST'])
def add_user_dictionary_entry():
    """ユーザー辞書にエントリを追加"""
    data = request.json
    program_name = data.get('program_name', '').strip()
    description = data.get('description', '').strip()
    
    if not program_name:
        return jsonify({'status': 'error', 'message': '番組名が空です'}), 400
    
    user_dict_path = os.path.join(os.path.dirname(__file__), 'user_dict.csv')
    
    # 重複チェック
    existing = []
    if os.path.exists(user_dict_path):
        try:
            with open(user_dict_path, 'r', encoding='utf-8') as f:
                existing = [line.strip() for line in f if line.strip() and not line.startswith('#')]
        except Exception as e:
            return jsonify({'status': 'error', 'message': str(e)}), 500
    
    # 既存エントリをチェック
    for line in existing:
        parts = line.split(',')
        if len(parts) >= 1 and parts[0].strip() == program_name:
            return jsonify({'status': 'error', 'message': '既に登録されています'}), 400
    
    # 追加
    try:
        with open(user_dict_path, 'a', encoding='utf-8') as f:
            f.write(f"{program_name},{description}\n")
        return jsonify({'status': 'ok', 'message': '辞書に追加しました'})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/api/user_dict', methods=['DELETE'])
def delete_user_dictionary_entry():
    """ユーザー辞書からエントリを削除"""
    data = request.json
    program_name = data.get('program_name', '').strip()
    
    if not program_name:
        return jsonify({'status': 'error', 'message': '番組名が空です'}), 400
    
    user_dict_path = os.path.join(os.path.dirname(__file__), 'user_dict.csv')
    
    if not os.path.exists(user_dict_path):
        return jsonify({'status': 'error', 'message': '辞書ファイルが存在しません'}), 404
    
    # ファイルを読み込み、該当エントリ以外を保持
    try:
        lines = []
        found = False
        with open(user_dict_path, 'r', encoding='utf-8') as f:
            for line in f:
                stripped = line.strip()
                if stripped and not stripped.startswith('#'):
                    parts = stripped.split(',')
                    if len(parts) >= 1 and parts[0].strip() == program_name:
                        found = True
                        continue
                lines.append(line)
        
        if not found:
            return jsonify({'status': 'error', 'message': 'エントリが見つかりません'}), 404
        
        # ファイルに書き戻し
        with open(user_dict_path, 'w', encoding='utf-8') as f:
            f.writelines(lines)
        
        return jsonify({'status': 'ok', 'message': '辞書から削除しました'})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

def find_program_name_in_dict(title: str, dict_names: list) -> str:
    """タイトルからユーザー辞書の番組名を検索"""
    # 完全一致を優先
    for name in dict_names:
        if name == title or name in title:
            return name
    
    # 部分一致（短い順にチェックして、長い番組名を優先）
    sorted_names = sorted(dict_names, key=len, reverse=True)
    for name in sorted_names:
        if name in title:
            return name
    
    return None

def simple_clean_title(title: str) -> str:
    """タイトルの基本的なクリーニング（最小限の処理）"""
    import re
    
    # 放送フラグを除去
    title = re.sub(r'\[.*?\]', '', title)
    # 前後の空白を除去
    title = title.strip().strip('　')
    
    return title

def calculate_similarity(str1: str, str2: str) -> float:
    """2つの文字列の類似度を計算（0.0～1.0）"""
    from difflib import SequenceMatcher
    return SequenceMatcher(None, str1, str2).ratio()

def group_by_similarity(titles: list, threshold: float = 0.8) -> dict:
    """類似度に基づいてタイトルをグループ化"""
    groups = {}
    processed = set()
    
    for i, title1 in enumerate(titles):
        if title1 in processed:
            continue
        
        # このタイトルを代表とする新しいグループを作成
        group_key = title1
        groups[group_key] = [title1]
        processed.add(title1)
        
        # 他のタイトルと比較
        for j, title2 in enumerate(titles):
            if i != j and title2 not in processed:
                similarity = calculate_similarity(title1, title2)
                if similarity >= threshold:
                    groups[group_key].append(title2)
                    processed.add(title2)
    
    return groups

def extract_program_name(title: str) -> str:
    """録画タイトルから番組名本体を抽出"""
    import re
    
    # 元のタイトルを保存
    original = title
    
    # 1. 放送フラグを除去: [字], [解], [デ], [SS], [二], [多], [新], [終] など
    title = re.sub(r'\[.*?\]', '', title)
    
    # 2. 特定のパターンを除去
    # エピソード番号と続くサブタイトル: 第〇話「...」, 第〇回「...」, 〇話「...」, score〇「...」, （〇）...
    title = re.sub(r'[　\s]*第[0-9０-９]+話[　\s]*[「『].*?[」』]', '', title)
    title = re.sub(r'[　\s]*第[0-9０-９]+回[　\s]*[「『].*?[」』]', '', title)
    title = re.sub(r'[　\s]*[0-9０-９]+話[　\s]*[「『].*?[」』]', '', title)
    title = re.sub(r'[　\s]*[Ss]core[　\s]*[0-9０-９]+[　\s]*[「『].*?[」』]', '', title)
    # 括弧付きエピソード番号とその後: （７）ラトビア... → 削除
    title = re.sub(r'[　\s]*[（(][0-9０-９]+[）)][　\s]*.*$', '', title)
    
    # エピソード番号のみの場合: 第〇話, 第〇回, 〇話, #〇, score〇
    title = re.sub(r'[　\s]*第[0-9０-９]+話[　\s]*', '', title)
    title = re.sub(r'[　\s]*第[0-9０-９]+回[　\s]*', '', title)
    title = re.sub(r'[　\s]*[0-9０-９]+話[　\s]*', '', title)
    title = re.sub(r'[　\s]*[#＃][0-9０-９]+[　\s]*', '', title)
    title = re.sub(r'[　\s]*[Ss]core[　\s]*[0-9０-９]+[　\s]*', '', title)
    title = re.sub(r'[　\s]*\([0-9０-９]+\)[　\s]*', '', title)
    
    # Episode表記: Episode 〇, Episode〇
    title = re.sub(r'[　\s]*[Ee]pisode[　\s]*[0-9０-９]+[　\s]*[-\-－][　\s]*[a-zA-Z]+[　\s]*[-\-－][　\s]*', '', title)
    title = re.sub(r'[　\s]*[Ee]pisode[　\s]*[0-9０-９]+[　\s]*', '', title)
    
    # 3. 最終回・特殊回の表記を除去
    title = re.sub(r'[　\s]*最終回[　\s]*', '', title)
    title = re.sub(r'[　\s]*最終話[　\s]*', '', title)
    title = re.sub(r'[　\s]*終[　\s]*', '', title)
    title = re.sub(r'[　\s]*新[　\s]*', '', title)
    
    # 4. シーズン情報を除去: Season〇, シーズン〇
    title = re.sub(r'[　\s]*[Ss]eason[　\s]*[0-9０-９]+[　\s]*', '', title)
    title = re.sub(r'[　\s]*シーズン[　\s]*[0-9０-９]+[　\s]*', '', title)
    
    # 5. 括弧内の補足情報を除去（ただし番組名の一部でない場合）
    # 【...】は基本的に除去
    title = re.sub(r'[　\s]*【[^】]*】[　\s]*', '', title)
    # (再), (終), (新) などの放送情報
    title = re.sub(r'[　\s]*[（(][再終新][）)][　\s]*', '', title)
    
    # 6. サブタイトル区切り記号とその後の内容を除去
    # ▽, ▼などのサブタイトル記号とその後を除去
    title = re.sub(r'[　\s]*[▽▼][　\s]*.*$', '', title)
    # 「～」で始まるサブタイトルを除去
    title = re.sub(r'[　\s]*～.*$', '', title)
    # スラッシュで区切られたサブタイトル: ／サブタイトル
    title = re.sub(r'[　\s]*[／/][　\s]*.*$', '', title)
    # 全角数字の後にスペースなしで続くひらがなカタカナを除去（例: ５ソロ気球）
    title = re.sub(r'([０-９])[ぁ-んァ-ヶー]+.*$', r'\1', title)
    # 鍵括弧内のサブタイトル（番組名の最後にある場合）
    title = re.sub(r'[　\s]*[「『][^」』]*[」』][　\s]*$', '', title)
    # 番組名後の「...」形式のサブタイトル（「　「」で始まる、またはスペースなしで「が続く）
    title = re.sub(r'[　\s]+[「『].*$', '', title)
    title = re.sub(r'[」』][「『].*$', lambda m: m.group(0)[0], title)  # 」「... → 」
    # 複数の連続した感嘆符や疑問符の後の補足説明を除去
    title = re.sub(r'[！!？?]{2,}.*$', '', title)
    # 「？」」や「！」」の後の説明文を除去（5文字以上続く場合）
    title = re.sub(r'([」』])[　\s]*[^　\s]{5,}$', r'\1', title)
    
    # 7. よくある補足表現を除去
    title = re.sub(r'[　\s]*スペシャル[　\s]*', '', title)
    title = re.sub(r'[　\s]*ＳＰ[　\s]*', '', title)
    title = re.sub(r'[　\s]*SP[　\s]*', '', title)
    
    # 7. 前後の空白と特殊記号を除去
    title = title.strip()
    title = title.strip('　')
    # 末尾の特殊記号を除去（◆、★、☆など）
    title = re.sub(r'[◆★☆◇◎●○■□▲△▼▽※]+[　\s]*$', '', title)
    # 末尾の感嘆符・疑問符の後のサブタイトルを除去
    title = re.sub(r'[！!][　\s]*[^　\s]{5,}$', '!', title)
    title = re.sub(r'[？?][　\s]*[^　\s]{5,}$', '?', title)
    # 末尾に鍵括弧が閉じていない場合、そこから後を除去
    if '「' in title and '」' not in title[title.rfind('「'):]:
        title = title[:title.rfind('「')]
    if '『' in title and '』' not in title[title.rfind('『'):]:
        title = title[:title.rfind('『')]
    
    # 再度前後の空白を除去
    title = title.strip()
    title = title.strip('　')
    
    # 8. 空文字列になった場合は元のタイトルを返す
    if not title:
        return original.strip()
    
    return title

@app.route('/api/analyze/keywords', methods=['GET'])
def analyze_keywords():
    """録画タイトルから番組名を抽出して分析（ユーザー辞書+類似度）"""
    try:
        import re
        from collections import Counter, defaultdict
        
        # 1. ユーザー辞書を読み込む
        dict_program_names = load_user_dictionary()
        print(f"[INFO] ユーザー辞書から {len(dict_program_names)} 件の番組名を読み込みました")
        
        # すべての録画データを取得（最大1000件）
        api_url = f"{config['epgstation_url']}/api/recorded"
        params = {
            'isHalfWidth': 'false',
            'offset': 0,
            'limit': 1000
        }
        
        response = requests.get(api_url, params=params, timeout=30)
        response.raise_for_status()
        data = response.json()
        
        records = data.get('records', [])
        
        if not records:
            return jsonify({
                'status': 'success',
                'total_records': 0,
                'unique_programs': 0,
                'programs': [],
                'dict_matched': 0,
                'similarity_matched': 0
            })
        
        # 3. 各録画に番組名を割り当て
        program_assignments = {}  # {program_name: [record1, record2, ...]}
        unmatched_titles = []     # ユーザー辞書にマッチしなかったタイトル
        
        for item in records:
            original_title = item.get('name', '')
            if not original_title:
                continue
            
            cleaned_title = simple_clean_title(original_title)
            
            # 3-1. ユーザー辞書でマッチングを試みる
            matched_name = find_program_name_in_dict(cleaned_title, dict_program_names)
            
            if matched_name:
                # ユーザー辞書にマッチした
                if matched_name not in program_assignments:
                    program_assignments[matched_name] = []
                program_assignments[matched_name].append({
                    'id': item.get('id'),
                    'original_title': original_title,
                    'startAt': item.get('startAt'),
                    'matched_by': 'user_dict'
                })
            else:
                # マッチしなかった → 類似度グループ化の対象
                unmatched_titles.append({
                    'cleaned': cleaned_title,
                    'record': {
                        'id': item.get('id'),
                        'original_title': original_title,
                        'startAt': item.get('startAt'),
                        'matched_by': 'similarity'
                    }
                })
        
        # 4. マッチしなかったタイトルを類似度でグループ化
        if unmatched_titles:
            # クリーンなタイトルのリストを作成
            cleaned_title_list = [item['cleaned'] for item in unmatched_titles]
            
            # 類似度でグループ化（閾値0.8）
            similarity_groups = group_by_similarity(cleaned_title_list, threshold=0.8)
            
            # グループごとに処理
            for group_key, similar_titles in similarity_groups.items():
                # このグループの代表番組名として、group_keyを使用
                program_name = group_key
                
                # このグループに属する録画を追加
                for unmatched_item in unmatched_titles:
                    if unmatched_item['cleaned'] in similar_titles:
                        if program_name not in program_assignments:
                            program_assignments[program_name] = []
                        program_assignments[program_name].append(unmatched_item['record'])
        
        # 5. 結果を整形
        result = []
        for program_name, records_list in program_assignments.items():
            # マッチング方法を確認
            match_method = records_list[0]['matched_by'] if records_list else 'unknown'
            
            # 最新5件を取得
            sample_records = sorted(records_list, key=lambda x: x['startAt'], reverse=True)[:5]
            sample_records_formatted = [
                {
                    'id': rec['id'],
                    'original_title': rec['original_title']
                }
                for rec in sample_records
            ]
            
            result.append({
                'program_name': program_name,
                'count': len(records_list),
                'match_method': match_method,
                'sample_records': sample_records_formatted
            })
        
        # カウント順にソート
        result.sort(key=lambda x: x['count'], reverse=True)
        
        # 統計情報を計算
        dict_matched_count = sum(1 for p in result if p['match_method'] == 'user_dict')
        similarity_matched_count = sum(1 for p in result if p['match_method'] == 'similarity')
        
        return jsonify({
            'status': 'success',
            'total_records': len(records),
            'unique_programs': len(result),
            'programs': result,
            'dict_matched': dict_matched_count,
            'similarity_matched': similarity_matched_count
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
    
    app.run(host='0.0.0.0', port=5000, debug=False)
