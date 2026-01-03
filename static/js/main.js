/**
 * メインページ専用スクリプト
 */

let recordedData = [];
let filteredData = [];
let selectedIds = new Set();
let config = {};
let currentSort = 'date-desc';
let searchQuery = '';
let encodeOptions = [];

// HLS.jsとmpegts.jsインスタンス
let hls = null;
let mpegtsPlayer = null;

// =========================================
// 初期化
// =========================================

// ページロード時の処理
document.addEventListener('DOMContentLoaded', async function() {
    console.log('[DEBUG-INIT] DOMContentLoaded イベント発火');
    
    console.log('[DEBUG-INIT] loadConfig() を実行中...');
    await loadConfig();
    
    console.log('[DEBUG-INIT] loadEncodeOptions() を実行中...');
    await loadEncodeOptions();
    
    console.log('[DEBUG-INIT] loadRecorded() を実行中...');
    await loadRecorded();
    console.log('[DEBUG-INIT] loadRecorded() 完了');
    
    console.log('[DEBUG-INIT] loadDictCount() を実行中...');
    loadDictCount();
    console.log('[DEBUG-INIT] ページ初期化完了');
});

// 設定を読み込む
async function loadConfig() {
    try {
        const response = await fetch('/api/config');
        const data = await response.json();
        config = data;
        document.getElementById('epgstation-url').value = config.epgstation_url || '';
    } catch (error) {
        console.error('設定の読み込みエラー:', error);
    }
}

// エンコードオプションを読み込む
async function loadEncodeOptions() {
    try {
        const response = await fetch('/api/encode/options');
        const data = await response.json();
        if (data.status === 'ok') {
            encodeOptions = data.options || [];
            updateEncodeSelect();
        }
    } catch (error) {
        console.error('エンコードオプションの読み込みエラー:', error);
    }
}

// EPGStationのベースURLを決定
function resolveEpgstationUrl() {
    const fallback = `${window.location.protocol}//${window.location.hostname}:8888`;
    const configured = (config?.epgstation_url || '').trim();
    if (!configured) return fallback;
    try {
        const urlObj = new URL(configured);
        const isLocal = ['localhost', '127.0.0.1', '0.0.0.0'].includes(urlObj.hostname);
        if (isLocal) {
            urlObj.hostname = window.location.hostname;
            if (!urlObj.port) urlObj.port = '8888';
        }
        return urlObj.toString().replace(/\/$/, '');
    } catch (e) {
        return fallback;
    }
}

// エンコードセレクトボックスを更新
function updateEncodeSelect() {
    const select = document.getElementById('encode-mode-select');
    if (encodeOptions.length === 0) {
        select.innerHTML = '<option value="">エンコード設定が見つかりません</option>';
    } else {
        select.innerHTML = encodeOptions.map(opt => 
            `<option value="${escapeHtml(opt.name || opt.mode || opt)}">${escapeHtml(opt.name || opt.mode || opt)}</option>`
        ).join('');
    }
}

// 設定を更新
async function updateConfig() {
    const url = document.getElementById('epgstation-url').value;
    try {
        const response = await fetch('/api/config', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify({ epgstation_url: url })
        });
        const data = await response.json();
        if (data.status === 'ok') {
            showMessage('設定を保存しました', 'success');
            config = data.config;
            await loadRecorded();
        }
    } catch (error) {
        showMessage('設定の保存に失敗しました: ' + error.message, 'error');
    }
}

// =========================================
// 録画データ管理
// =========================================

