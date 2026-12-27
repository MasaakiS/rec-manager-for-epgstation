#!/usr/bin/env python3
"""
EPGStation 録画データ管理ツール
docker-mirakurun-epgstationの録画データを一覧表示・削除するWebアプリケーション
"""

import sys

if sys.version_info < (3, 12):
    sys.exit(
        f"エラー: Python 3.12 以上が必要です（現在: Python {sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}）"
    )

from flask import Flask, render_template, jsonify, request, send_from_directory, Response, stream_with_context
from flask_cors import CORS
import requests
import json
import os
import yaml
import csv
import re
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple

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

def get_user_dict_path() -> str:
    """ユーザー辞書CSVのパスを取得"""
    return os.path.join(os.path.dirname(__file__), 'user_dict.csv')


def parse_aliases(raw_aliases: Any) -> List[str]:
    """エイリアス入力（文字列または配列）を正規化されたリストに変換"""
    if not raw_aliases:
        return []
    if isinstance(raw_aliases, str):
        tokens = re.split(r'[|,、\n]+', raw_aliases)
    elif isinstance(raw_aliases, list):
        tokens = [str(item) for item in raw_aliases]
    else:
        return []

    seen = set()
    result = []
    for token in tokens:
        cleaned = token.strip()
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            result.append(cleaned)
    return result


def load_user_dictionary_entries() -> List[Dict[str, Any]]:
    """ユーザー辞書から全エントリ（正規名・説明・エイリアス）を読み込む

    CSV形式（後方互換あり）:
      col0: program_name（正規番組名）
      col1: description（説明。旧Janome形式では '名詞'）
      col2: legacy_reading（旧Janome形式の読み。エイリアスには使わない）
      col3: aliases（'|' 区切りの別名リスト）
    """
    user_dict_path = get_user_dict_path()
    entries: List[Dict[str, Any]] = []

    if os.path.exists(user_dict_path):
        try:
            with open(user_dict_path, 'r', encoding='utf-8', newline='') as f:
                for raw_line in f:
                    stripped = raw_line.strip()
                    if not stripped or stripped.startswith('#'):
                        continue
                    row = next(csv.reader([stripped]))
                    if not row:
                        continue
                    program_name = row[0].strip()
                    if not program_name:
                        continue
                    description = row[1].strip() if len(row) > 1 else ''
                    reading = row[2].strip() if len(row) > 2 else ''
                    aliases = parse_aliases(row[3]) if len(row) > 3 else []
                    entries.append({
                        'program_name': program_name,
                        'description': description,
                        'reading': reading,
                        'aliases': aliases,
                    })
        except Exception as e:
            print(f"ユーザー辞書読み込みエラー: {e}")

    return entries


def save_user_dictionary_entries(entries: List[Dict[str, Any]], comment_lines: Optional[List[str]] = None) -> None:
    """ユーザー辞書エントリをCSVに書き戻す（コメント行を保持）"""
    user_dict_path = get_user_dict_path()
    with open(user_dict_path, 'w', encoding='utf-8', newline='') as f:
        if comment_lines:
            for line in comment_lines:
                f.write(line if line.endswith('\n') else f"{line}\n")
        writer = csv.writer(f)
        for entry in entries:
            program_name = entry.get('program_name', '').strip()
            if not program_name:
                continue
            description = entry.get('description', '').strip()
            reading = entry.get('reading', '').strip()
            aliases = parse_aliases(entry.get('aliases', []))
            if aliases:
                writer.writerow([program_name, description, reading, '|'.join(aliases)])
            elif reading:
                writer.writerow([program_name, description, reading])
            else:
                writer.writerow([program_name, description])


def read_user_dict_comments() -> List[str]:
    """ユーザー辞書内のコメント行を抽出"""
    user_dict_path = get_user_dict_path()
    comments: List[str] = []
    if os.path.exists(user_dict_path):
        with open(user_dict_path, 'r', encoding='utf-8') as f:
            for line in f:
                if line.strip().startswith('#'):
                    comments.append(line)
    return comments


def load_user_dictionary() -> List[str]:
    """ユーザー辞書から番組名リストを読み込む（互換ヘルパー）"""
    return [entry['program_name'] for entry in load_user_dictionary_entries()]


@app.route('/api/user_dict', methods=['GET'])
def get_user_dictionary():
    """ユーザー辞書の全エントリを取得"""
    try:
        entries = [
            {
                'program_name': entry['program_name'],
                'description': entry['description'],
                'aliases': entry['aliases'],
            }
            for entry in load_user_dictionary_entries()
        ]
        return jsonify({'status': 'ok', 'entries': entries})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500


