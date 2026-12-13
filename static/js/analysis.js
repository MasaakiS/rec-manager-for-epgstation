/**
 * 分析ウィンドウ専用スクリプト
 */

let currentSortType = 'count';
let currentFilterMethod = 'all';

// ページロード時の処理
document.addEventListener('DOMContentLoaded', async function() {
    await runAnalysis();
});

// 分析を実行して描画
async function runAnalysis() {
    const content = document.getElementById('analysis-content');
    content.innerHTML = `
        <div class="loading">
            <div class="spinner"></div>
            <p>番組名を分析中...</p>
        </div>
    `;

    try {
        const data = await analyzeKeywords();
        if (data.error) {
            content.innerHTML = `<p style="color: red;">エラー: ${escapeHtml(data.error)}</p>`;
            return;
        }
        displayAnalysisResults(data);
    } catch (error) {
        content.innerHTML = `<p style="color: red;">エラー: ${escapeHtml(error.message || String(error))}</p>`;
    }
}

// 分析結果を表示
function displayAnalysisResults(data) {
    const content = document.getElementById('analysis-content');
    const programs = data.programs || [];
    const maxCount = programs.length > 0 ? Math.max(...programs.map(p => p.count)) : 1;

    window.analysisData = programs;
    window.analysisMaxCount = maxCount;
    window.displayedAnalysisData = programs;

    const html = `
        <div class="stats-grid">
            <div class="stat-card">
                <h3>${data.total_records}</h3>
                <p>分析対象録画数</p>
            </div>
            <div class="stat-card">
                <h3>${data.unique_programs}</h3>
                <p>番組名数</p>
            </div>
            <div class="stat-card">
                <h3>${data.dict_matched || 0}</h3>
                <p>📖 辞書マッチ</p>
            </div>
            <div class="stat-card">
                <h3>${data.rule_matched || 0}</h3>
                <p>📋 ルールマッチ</p>
            </div>
            <div class="stat-card">
                <h3>${data.similarity_matched || 0}</h3>
                <p>🔍 自動抽出</p>
            </div>
        </div>
        <div class="toolbar">
            <div class="filter-group">
                <span style="font-weight: 600; color: #495057;">絞り込み:</span>
                <button class="filter-btn ${currentFilterMethod === 'all' ? 'filter-btn-active' : ''}" onclick="filterAnalysisResults('all', this)">すべて</button>
                <button class="filter-btn ${currentFilterMethod === 'user_dict' ? 'filter-btn-active' : ''}" onclick="filterAnalysisResults('user_dict', this)">📖 辞書</button>
                <button class="filter-btn ${currentFilterMethod === 'rule' ? 'filter-btn-active' : ''}" onclick="filterAnalysisResults('rule', this)">📋 ルール</button>
                <button class="filter-btn ${currentFilterMethod === 'similarity' ? 'filter-btn-active' : ''}" onclick="filterAnalysisResults('similarity', this)">🔍 自動抽出</button>
            </div>
            <div class="sort-group">
                <button id="sort-by-count" class="sort-btn ${currentSortType === 'count' ? 'sort-btn-active' : ''}" onclick="sortAnalysisResults('count', this)">
                    📊 ヒット数
                </button>
                <button id="sort-by-name" class="sort-btn ${currentSortType === 'name' ? 'sort-btn-active' : ''}" onclick="sortAnalysisResults('name', this)">
                    🔤 番組名
                </button>
            </div>
        </div>
        <div class="keywords-grid" id="keywords-grid"></div>
    `;

    content.innerHTML = html;
    applyFilterAndSort();
}

function applyFilterAndSort() {
    if (!window.analysisData) return;

    let list = [...window.analysisData];
    if (currentFilterMethod !== 'all') {
        list = list.filter(item => item.match_method === currentFilterMethod);
    }

    if (currentSortType === 'count') {
        list.sort((a, b) => b.count - a.count);
    } else if (currentSortType === 'name') {
        list.sort((a, b) => a.program_name.localeCompare(b.program_name, 'ja'));
    }

    window.displayedAnalysisData = list;
    renderAnalysisResults(list, window.analysisMaxCount || 1);
}

