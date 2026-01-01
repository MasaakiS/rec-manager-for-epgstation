#!/usr/bin/env python3
"""
EPGStation 録画データ管理ツール
docker-mirakurun-epgstationの録画データを一覧表示・削除するWebアプリケーション
"""

from flask import Flask, render_template, jsonify, request, send_from_directory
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
        
        response = requests.get(api_url, params=params, timeout=10)
        response.raise_for_status()
        
        data = response.json()
        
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
        
        for recorded_id in ids:
            try:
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