// 録画データを読み込む
async function loadRecorded() {
    const content = document.getElementById('content');
    content.innerHTML = '<div class="loading"><div class="spinner"></div><div>読み込み中...</div></div>';

    try {
        const timestamp = new Date().getTime();
        const url = `/api/recorded?limit=1000&_t=${timestamp}`;
        console.log('[DEBUG] Fetching:', url);
        
        const response = await fetch(url);
        console.log('[DEBUG] Response status:', response.status);
        
        const data = await response.json();
        console.log('[DEBUG] Response data:', data);

        if (data.status === 'error') {
            throw new Error(data.message);
        }

        recordedData = data.records || [];
        console.log('[DEBUG] recordedData loaded, count:', recordedData.length);
        
        if (recordedData.length > 0) {
            console.log('[DEBUG] Sample data (first):', recordedData[0]);
        }
        
        document.getElementById('total-count').textContent = data.total || 0;
        updateTotalSize();
        selectedIds.clear();
        updateSelectedCount();
        applyFiltersAndSort();

    } catch (error) {
        console.error('[DEBUG] Error in loadRecorded:', error);
        content.innerHTML = `
            <div class="error">
                <strong>エラー:</strong> ${error.message}<br>
                EPGStationのURLが正しいか、サービスが起動しているか確認してください。
            </div>
        `;
    }
}

// 録画の総ファイルサイズを取得
function getTotalFileSize(record) {
    if (record.fileSize) return record.fileSize;
    if (record.videoFiles && record.videoFiles.length > 0) {
        return record.videoFiles.reduce((total, file) => total + (file.size || 0), 0);
    }
    return 0;
}

// 時間をフォーマット（ミリ秒をHH:mm形式に）
function formatDuration(record) {
    let ms;
    
    // durationフィールドがあれば使用、なければstartAtとendAtから計算
    if (record.duration && record.duration > 0) {
        ms = record.duration;
    } else if (record.startAt && record.endAt) {
        ms = record.endAt - record.startAt;
    } else {
        return '-';
    }
    
    if (ms <= 0) return '-';
    const totalSeconds = Math.floor(ms / 1000);
    const hours = Math.floor(totalSeconds / 3600);
    const minutes = Math.floor((totalSeconds % 3600) / 60);
    if (hours > 0) {
        return `${hours}:${String(minutes).padStart(2, '0')}h`;
    }
    return `${minutes}m`;
}

// =========================================
// 検索とフィルタリング
// =========================================

// 検索を適用
function applySearch() {
    searchQuery = document.getElementById('search-input').value.trim();
    applyFiltersAndSort();
}

// 検索をクリア
function clearSearch() {
    document.getElementById('search-input').value = '';
    searchQuery = '';
    applyFiltersAndSort();
}

// Enterキーで検索
function handleSearch(event) {
    if (event.key === 'Enter') {
        applySearch();
    }
}

// ソートを適用
function applySort() {
    currentSort = document.getElementById('sort-select').value;
    applyFiltersAndSort();
}