@app.route('/api/user_dict', methods=['POST'])
def add_user_dictionary_entry():
    """ユーザー辞書にエントリを追加（エイリアス対応）"""
    data = request.json or {}
    program_name = data.get('program_name', '').strip()
    description = data.get('description', '').strip()
    aliases = parse_aliases(data.get('aliases', []))

    if not program_name:
        return jsonify({'status': 'error', 'message': '番組名が空です'}), 400

    # 正規名と同じ文字列がエイリアスに含まれていれば除外
    norm_prog = normalize_for_match(program_name)
    aliases = [a for a in aliases if normalize_for_match(a) != norm_prog]

    try:
        entries = load_user_dictionary_entries()
        comments = read_user_dict_comments()

        # 重複チェック（NFKC正規化ベース）
        for entry in entries:
            if normalize_for_match(entry['program_name']) == norm_prog:
                return jsonify({'status': 'error', 'message': '既に登録されています'}), 400

        entries.append({
            'program_name': program_name,
            'description': description,
            'reading': '',
            'aliases': aliases,
        })
        save_user_dictionary_entries(entries, comments)
        return jsonify({'status': 'ok', 'message': '辞書に追加しました'})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500


@app.route('/api/user_dict', methods=['PUT'])
def update_user_dictionary_entry():
    """ユーザー辞書の既存エントリを更新（番組名・説明・エイリアス）"""
    data = request.json or {}
    original_name = (data.get('original_program_name') or data.get('program_name') or '').strip()
    new_name = (data.get('program_name') or original_name).strip()
    description = data.get('description', '').strip()
    aliases = parse_aliases(data.get('aliases', []))

    if not original_name or not new_name:
        return jsonify({'status': 'error', 'message': '番組名が空です'}), 400

    norm_new = normalize_for_match(new_name)
    aliases = [a for a in aliases if normalize_for_match(a) != norm_new]

    try:
        entries = load_user_dictionary_entries()
        comments = read_user_dict_comments()

        target_index = None
        for idx, entry in enumerate(entries):
            if entry['program_name'] == original_name:
                target_index = idx
                break

        if target_index is None:
            return jsonify({'status': 'error', 'message': 'エントリが見つかりません'}), 404

        # 変更後の番組名が他のエントリと重複していないか確認
        for idx, entry in enumerate(entries):
            if idx != target_index and normalize_for_match(entry['program_name']) == norm_new:
                return jsonify({'status': 'error', 'message': '同じ番組名が既に登録されています'}), 400

        entries[target_index]['program_name'] = new_name
        entries[target_index]['description'] = description
        entries[target_index]['aliases'] = aliases

        save_user_dictionary_entries(entries, comments)
        return jsonify({'status': 'ok', 'message': '辞書を更新しました'})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500


@app.route('/api/user_dict', methods=['DELETE'])
def delete_user_dictionary_entry():
    """ユーザー辞書からエントリを削除"""
    data = request.json or {}
    program_name = data.get('program_name', '').strip()

    if not program_name:
        return jsonify({'status': 'error', 'message': '番組名が空です'}), 400

    if not os.path.exists(get_user_dict_path()):
        return jsonify({'status': 'error', 'message': '辞書ファイルが存在しません'}), 404

    try:
        entries = load_user_dictionary_entries()
        comments = read_user_dict_comments()

        new_entries = [e for e in entries if e['program_name'] != program_name]
        if len(new_entries) == len(entries):
            return jsonify({'status': 'error', 'message': 'エントリが見つかりません'}), 404

        save_user_dictionary_entries(new_entries, comments)
        return jsonify({'status': 'ok', 'message': '辞書から削除しました'})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500


# =========================================
# 番組名正規化・抽出・クラスタリング
# =========================================

_PUNCT_TRANS = str.maketrans({
    'ー': '-', '―': '-', '−': '-', '‐': '-', '–': '-', '—': '-',
    '〜': '~', '～': '~',
    '・': ' ', '　': ' ',
    '「': '"', '」': '"', '『': '"', '』': '"',
    '【': '[', '】': ']',
})

_GUEST_DELIM_RE = re.compile(r'[▽▼★☆◆◇※]')
_BROADCAST_FLAG_RE = re.compile(r'[\[［][^\]］]{1,8}[\]］]')