// 分析結果をレンダリング
function renderAnalysisResults(programs, maxCount) {
    const keywordsGrid = document.getElementById('keywords-grid');
    if (!keywordsGrid) return;

    if (programs.length === 0) {
        keywordsGrid.innerHTML = '<div style="text-align:center; padding:30px; color:#6c757d;">該当する番組がありません</div>';
        return;
    }

    let html = '';
    programs.forEach((item, index) => {
        const percentage = Math.min(100, (item.count / maxCount) * 100);

        let matchBadge = '<span class="match-badge badge-auto">🔍 自動</span>';
        if (item.match_method === 'user_dict') {
            matchBadge = '<span class="match-badge badge-dict">📖 辞書</span>';
        } else if (item.match_method === 'rule') {
            matchBadge = '<span class="match-badge badge-rule">📋 ルール</span>';
        }

        const addDictBtn = item.match_method !== 'user_dict'
            ? `<button class="btn-add-dict" onclick="openQuickDictModal(event, ${index})" title="ユーザー辞書に追加">📖 辞書に追加</button>`
            : '';

        let sampleTitles = '';
        if (item.sample_records && item.sample_records.length > 0) {
            sampleTitles = '<div class="sample-titles">';
            sampleTitles += '例: ' + item.sample_records.slice(0, 2).map(rec =>
                escapeHtml(rec.original_title.substring(0, 48) + (rec.original_title.length > 48 ? '...' : ''))
            ).join(' / ');
            sampleTitles += '</div>';
        }

        html += `
            <div class="keyword-item" onclick="selectProgramByIndex(${index})" title="クリックしてメイン画面で検索">
                <div class="keyword-header">
                    <span class="keyword-text">${index + 1}. ${escapeHtml(item.program_name)}${matchBadge}</span>
                    <div class="keyword-actions">
                        ${addDictBtn}
                        <span class="keyword-count">${item.count}件</span>
                    </div>
                </div>
                <div class="keyword-bar">
                    <div class="keyword-bar-fill" style="width: ${percentage}%"></div>
                </div>
                ${sampleTitles}
            </div>
        `;
    });

    keywordsGrid.innerHTML = html;
}

// 絞り込み切り替え
function filterAnalysisResults(method, buttonElement) {
    currentFilterMethod = method;
    document.querySelectorAll('.filter-btn').forEach(btn => btn.classList.remove('filter-btn-active'));
    if (buttonElement) buttonElement.classList.add('filter-btn-active');
    applyFilterAndSort();
}

// 分析結果をソート
function sortAnalysisResults(sortType, buttonElement) {
    currentSortType = sortType;
    document.querySelectorAll('.sort-btn').forEach(btn => btn.classList.remove('sort-btn-active'));
    if (buttonElement) buttonElement.classList.add('sort-btn-active');
    applyFilterAndSort();
}

// 番組を選択（オーナーウィンドウに通知）
function selectProgramByIndex(index) {
    const item = window.displayedAnalysisData && window.displayedAnalysisData[index];
    if (!item) return;
    selectProgram(item.program_name);
}

function selectProgram(programName) {
    if (window.opener) {
        window.opener.postMessage({
            action: 'selectProgram',
            program_name: programName
        }, window.location.origin);
        window.close();
    } else {
        const event = new CustomEvent('programSelected', { detail: { programName: programName } });
        window.parent.document.dispatchEvent(event);
        window.close();
    }
}

// =========================================
// ワンクリック辞書登録モーダル
// =========================================

function openQuickDictModal(event, index) {
    event.stopPropagation();
    const item = window.displayedAnalysisData && window.displayedAnalysisData[index];
    if (!item) return;

    document.getElementById('quick-dict-name').value = item.program_name || '';
    document.getElementById('quick-dict-aliases').value = '';
    document.getElementById('quick-dict-desc').value = '';

    const samplesContainer = document.getElementById('quick-dict-samples');
    if (item.sample_records && item.sample_records.length > 0) {
        const itemsHtml = item.sample_records
            .map(rec => `<li>${escapeHtml(rec.original_title)}</li>`)
            .join('');
        samplesContainer.innerHTML = `<ul>${itemsHtml}</ul>`;
    } else {
        samplesContainer.innerHTML = '<span>サンプルなし</span>';
    }

    document.getElementById('quick-dict-modal').style.display = 'block';
    document.getElementById('quick-dict-name').focus();
}

function closeQuickDictModal() {
    document.getElementById('quick-dict-modal').style.display = 'none';
}

async function submitQuickDictEntry() {
    const programName = document.getElementById('quick-dict-name').value.trim();
    const aliases = document.getElementById('quick-dict-aliases').value.trim();
    const description = document.getElementById('quick-dict-desc').value.trim();

    if (!programName) {
        showMessage('番組名を入力してください', 'error');
        return;
    }

    try {
        const response = await fetch('/api/user_dict', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                program_name: programName,
                description: description,
                aliases: aliases
            })
        });
        const data = await response.json();

        if (data.status === 'ok') {
            closeQuickDictModal();
            showMessage(`「${programName}」を辞書に追加しました`, 'success');
            if (window.opener) {
                window.opener.postMessage({ action: 'dictUpdated' }, window.location.origin);
            }
            await runAnalysis();
        } else {
            showMessage('エラー: ' + (data.message || '登録に失敗しました'), 'error');
        }
    } catch (error) {
        showMessage('辞書への追加に失敗しました: ' + error.message, 'error');
    }
}

window.addEventListener('click', function(event) {
    const modal = document.getElementById('quick-dict-modal');
    if (event.target === modal) {
        closeQuickDictModal();
    }
});