// 文字列を正規化（全角・半角を統一）
function normalizeString(str) {
    if (!str) return '';

    // NFKCで全角英数を半角化し、表記ゆれを減らす
    let normalized = str.normalize('NFKC');

    // 放送フラグ [字][デ][新][終] などを除去（スペースも残さない）
    normalized = normalized.replace(/\[[^\]]*\]/g, '');

    // 全角句読点や記号をASCIIに寄せる
    const punctMap = {
        '，': ',', '．': '.', '、': ',', '・': ' ',
        '：': ':', '；': ';', '！': '!', '？': '?',
        '（': '(', '）': ')', '［': '[', '］': ']', '【': '[', '】': ']',
        '「': '"', '」': '"', '『': '"', '』': '"',
        '－': '-', 'ー': '-', '―': '-', '〜': '~',
        '／': '/', '＼': '\\'
    };
    normalized = normalized.replace(/[，．、・：；！？“”"''（）［］【】「」『』－ー―〜／＼]/g, (ch) => punctMap[ch] || ch);

    // 全角スペース→半角、連続空白を1つに圧縮
    normalized = normalized.replace(/　/g, ' ');
    normalized = normalized.replace(/\s+/g, ' ');

    return normalized.trim().toLowerCase();
}

// フィルタとソートを適用
function applyFiltersAndSort() {
    // 検索フィルタ
    if (searchQuery) {
        filteredData = recordedData.filter(record => {
            const name = normalizeString(record.name || '');
            const query = normalizeString(searchQuery);
            return name.includes(query);
        });
    } else {
        filteredData = [...recordedData];
    }

    // ソート
    filteredData.sort((a, b) => {
        switch (currentSort) {
            case 'date-desc':
                return (b.startAt || 0) - (a.startAt || 0);
            case 'date-asc':
                return (a.startAt || 0) - (b.startAt || 0);
            case 'name-asc':
                return (a.name || '').localeCompare(b.name || '', 'ja');
            case 'name-desc':
                return (b.name || '').localeCompare(a.name || '', 'ja');
            case 'size-desc':
                return getTotalFileSize(b) - getTotalFileSize(a);
            case 'size-asc':
                return getTotalFileSize(a) - getTotalFileSize(b);
            case 'channel-asc':
                return (a.channelName || '').localeCompare(b.channelName || '', 'ja');
            default:
                return 0;
        }
    });

    document.getElementById('display-count').textContent = filteredData.length;
    renderTable();
}

// テーブルをレンダリング
function renderTable() {
    const content = document.getElementById('content');

    if (filteredData.length === 0) {
        const message = searchQuery 
            ? `「${searchQuery}」に一致する録画データが見つかりませんでした`
            : '録画データがありません';
        content.innerHTML = `
            <div class="empty-state">
                <div class="empty-state-icon">📭</div>
                <h2>${message}</h2>
                <p>EPGStationに録画データが存在しないか、接続に問題がある可能性があります。</p>
            </div>
        `;
        return;
    }

    let html = `
        <table class="recorded-table">
            <thead>
                <tr>
                    <th class="checkbox-col">
                        <input type="checkbox" id="select-all-checkbox" onchange="toggleSelectAll(this)">
                    </th>
                    <th>番組名</th>
                    <th>チャンネル</th>
                    <th>日時</th>
                    <th>時間</th>
                    <th>サイズ</th>
                    <th>形式</th>
                    <th>状態</th>
                    <th style="width: 80px;">再生</th>
                </tr>
            </thead>
            <tbody>
    `;

    filteredData.forEach(record => {
        const startDate = new Date(record.startAt);
        const fileSize = formatFileSize(getTotalFileSize(record));
        const duration = formatDuration(record);
        const isChecked = selectedIds.has(record.id) ? 'checked' : '';
        const rowClass = selectedIds.has(record.id) ? 'selected' : '';

        html += `
                <tr class="${rowClass}">
                    <td class="checkbox-col">
                        <input type="checkbox" ${isChecked} 
                               onchange="toggleSelect(${record.id}, this.checked)"
                               ${record.isEncoding ? 'disabled' : ''}>
                    </td>
                    <td>
                        <div class="program-name">${escapeHtml(record.name)}</div>
                        ${record.description ? `<div class="program-info">${escapeHtml(record.description.substring(0, 100))}${record.description.length > 100 ? '...' : ''}</div>` : ''}
                    </td>
                    <td>
                        <span class="channel-badge">${escapeHtml(record.channelName)}</span>
                    </td>
                    <td>
                        <div>${startDate.toLocaleDateString('ja-JP')}</div>
                        <div class="program-info">${startDate.toLocaleTimeString('ja-JP')}</div>
                    </td>
                    <td>
                        <span style="font-weight: 600; color: #667eea;">${duration}</span>
                    </td>
                    <td>
                        <span class="file-size">${fileSize}</span>
                    </td>
                    <td>
                        <span style="font-size: 0.85em; color: #666;">${record.fileFormat || '-'}</span>
                    </td>
                    <td>
                        ${record.isProtected ? '<span class="protected-badge">保護</span>' : ''}
                        ${record.isEncoding ? '<span class="encoding-badge">エンコード中</span>' : ''}
                    </td>
                    <td>
                        ${record.videoFiles && record.videoFiles.length > 0 ? 
                            `<button class="btn-play" onclick="playVideo(${record.id}, '${escapeHtml(record.name).replace(/'/g, "\\'")}')">▶ 再生</button>` : 
                            '<span style="color: #999;">-</span>'
                        }
                    </td>
                </tr>
        `;
    });

    html += `
            </tbody>
        </table>
    `;

    content.innerHTML = html;
}

// =========================================
// 選択管理
// =========================================

// 選択切り替え
function toggleSelect(id, checked) {
    if (checked) {
        selectedIds.add(id);
    } else {
        selectedIds.delete(id);
    }
    updateSelectedCount();
    applyFiltersAndSort();
}

// 全選択切り替え
function toggleSelectAll(checkbox) {
    if (checkbox.checked) {
        selectAll();
    } else {
        deselectAll();
    }
}

// すべて選択
function selectAll() {
    filteredData.forEach(record => {
        if (!record.isEncoding) {
            selectedIds.add(record.id);
        }
    });
    updateSelectedCount();
    applyFiltersAndSort();
}

// 選択解除
function deselectAll() {
    selectedIds.clear();
    updateSelectedCount();
    applyFiltersAndSort();
}

// 選択数を更新
function updateSelectedCount() {
    document.getElementById('selected-count').textContent = selectedIds.size;
    document.getElementById('delete-btn').disabled = selectedIds.size === 0;
    document.getElementById('encode-btn').disabled = selectedIds.size === 0;
    document.getElementById('protect-btn').disabled = selectedIds.size === 0;
    updateSelectedSize();
}

// 選択容量を更新
function updateSelectedSize() {
    let totalBytes = 0;
    recordedData.forEach(record => {
        if (selectedIds.has(record.id)) {
            totalBytes += getTotalFileSize(record);
        }
    });
    document.getElementById('selected-size').textContent = formatFileSize(totalBytes);
}

// 合計容量を更新
function updateTotalSize() {
    let totalBytes = 0;
    recordedData.forEach(record => {
        totalBytes += getTotalFileSize(record);
    });
    document.getElementById('total-size').textContent = formatFileSize(totalBytes);
}

// =========================================
// 動画再生
// =========================================

async function playVideo(recordedId, recordedName) {
    const videoModal = document.getElementById('video-modal');
    const videoPlayer = document.getElementById('video-player');
    const videoSource = document.getElementById('video-source');
    const videoTitle = document.getElementById('video-title');

    // 既存のプレーヤーインスタンスをクリーンアップ
    if (hls) {
        hls.destroy();
        hls = null;
    }
    if (mpegtsPlayer) {
        mpegtsPlayer.destroy();
        mpegtsPlayer = null;
    }

    videoTitle.textContent = recordedName;

    try {
        console.log('[DEBUG] ストリーミング情報を取得中:', recordedId);
        const response = await fetch(`/api/recorded/${recordedId}/stream?format=json`);
        const data = await response.json();
        console.log('[DEBUG] サーバーレスポンス:', data);

        if (data.status === 'error') {
            console.error('[DEBUG] エラー:', data);
            if (data.needsEncoding) {
                showMessage(data.message, 'error');
            } else {
                showMessage('動画の再生に失敗しました: ' + data.message, 'error');
            }
            return;
        }

        if (data.status === 'mpegts') {
            console.log('[DEBUG] TSファイル検出:', data.url);
            const epgstationBase = resolveEpgstationUrl();
            const epgstationUrl = `${epgstationBase}/#/recorded/${recordedId}`;
            showTsPlaybackOptions(data.url, epgstationUrl, data.downloadUrl || data.url, recordedId);
            return;
        }

        if (data.status === 'ts_only') {
            const epgstationBase = resolveEpgstationUrl();
            const encodeUrl = `${epgstationBase}/#/recorded/${data.recordedId}`;
            const downloadUrl = data.downloadUrl;
            showTsPlaybackOptions(data.url, encodeUrl, downloadUrl, data.recordedId);
            return;
        }

        if (data.status === 'hls') {
            console.log('HLSストリーミングを使用:', data.url);
            
            if (Hls.isSupported()) {
                hls = new Hls({
                    debug: false,
                    enableWorker: true,
                    lowLatencyMode: false,
                });
                
                hls.loadSource(data.url);
                hls.attachMedia(videoPlayer);
                
                hls.on(Hls.Events.MANIFEST_PARSED, function() {
                    videoModal.style.display = 'block';
                    videoPlayer.play().catch(error => {
                        console.error('HLS再生エラー:', error);
                        showMessage('動画の再生に失敗しました: ' + error.message, 'error');
                    });
                });
                
                hls.on(Hls.Events.ERROR, function(event, data) {
                    console.error('HLSエラー:', data);
                    if (data.fatal) {
                        showMessage('HLS再生エラー: ' + data.type, 'error');
                    }
                });
            } else if (videoPlayer.canPlayType('application/vnd.apple.mpegurl')) {
                videoSource.src = data.url;
                videoPlayer.load();
                videoModal.style.display = 'block';
                videoPlayer.play().catch(error => {
                    console.error('HLS再生エラー:', error);
                    showMessage('動画の再生に失敗しました: ' + error.message, 'error');
                });
            } else {
                showMessage('お使いのブラウザはHLS再生に対応していません', 'error');
            }
        } else {
            const streamUrl = data.url || `/api/recorded/${recordedId}/stream`;
            videoSource.src = streamUrl;
            videoPlayer.load();
            videoModal.style.display = 'block';
            
            videoPlayer.play().catch(error => {
                console.error('動画再生エラー:', error);
                showMessage('動画の再生に失敗しました: ' + error.message, 'error');
            });
        }
    } catch (error) {
        console.error('ストリーミング情報取得エラー:', error);
        const streamUrl = `/api/recorded/${recordedId}/stream`;
        videoSource.src = streamUrl;
        videoPlayer.load();
        videoModal.style.display = 'block';
        
        videoPlayer.play().catch(error => {
            console.error('動画再生エラー:', error);
            showMessage('動画の再生に失敗しました: ' + error.message, 'error');
        });
    }
}