# 連続ドラマ等の放送枠名パターン（NFKC正規化後の文字列に対して照合）
_DRAMA_SLOT_NAME_RE = re.compile(
    r'^(?:'
    r'(?:月|火|水|木|金|土|日)曜(?:劇場|ドラマ|ナイトドラマ|時代ドラマ)'
    r'|(?:月|火|水|木|金|土|日)ドラ(?:★[^\s「『]*)?'
    r'|月[0-9](?:ドラマ)?'
    r'|ドラマ(?:[0-9]+|イズム|特区|シャワー|next|deep|プレミア[0-9]*|l|ストリーム|チューズ!?|プラス)'
    r'|(?:大河|特集|プレミアム|夜|よるおび|bs時代|土曜時代|連続|深夜)ドラマ'
    r'|夜ドラ'
    r'|オシドラサタデー'
    r'|連続テレビ小説'
    r'|bs時代劇'
    r')$',
    re.IGNORECASE,
)

# タイトル先頭の「ドラマ枠名 + 「作品名」/『作品名』」または「ドラマ枠名 + 空白 + 作品名」を検出
_DRAMA_SLOT_PREFIX_QUOTE_RE = re.compile(
    r'^([^\s　「『]{2,16})[　\s]*([「『])([^」』]+)[」』]'
)
_DRAMA_SLOT_PREFIX_SPACE_RE = re.compile(
    r'^([^\s　「『]{2,16})[　\s]+(.+)$'
)


def is_drama_slot_name(name: str) -> bool:
    """文字列が連続ドラマ等の放送枠名（日曜劇場・火曜ドラマ等）かを判定"""
    if not name:
        return False
    norm = unicodedata.normalize('NFKC', name).strip()
    norm = re.sub(r'\s+', '', norm)
    return bool(_DRAMA_SLOT_NAME_RE.match(norm))


def extract_drama_slot_title(work: str) -> Optional[str]:
    """タイトル先頭が『ドラマ枠名「作品名」』または『ドラマ枠名 作品名』の場合、作品名部分を返す"""
    if not work:
        return None
    s = work.strip()

    m_quote = _DRAMA_SLOT_PREFIX_QUOTE_RE.match(s)
    if m_quote:
        slot_name = m_quote.group(1).strip()
        inner_title = m_quote.group(3).strip()
        if is_drama_slot_name(slot_name) and len(inner_title) >= 2:
            return inner_title

    m_space = _DRAMA_SLOT_PREFIX_SPACE_RE.match(s)
    if m_space:
        slot_name = m_space.group(1).strip()
        rest = m_space.group(2).strip()
        if is_drama_slot_name(slot_name) and len(rest) >= 2:
            return rest

    return None


def normalize_for_match(text: str) -> str:
    """比較・マッチング用の文字列正規化（NFKC + 放送フラグ除去 + 記号/空白統一 + 小文字化）"""
    if not text:
        return ''
    s = unicodedata.normalize('NFKC', text)
    s = _BROADCAST_FLAG_RE.sub('', s)
    s = s.translate(_PUNCT_TRANS)
    s = re.sub(r'\s+', ' ', s).strip().lower()
    return s


def simple_clean_title(title: str) -> str:
    """タイトルの基本的なクリーニング（放送フラグ・前後空白の除去）"""
    if not title:
        return ''
    cleaned = _BROADCAST_FLAG_RE.sub('', title)
    cleaned = re.sub(r'[　\s]+', ' ', cleaned).strip()
    return cleaned


def split_title_head_and_sub(title: str) -> Tuple[str, str]:
    """タイトルをゲスト/サブタイトル区切り記号（★▼▽◆等）の前後に分割"""
    cleaned = simple_clean_title(title)
    m = _GUEST_DELIM_RE.search(cleaned)
    if m and m.start() >= 2:
        head = cleaned[:m.start()].strip()
        return head, cleaned
    return cleaned, cleaned