// 動画プレーヤーを閉じる
function closeVideoPlayer() {
    const videoModal = document.getElementById('video-modal');
    const videoPlayer = document.getElementById('video-player');
    
    if (hls) {
        hls.destroy();
        hls = null;
    }
    if (mpegtsPlayer) {
        mpegtsPlayer.destroy();
        mpegtsPlayer = null;
    }
    
    videoPlayer.pause();
    videoPlayer.currentTime = 0;
    videoModal.style.display = 'none';
}

// =========================================
// TSファイル再生オプション
// =========================================

let currentTsUrl = '';
let currentEpgstationUrl = '';
let currentDownloadUrl = '';
let currentRecordedId = '';

function showTsPlaybackOptions(tsUrl, epgstationUrl, downloadUrl, recordedId) {
    currentTsUrl = tsUrl;
    currentEpgstationUrl = epgstationUrl;
    currentDownloadUrl = downloadUrl;
    currentRecordedId = recordedId;
    
    document.getElementById('ts-url-display').style.display = 'none';
    document.getElementById('ts-options-modal').style.display = 'block';
}

function closeTsOptionsModal() {
    document.getElementById('ts-options-modal').style.display = 'none';
}

function openInVlc() {
    const tsUrl = currentTsUrl || '';
    let normalizedTsUrl = tsUrl.replace(/^vlc:\/\//i, '');
    if (/^https?(\/\/)/i.test(normalizedTsUrl)) {
        normalizedTsUrl = normalizedTsUrl.replace(/^(https?)(\/\/)/i, '$1://');
    }
    const vlcUrl = `vlc://${normalizedTsUrl}`;

    try {
        window.location.href = vlcUrl;
    } catch (e) {
        console.warn('VLC起動試行で例外:', e);
    }

    const iframe = document.createElement('iframe');
    iframe.style.display = 'none';
    iframe.src = vlcUrl;
    document.body.appendChild(iframe);
    setTimeout(() => {
        document.body.removeChild(iframe);
    }, 1000);

    showMessage('VLCを起動しています。反応が無い場合は「URLをコピー」から手動で開いてください。', 'info');
}

function downloadTsFile() {
    if (currentDownloadUrl) {
        window.open(currentDownloadUrl, '_blank');
    } else {
        const a = document.createElement('a');
        a.href = currentTsUrl;
        a.download = `recording_${currentRecordedId}.ts`;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
    }
    showMessage('ダウンロードを開始しました', 'success');
}

function openInEpgstation() {
    if (currentEpgstationUrl) {
        window.open(currentEpgstationUrl, '_blank');
    }
    closeTsOptionsModal();
}

function copyTsUrl() {
    navigator.clipboard.writeText(currentTsUrl).then(() => {
        showMessage('URLをクリップボードにコピーしました', 'success');
        
        const urlDisplay = document.getElementById('ts-url-display');
        urlDisplay.textContent = currentTsUrl;
        urlDisplay.style.display = 'block';
    }).catch(err => {
        const urlDisplay = document.getElementById('ts-url-display');
        urlDisplay.textContent = currentTsUrl;
        urlDisplay.style.display = 'block';
        showMessage('URLを下に表示しました。手動でコピーしてください。', 'info');
    });
}

// =========================================
// 削除・エンコード・保護
// =========================================

function confirmDelete() {
    if (selectedIds.size === 0) return;

    const protectedRecords = filteredData.filter(record => 
        selectedIds.has(record.id) && record.isProtected
    );

    let message = `${selectedIds.size}件の録画データを削除しますか?`;
    
    if (protectedRecords.length > 0) {
        message = `選択した${selectedIds.size}件のうち、${protectedRecords.length}件が保護されています。\n\n保護されている録画は削除されません。先に保護を解除してください。\n\n残りの${selectedIds.size - protectedRecords.length}件を削除しますか?`;
        
        if (selectedIds.size === protectedRecords.length) {
            showMessage('選択した録画はすべて保護されています。削除するには先に保護を解除してください。', 'error');
            return;
        }
    }

    document.getElementById('delete-message').innerHTML = message.replace(/\n/g, '<br>');
    document.getElementById('delete-modal').style.display = 'block';
}

async function executeDelete() {
    closeModal('delete-modal');

    const content = document.getElementById('content');
    content.innerHTML = '<div class="loading"><div class="spinner"></div><div>削除中...</div></div>';

    try {
        const response = await fetch('/api/recorded/batch-delete', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify({ ids: Array.from(selectedIds) })
        });

        const data = await response.json();

        if (data.status === 'ok') {
            let messages = [];
            
            if (data.success_count > 0) {
                messages.push(`${data.success_count}件の録画を削除しました。`);
            }
            
            if (data.protected_count > 0) {
                const protectedNames = data.protected_ids.map(p => p.name).join('、');
                messages.push(`${data.protected_count}件の録画は保護されているため削除されませんでした: ${protectedNames}`);
            }
            
            if (data.error_count > 0) {
                messages.push(`${data.error_count}件の削除に失敗しました。`);
            }
            
            if (data.success_count > 0) {
                showMessage(messages[0], 'success');
            }
            
            if (data.protected_count > 0 || data.error_count > 0) {
                messages.slice(1).forEach(msg => showMessage(msg, 'error'));
            }
            
            console.log('削除完了、2秒後にリストを再読み込みします...');
            await new Promise(resolve => setTimeout(resolve, 2000));
            await loadRecorded();
        } else {
            throw new Error(data.message);
        }

    } catch (error) {
        showMessage('削除に失敗しました: ' + error.message, 'error');
        await loadRecorded();
    }
}

function openEncodeModal() {
    if (selectedIds.size === 0) return;

    document.getElementById('encode-message').textContent = 
        `${selectedIds.size}件の録画データをエンコードします`;
    document.getElementById('encode-modal').style.display = 'block';
}

async function executeEncode() {
    const encodeMode = document.getElementById('encode-mode-select').value;
    const isOutputOriginalDir = document.getElementById('encode-output-original-dir').checked;
    const removeOriginal = document.getElementById('encode-remove-original').checked;

    if (!encodeMode) {
        showMessage('エンコードモードを選択してください', 'error');
        return;
    }

    closeModal('encode-modal');

    const content = document.getElementById('content');
    content.innerHTML = '<div class="loading"><div class="spinner"></div><div>エンコード開始中...</div></div>';

    try {
        const response = await fetch('/api/recorded/batch-encode', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify({ 
                ids: Array.from(selectedIds),
                mode: encodeMode,
                isOutputTheOriginalDirectory: isOutputOriginalDir,
                removeOriginal: removeOriginal
            })
        });

        const data = await response.json();

        if (data.status === 'ok') {
            showMessage(`${data.success_count}件の録画のエンコードを開始しました。`, 'success');
            if (data.error_count > 0) {
                showMessage(`${data.error_count}件のエンコード開始に失敗しました。`, 'error');
            }
            await loadRecorded();
        } else {
            throw new Error(data.message);
        }

    } catch (error) {
        showMessage('エンコード開始に失敗しました: ' + error.message, 'error');
        await loadRecorded();
    }
}