def extract_program_name(title: str) -> str:
    """録画タイトルから番組名本体を抽出（話数・サブタイトル・放送タグを除去）"""
    if not title:
        return ''

    original = simple_clean_title(title)
    work = original

    # 1. 放送情報タグを除去: 【再】【新】【無料】など、および (再)(終)(新) 等
    work = re.sub(r'[　\s]*【[^】]*】[　\s]*', ' ', work)
    work = re.sub(r'[　\s]*[（(](?:再|終|新|字|解|デ|二|多|無|無料|生|初|アンコール|吹替|字幕)[）)][　\s]*', ' ', work)
    work = work.strip()

    # 1.5. 連続ドラマ枠プレフィックス（日曜劇場「ＶＩＶＡＮＴ」、火曜ドラマ「…」等）から作品名を抽出
    slot_title = extract_drama_slot_title(work)
    if slot_title:
        work = slot_title

    # 2. ゲスト・コーナー・サブタイトル区切り記号とそれ以降を除去
    m_delim = re.search(r'[▽▼★☆◆◇※]', work)
    if m_delim and m_delim.start() >= 2:
        work = work[:m_delim.start()]

    # 「～」/「〜」・スラッシュ以降のサブタイトルを除去（先頭2文字以上ある場合のみ）
    m_wave = re.search(r'[～〜]', work)
    if m_wave and m_wave.start() >= 2:
        work = work[:m_wave.start()]

    m_slash = re.search(r'[／/]', work)
    if m_slash and m_slash.start() >= 2:
        work = work[:m_slash.start()]

    # 3. エピソード番号とそれに続くサブタイトルを除去
    ep_patterns = [
        r'[　\s]*第[0-9０-９一二三四五六七八九十]+(?:話|回|弾|夜|章|部).*$',
        r'[　\s]*[0-9０-９]+話.*$',
        r'[　\s]*[#＃♯][0-9０-９]+.*$',
        r'[　\s]*[Ee]pisode[　\s]*[0-9０-９]+.*$',
        r'[　\s]*[Ss]core[　\s]*[0-9０-９]+.*$',
        r'[　\s]*[（(][0-9０-９]+[）)].*$',
    ]
    for pat in ep_patterns:
        candidate = re.sub(pat, '', work).strip()
        if len(candidate) >= 2:
            work = candidate

    # 4. 番組名後ろの「サブタイトル」除去（先頭3文字以上残る場合のみ。例: 日曜劇場「御上先生」は4文字だが残す）
    m_quote = re.search(r'[　\s]+[「『].*$', work)
    if m_quote and m_quote.start() >= 3:
        work = work[:m_quote.start()]
    else:
        m_tail_quote = re.search(r'[「『][^」』]*[」』][　\s]*$', work)
        if m_tail_quote and m_tail_quote.start() >= 5:
            work = work[:m_tail_quote.start()]

    # 5. 感嘆符・疑問符のあとに長いサブタイトルが続く場合は記号の直後で切る
    work = re.sub(r'([！!？?])[　\s]*[^　\s]{4,}$', r'\1', work)

    # 6. シーズン・スペシャル・最終回・日付などの末尾補足表現を除去（本体が残る場合のみ）
    suffix_patterns = [
        r'[　\s]*(?:最終回|最終話)$',
        r'[　\s]*(?:新春|年末|年始|拡大|超特大|特大|緊急|豪華)?(?:スペシャル|ＳＰ|SP)$',
        r'[　\s]*(?:[Ss]eason|シーズン)[　\s]*[0-9０-９]+$',
        r'[　\s]*[0-9０-９]{4}年.*$',
        r'[　\s]*[0-9０-９]{1,2}月[0-9０-９]{1,2}日.*$',
    ]
    for pat in suffix_patterns:
        candidate = re.sub(pat, '', work).strip()
        if len(candidate) >= 2:
            work = candidate

    # 7. 未閉鎖の鍵括弧・末尾の孤立記号と空白を整理
    for open_ch, close_ch in (('「', '」'), ('『', '』'), ('(', ')'), ('（', '）')):
        if open_ch in work and close_ch not in work[work.rfind(open_ch):]:
            candidate = work[:work.rfind(open_ch)].strip()
            if len(candidate) >= 2:
                work = candidate

    work = re.sub(r'[　\s]+', ' ', work).strip()
    work = re.sub(r'[・：:\-－、,]+$', '', work).strip()

    if len(work) < 2:
        return original
    return work


def find_program_name_in_dict(title: str, dict_entries: List[Dict[str, Any]]) -> Optional[str]:
    """タイトルからユーザー辞書の番組名を検索

    優先順位:
      1. 正規化後の完全一致（フルタイトル / タイトル前半 / 抽出タイトル）
      2. タイトル前半（★▼▽等より前）での最長一致（先頭一致・長い語・前方出現を優先）
      3. タイトル全体でのフォールバック一致（ゲスト誤爆防止のため 6文字以上のみ）
    """
    if not title or not dict_entries:
        return None

    head, full_cleaned = split_title_head_and_sub(title)
    extracted = extract_program_name(title)

    norm_full = normalize_for_match(full_cleaned)
    norm_head = normalize_for_match(head)
    norm_ext = normalize_for_match(extracted)

    # 候補 (norm_key, canonical_name) を長い順に構築
    candidates: List[Tuple[str, str]] = []
    for entry in dict_entries:
        canonical = entry['program_name']
        keys = [canonical] + list(entry.get('aliases', []))
        for key in keys:
            norm_key = normalize_for_match(key)
            if norm_key:
                candidates.append((norm_key, canonical))

    # 長いキーを優先
    candidates.sort(key=lambda x: len(x[0]), reverse=True)

    # 1. 完全一致を最優先
    for norm_key, canonical in candidates:
        if norm_key == norm_full or norm_key == norm_head or norm_key == norm_ext:
            return canonical

    # 2. タイトル前半（★▼▽等より前）で部分一致を検索
    head_matches: List[Tuple[int, int, int, str]] = []
    for norm_key, canonical in candidates:
        pos = norm_head.find(norm_key)
        if pos != -1:
            is_prefix = 1 if pos == 0 else 0
            # (先頭一致か, キー長, -出現位置) の降順で最高スコアを選ぶ
            head_matches.append((is_prefix, len(norm_key), -pos, canonical))

    if head_matches:
        head_matches.sort(reverse=True)
        return head_matches[0][3]

    # 3. フォールバック: タイトル全体で 6文字以上の長い番組名のみチェック（短い出演者名の誤爆を防ぐ）
    for norm_key, canonical in candidates:
        if len(norm_key) >= 6 and norm_key in norm_full:
            return canonical

    return None


def calculate_similarity(str1: str, str2: str) -> float:
    """2つの文字列の類似度を計算（0.0～1.0）"""
    return SequenceMatcher(None, str1, str2).ratio()


def longest_common_prefix(str1: str, str2: str) -> str:
    """2つの文字列の最長共通接頭辞（LCP）を返す"""
    limit = min(len(str1), len(str2))
    idx = 0
    while idx < limit and str1[idx] == str2[idx]:
        idx += 1
    return str1[:idx]


def clean_lcp_boundary(prefix: str, full_a: str, full_b: str) -> str:
    """共通接頭辞が不自然な位置（英単語や数字の途中、開き括弧など）で切れないよう調整"""
    if not prefix:
        return ''

    # 英数字の途中で切れている場合は単語境界まで戻す
    last_ch = prefix[-1]
    next_a = full_a[len(prefix)] if len(full_a) > len(prefix) else ''
    next_b = full_b[len(prefix)] if len(full_b) > len(prefix) else ''
    if re.match(r'[a-z0-9]', last_ch) and (re.match(r'[a-z0-9]', next_a) or re.match(r'[a-z0-9]', next_b)):
        trimmed = re.sub(r'[a-z0-9]+$', '', prefix)
        if len(trimmed.strip()) >= 4:
            prefix = trimmed

    # 末尾の開き括弧や区切り記号・空白を除去
    prefix = re.sub(r'[\s・：:\-、,「『(（\[]+$', '', prefix).strip()
    return prefix


def pick_readable_prefix(titles: List[str], norm_prefix: str) -> str:
    """正規化済み接頭辞に対応する、元のタイトル表記（大文字小文字等を保持）を取り出す"""
    if not titles or not norm_prefix:
        return norm_prefix

    # 最も短い代表タイトルから対応する先頭部分を切り出す
    shortest = min(titles, key=len)
    if normalize_for_match(shortest) == norm_prefix:
        return shortest

    # 先頭から1文字ずつ伸ばし、正規化結果が norm_prefix に達した位置を採用
    for end in range(1, len(shortest) + 1):
        cand = shortest[:end].strip()
        if normalize_for_match(cand) == norm_prefix:
            return re.sub(r'[\s・：:\-－、,「『(（\[]+$', '', cand).strip() or cand

    return shortest