function openProtectModal() {
    if (selectedIds.size === 0) return;

    document.getElementById('protect-message').textContent = 
        `${selectedIds.size}件の録画データの保護設定を変更します`;
    document.getElementById('protect-modal').style.display = 'block';
}

async function executeProtect(isProtected) {
    closeModal('protect-modal');

    const content = document.getElementById('content');
    const action = isProtected ? '保護設定' : '保護解除';
    content.innerHTML = `<div class="loading"><div class="spinner"></div><div>${action}中...</div></div>`;

    try {
        const response = await fetch('/api/recorded/batch-protect', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify({ 
                ids: Array.from(selectedIds),
                isProtected: isProtected
            })
        });

        const data = await response.json();
        console.log('保護設定レスポンス:', data);

        if (data.status === 'ok') {
            showMessage(`${data.success_count}件の録画を${data.action}しました。`, 'success');
            if (data.error_count > 0) {
                showMessage(`${data.error_count}件の${data.action}に失敗しました。`, 'error');
            }
            
            selectedIds.clear();
            await loadRecorded();
        } else {
            throw new Error(data.message);
        }

    } catch (error) {
        showMessage(`${action}に失敗しました: ` + error.message, 'error');
        await loadRecorded();
    }
}

// =========================================
// モーダル管理
// =========================================