def cluster_unmatched_records(
    items: List[Dict[str, Any]],
    matched_by_label: str = 'similarity',
    min_lcp_len: int = 4,
    similarity_threshold: float = 0.78,
) -> Dict[str, List[Dict[str, Any]]]:
    """未分類レコードを『抽出名一致 → 共通接頭辞(LCP) → 類似度/部分一致』でクラスタリング"""
    if not items:
        return {}

    # 1. 抽出した番組名の正規化文字列で初期バケット作成
    buckets: Dict[str, Dict[str, Any]] = {}
    for item in items:
        extracted = item['extracted']
        norm_ext = item['norm_extracted']
        key = norm_ext or normalize_for_match(item['record']['original_title']) or item['record']['original_title']
        if key not in buckets:
            buckets[key] = {
                'norm_key': key,
                'display_titles': [],
                'records': [],
            }
        buckets[key]['display_titles'].append(extracted)
        buckets[key]['records'].append(item['record'])

    # 2. 正規化キーを辞書順ソートし、隣接クラスタ同士を共通接頭辞（LCP）で統合
    sorted_keys = sorted(buckets.keys())
    clusters: List[Dict[str, Any]] = []

    for key in sorted_keys:
        bucket = buckets[key]
        if not clusters:
            clusters.append({
                'norm_rep': key,
                'display_titles': list(bucket['display_titles']),
                'records': list(bucket['records']),
            })
            continue

        prev = clusters[-1]
        raw_lcp = longest_common_prefix(prev['norm_rep'], key)
        lcp = clean_lcp_boundary(raw_lcp, prev['norm_rep'], key)
        shorter_len = min(len(prev['norm_rep']), len(key))

        # 4文字以上かつ短い方の40%以上、または5文字以上の共通接頭辞があれば同一番組とみなす
        if len(lcp) >= min_lcp_len and (len(lcp) >= 5 or (shorter_len > 0 and len(lcp) / shorter_len >= 0.4)):
            prev['norm_rep'] = lcp
            prev['display_titles'].extend(bucket['display_titles'])
            prev['records'].extend(bucket['records'])
        else:
            clusters.append({
                'norm_rep': key,
                'display_titles': list(bucket['display_titles']),
                'records': list(bucket['records']),
            })

    # 3. 補完: 残ったクラスタ同士で高い類似度または包含関係（例: 'アニメ ○○' と '○○'）があれば統合
    merged_clusters: List[Dict[str, Any]] = []
    for cluster in sorted(clusters, key=lambda c: len(c['norm_rep'])):
        merged = False
        rep_a = cluster['norm_rep']
        for existing in merged_clusters:
            rep_b = existing['norm_rep']
            if not rep_a or not rep_b:
                continue
            # 短い方が5文字以上で長い方に含まれる、または全体類似度が閾値以上
            is_contained = len(rep_b) >= 5 and rep_b in rep_a
            sim = calculate_similarity(rep_a, rep_b)
            if is_contained or sim >= similarity_threshold:
                existing['display_titles'].extend(cluster['display_titles'])
                existing['records'].extend(cluster['records'])
                # より短く汎用的な代表名を維持
                if len(rep_a) < len(rep_b):
                    existing['norm_rep'] = rep_a
                merged = True
                break
        if not merged:
            merged_clusters.append(cluster)

    # 4. 表示用の代表番組名を決定して辞書化
    result: Dict[str, List[Dict[str, Any]]] = {}
    for cluster in merged_clusters:
        program_name = pick_readable_prefix(cluster['display_titles'], cluster['norm_rep'])
        if not program_name:
            program_name = cluster['display_titles'][0]
        recs = []
        for rec in cluster['records']:
            rec_copy = dict(rec)
            rec_copy['matched_by'] = matched_by_label
            recs.append(rec_copy)
        if program_name in result:
            result[program_name].extend(recs)
        else:
            result[program_name] = recs

    return result


def fetch_all_recorded_for_analysis() -> List[Dict[str, Any]]:
    """EPGStation から全録画データをページングで取得（1,000件上限なし）"""
    api_url = f"{config['epgstation_url']}/api/recorded"
    all_records: List[Dict[str, Any]] = []
    offset = 0
    page_size = 500
    max_records = 20000

    while len(all_records) < max_records:
        params = {
            'isHalfWidth': 'false',
            'offset': offset,
            'limit': page_size,
        }
        response = requests.get(api_url, params=params, timeout=30)
        response.raise_for_status()
        data = response.json()

        batch = data.get('records', [])
        total = data.get('total', 0)
        if not batch:
            break

        all_records.extend(batch)
        offset += len(batch)

        if len(batch) < page_size or (total and len(all_records) >= total):
            break

    return all_records


def fetch_epgstation_rules() -> Dict[int, str]:
    """EPGStation の予約ルール一覧から ruleId -> 検索キーワード マップを取得（失敗時は空辞書）"""
    rules_map: Dict[int, str] = {}
    try:
        api_url = f"{config['epgstation_url']}/api/rules"
        offset = 0
        page_size = 500
        max_rules = 5000

        while len(rules_map) < max_rules:
            resp = requests.get(api_url, params={'offset': offset, 'limit': page_size}, timeout=10)
            resp.raise_for_status()
            data = resp.json()
            rules = data.get('rules', []) if isinstance(data, dict) else []
            total = data.get('total', 0) if isinstance(data, dict) else 0
            if not rules:
                break

            for rule in rules:
                rule_id = rule.get('id')
                search_opt = rule.get('searchOption') or {}
                keyword = (search_opt.get('keyword') or '').strip()
                if rule_id is not None and keyword:
                    rules_map[rule_id] = keyword

            offset += len(rules)
            if len(rules) < page_size or (total and offset >= total):
                break
    except Exception as e:
        print(f"[INFO] EPGStation ルール一覧の取得をスキップしました: {e}")

    return rules_map


def extract_quoted_title_after_prefix(title: str, prefix: str) -> Optional[str]:
    """タイトル内の『prefix「作品名」』または『prefix『作品名』』から作品名を抽出"""
    if not title or not prefix:
        return None
    cleaned = simple_clean_title(title)
    cleaned = re.sub(r'[　\s]*【[^】]*】[　\s]*', ' ', cleaned).strip()
    # 全角・半角の揺れを許容するため、文字単位でNFKC対応の単純照合を行う
    norm_prefix = normalize_for_match(prefix)
    if not norm_prefix:
        return None
    for m in re.finditer(r'([「『])([^」』]+)[」』]', cleaned):
        before = cleaned[:m.start()].strip()
        if normalize_for_match(before).endswith(norm_prefix):
            inner = m.group(2).strip()
            if len(inner) >= 2:
                return inner
    return None


def is_series_slot_rule(rule_kw: str, bucket_items: List[Dict[str, Any]]) -> bool:
    """予約ルールが複数作品を内包する放送枠（日曜劇場・ドラマ枠等）かを判定"""
    if not rule_kw:
        return False
    if is_drama_slot_name(rule_kw):
        return True

    # 未知の枠名であっても、『ルール名「作品名」』形式で同一作品が複数話続くシリーズが主体なら枠ルールとみなす
    quoted_counts: Dict[str, int] = {}
    total_quoted = 0
    for obj in bucket_items:
        inner = extract_quoted_title_after_prefix(obj['record']['original_title'], rule_kw)
        if inner:
            total_quoted += 1
            key = normalize_for_match(inner)
            if key:
                quoted_counts[key] = quoted_counts.get(key, 0) + 1

    if total_quoted < 3 or not quoted_counts:
        return False

    has_series = any(cnt >= 3 for cnt in quoted_counts.values())
    multi_records = sum(cnt for cnt in quoted_counts.values() if cnt >= 2)
    return has_series and (multi_records / total_quoted) >= 0.5


def is_clean_rule_keyword(keyword: str) -> bool:
    """予約ルールキーワードが番組名としてそのまま使える単純な文字列か判定"""
    if not keyword:
        return False
    # 正規表現や複数語OR/NOT検索っぽいものは除外
    if re.search(r'[|.*^$?+()\[\]\\]', keyword):
        return False
    norm = normalize_for_match(keyword)
    if len(norm) < 2:
        return False
    return True