function closeModal(modalId) {
    if (modalId) {
        document.getElementById(modalId).style.display = 'none';
    }
}

// モーダルの外側をクリックで閉じる
window.onclick = function(event) {
    const deleteModal = document.getElementById('delete-modal');
    const encodeModal = document.getElementById('encode-modal');
    const protectModal = document.getElementById('protect-modal');
    const tsOptionsModal = document.getElementById('ts-options-modal');
    const dictModal = document.getElementById('dict-modal');
    
    if (event.target === deleteModal) {
        closeModal('delete-modal');
    } else if (event.target === encodeModal) {
        closeModal('encode-modal');
    } else if (event.target === protectModal) {
        closeModal('protect-modal');
    } else if (event.target === tsOptionsModal) {
        closeTsOptionsModal();
    } else if (event.target === dictModal) {
        closeDictModal();
    }
};

// =========================================
// 分析ウィンドウ
// =========================================

// 分析ウィンドウを開く
function openAnalysisWindow() {
    // 別ウィンドウで開く
    const width = 1200;
    const height = 700;
    const left = (window.innerWidth - width) / 2 + window.screenX;
    const top = (window.innerHeight - height) / 2 + window.screenY;
    
    window.open(
        'analysis.html',
        'analysisWindow',
        `width=${width},height=${height},left=${left},top=${top},menubar=no,toolbar=no,location=no,status=no,scrollbars=yes`
    );
}

// 別ウィンドウからのメッセージをリッスン
window.addEventListener('message', function(event) {
    if (event.origin !== window.location.origin) return;
    
    if (event.data && event.data.action === 'selectProgram') {
        const programName = event.data.program_name;
        
        const searchInput = document.getElementById('search-input');
        if (searchInput) {
            searchInput.value = programName;
            applySearch();
        }
    }
});