@app.route('/api/analyze/keywords', methods=['GET'])
def analyze_keywords():
    """録画タイトルから番組名を抽出して分析（ユーザー辞書 + EPGStationルール + LCP/類似度）"""
    try:
        # 1. ユーザー辞書を読み込む（エイリアス対応）
        dict_entries = load_user_dictionary_entries()
        print(f"[INFO] ユーザー辞書から {len(dict_entries)} 件のエントリを読み込みました")

        # 2. 全録画データをページングで取得
        records = fetch_all_recorded_for_analysis()
        if not records:
            return jsonify({
                'status': 'success',
                'total_records': 0,
                'unique_programs': 0,
                'programs': [],
                'dict_matched': 0,
                'rule_matched': 0,
                'similarity_matched': 0,
            })

        # 3. EPGStation の予約ルールキーワードを取得（失敗しても処理継続）
        rules_map = fetch_epgstation_rules()
        print(f"[INFO] EPGStation ルール {len(rules_map)} 件を取得しました")

        # 4. 段階的マッチング
        # {norm_program_name: {'program_name': str, 'match_method': str, 'records': [...]}}
        merged_groups: Dict[str, Dict[str, Any]] = {}
        method_priority = {'user_dict': 3, 'rule': 2, 'similarity': 1}

        def add_to_group(program_name: str, match_method: str, rec: Dict[str, Any]) -> None:
            norm_key = normalize_for_match(program_name) or program_name
            if norm_key not in merged_groups:
                merged_groups[norm_key] = {
                    'program_name': program_name,
                    'match_method': match_method,
                    'records': [],
                }
            else:
                # 優先度が高いマッチ方法があれば表示名・種別を昇格
                cur_prio = method_priority.get(merged_groups[norm_key]['match_method'], 0)
                new_prio = method_priority.get(match_method, 0)
                if new_prio > cur_prio:
                    merged_groups[norm_key]['program_name'] = program_name
                    merged_groups[norm_key]['match_method'] = match_method
            merged_groups[norm_key]['records'].append(rec)

        rule_buckets: Dict[int, List[Dict[str, Any]]] = {}
        general_unmatched: List[Dict[str, Any]] = []

        for item in records:
            original_title = item.get('name', '')
            if not original_title:
                continue

            rec_meta = {
                'id': item.get('id'),
                'original_title': original_title,
                'startAt': item.get('startAt') or 0,
                'ruleId': item.get('ruleId'),
            }

            # 4-1. ユーザー辞書マッチング（最長一致・NFKC・前半優先・エイリアス）
            matched_name = find_program_name_in_dict(original_title, dict_entries)
            if matched_name:
                add_to_group(matched_name, 'user_dict', {**rec_meta, 'matched_by': 'user_dict'})
                continue

            extracted = extract_program_name(original_title)
            head, _ = split_title_head_and_sub(original_title)
            unmatched_obj = {
                'extracted': extracted,
                'norm_extracted': normalize_for_match(extracted),
                'norm_head': normalize_for_match(head),
                'record': rec_meta,
            }

            rule_id = item.get('ruleId')
            if rule_id is not None:
                rule_buckets.setdefault(rule_id, []).append(unmatched_obj)
            else:
                general_unmatched.append(unmatched_obj)

        # 4-2. EPGStation 予約ルール（ruleId）によるマッチング・グルーピング
        for rule_id, bucket_items in rule_buckets.items():
            rule_kw = rules_map.get(rule_id, '')
            remaining_in_rule: List[Dict[str, Any]] = []

            if is_clean_rule_keyword(rule_kw) and not is_series_slot_rule(rule_kw, bucket_items):
                norm_kw = normalize_for_match(rule_kw)
                clean_kw = simple_clean_title(rule_kw)
                for obj in bucket_items:
                    # タイトル前半にルールキーワードが含まれていれば番組名ルールとみなす
                    if norm_kw in obj['norm_head']:
                        add_to_group(clean_kw, 'rule', {**obj['record'], 'matched_by': 'rule'})
                    else:
                        remaining_in_rule.append(obj)
            elif is_clean_rule_keyword(rule_kw) and is_series_slot_rule(rule_kw, bucket_items):
                # ドラマ枠ルール（日曜劇場など）は枠名でまとめず、個別の作品名ごとに細分化する
                for obj in bucket_items:
                    if not is_drama_slot_name(rule_kw):
                        inner = extract_quoted_title_after_prefix(obj['record']['original_title'], rule_kw)
                        if inner:
                            ext = extract_program_name(inner)
                            obj = {
                                **obj,
                                'extracted': ext,
                                'norm_extracted': normalize_for_match(ext),
                            }
                    remaining_in_rule.append(obj)
            else:
                remaining_in_rule = bucket_items

            # 同一ルール内で2件以上残った場合、共通接頭辞でまとまる組だけルールマッチとして確定
            if len(remaining_in_rule) >= 2:
                sub_clusters = cluster_unmatched_records(remaining_in_rule, matched_by_label='rule')
                for prog_name, recs in sub_clusters.items():
                    if len(recs) >= 2:
                        for rec in recs:
                            add_to_group(prog_name, 'rule', rec)
                    else:
                        # 1件だけの孤立レコードは一般クラスタリングへ回す（出演者ルール誤統合防止）
                        rec = recs[0]
                        ext = extract_program_name(rec['original_title'])
                        head, _ = split_title_head_and_sub(rec['original_title'])
                        general_unmatched.append({
                            'extracted': ext,
                            'norm_extracted': normalize_for_match(ext),
                            'norm_head': normalize_for_match(head),
                            'record': rec,
                        })
            elif remaining_in_rule:
                general_unmatched.extend(remaining_in_rule)

        # 4-3. 未一致タイトルを『抽出名一致 → 共通接頭辞(LCP) → 類似度』でグルーピング
        if general_unmatched:
            auto_clusters = cluster_unmatched_records(general_unmatched, matched_by_label='similarity')
            for prog_name, recs in auto_clusters.items():
                for rec in recs:
                    add_to_group(prog_name, 'similarity', rec)

        # 5. 結果を整形
        result = []
        for group in merged_groups.values():
            records_list = group['records']
            sample_records = sorted(records_list, key=lambda x: x.get('startAt', 0), reverse=True)[:5]
            sample_records_formatted = [
                {
                    'id': rec['id'],
                    'original_title': rec['original_title'],
                }
                for rec in sample_records
            ]
            result.append({
                'program_name': group['program_name'],
                'count': len(records_list),
                'match_method': group['match_method'],
                'sample_records': sample_records_formatted,
            })

        result.sort(key=lambda x: x['count'], reverse=True)

        dict_matched_count = sum(1 for p in result if p['match_method'] == 'user_dict')
        rule_matched_count = sum(1 for p in result if p['match_method'] == 'rule')
        similarity_matched_count = sum(1 for p in result if p['match_method'] == 'similarity')

        return jsonify({
            'status': 'success',
            'total_records': len(records),
            'unique_programs': len(result),
            'programs': result,
            'dict_matched': dict_matched_count,
            'rule_matched': rule_matched_count,
            'similarity_matched': similarity_matched_count,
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