// =========================================
// 辞書管理
// =========================================

function loadDictCount() {
    fetch('/api/user_dict')
        .then(response => response.json())
        .then(data => {
            if (data.status === 'ok') {
                const count = data.entries.length;
                document.getElementById('dict-count').textContent = `${count}件`;
            }
        })
        .catch(error => {
            console.error('辞書情報の取得に失敗:', error);
        });
}

function openDictModal() {
    const modal = document.getElementById('dict-modal');
    modal.style.display = 'block';
    loadDictEntries();
}

function closeDictModal() {
    const modal = document.getElementById('dict-modal');
    modal.style.display = 'none';
    document.getElementById('dict-program-name').value = '';
    document.getElementById('dict-description').value = '';
}

function loadDictEntries() {
    const container = document.getElementById('dict-entries');
    container.innerHTML = '<div class="dict-empty">読み込み中...</div>';

    fetch('/api/user_dict')
        .then(response => response.json())
        .then(data => {
            if (data.status === 'ok') {
                if (data.entries.length === 0) {
                    container.innerHTML = '<div class="dict-empty">まだエントリがありません</div>';
                } else {
                    let html = '';
                    data.entries.forEach(entry => {
                        html += `
                            <div class="dict-item">
                                <div class="dict-item-info">
                                    <div class="dict-item-name">${escapeHtml(entry.program_name)}</div>
                                    ${entry.description ? `<div class="dict-item-desc">${escapeHtml(entry.description)}</div>` : ''}
                                </div>
                                <button class="dict-item-delete" onclick="deleteDictEntry('${escapeHtml(entry.program_name).replace(/'/g, "\\'")}')">
                                    🗑️ 削除
                                </button>
                            </div>
                        `;
                    });
                    container.innerHTML = html;
                }
                loadDictCount();
            } else {
                container.innerHTML = '<div class="dict-empty">エラー: ' + data.message + '</div>';
            }
        })
        .catch(error => {
            container.innerHTML = '<div class="dict-empty">読み込みエラー</div>';
            console.error('辞書エントリの取得に失敗:', error);
        });
}

function addDictEntry() {
    const programName = document.getElementById('dict-program-name').value.trim();
    const description = document.getElementById('dict-description').value.trim();

    if (!programName) {
        alert('番組名を入力してください');
        return;
    }

    fetch('/api/user_dict', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json'
        },
        body: JSON.stringify({
            program_name: programName,
            description: description
        })
    })
    .then(response => response.json())
    .then(data => {
        if (data.status === 'ok') {
            alert('辞書に追加しました');
            document.getElementById('dict-program-name').value = '';
            document.getElementById('dict-description').value = '';
            loadDictEntries();
        } else {
            alert('エラー: ' + data.message);
        }
    })
    .catch(error => {
        alert('追加に失敗しました');
        console.error('辞書エントリの追加に失敗:', error);
    });
}

function deleteDictEntry(programName) {
    if (!confirm(`「${programName}」を辞書から削除しますか？`)) {
        return;
    }

    fetch('/api/user_dict', {
        method: 'DELETE',
        headers: {
            'Content-Type': 'application/json'
        },
        body: JSON.stringify({
            program_name: programName
        })
    })
    .then(response => response.json())
    .then(data => {
        if (data.status === 'ok') {
            alert('辞書から削除しました');
            loadDictEntries();
        } else {
            alert('エラー: ' + data.message);
        }
    })
    .catch(error => {
        alert('削除に失敗しました');
        console.error('辞書エントリの削除に失敗:', error);
    });
}

function showMessage(message, type) {
    const content = document.getElementById('content');
    const messageDiv = document.createElement('div');
    messageDiv.className = type;
    messageDiv.textContent = message;
    content.insertBefore(messageDiv, content.firstChild);

    setTimeout(() => {
        messageDiv.remove();
    }, 5000);
}
