/**
 * 分析ウィンドウ専用スクリプト
 */

// ページロード時の処理
document.addEventListener('DOMContentLoaded', async function() {
    // キーワード分析を読み込む
    const data = await analyzeKeywords();
    
    if (data.error) {
        document.getElementById('analysis-content').innerHTML = 
            `<p style="color: red;">エラー: ${data.error}</p>`;
        return;
    }
    
    displayAnalysisResults(data);
});

// 分析結果を表示
function displayAnalysisResults(data) {
    const content = document.getElementById('analysis-content');
    
    // 統計情報の表示
    let html = `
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
                <h3>${data.similarity_matched || 0}</h3>
                <p>🔍 類似度マッチ</p>
            </div>
        </div>
        <div style="display: flex; justify-content: space-between; align-items: center; margin: 20px 0 15px 0;">
            <h3 style="margin: 0; color: #495057;">📺 番組名一覧</h3>
            <div style="display: flex; gap: 10px;">
                <button id="sort-by-count" class="sort-btn sort-btn-active" onclick="sortAnalysisResults('count', this)">
                    📊 ヒット数
                </button>
                <button id="sort-by-name" class="sort-btn" onclick="sortAnalysisResults('name', this)">
                    🔤 番組名
                </button>
            </div>
        </div>
        <div class="keywords-grid" id="keywords-grid">
    `;
    
    // 最大カウントを取得
    const maxCount = data.programs.length > 0 ? data.programs[0].count : 1;
    
    // グローバルに保存
    window.analysisData = data.programs;
    window.analysisMaxCount = maxCount;
    
    // 番組名を表示
    renderAnalysisResults(data.programs, maxCount);
    
    html += '</div>';
    content.innerHTML = html;
}

// 分析結果をレンダリング
function renderAnalysisResults(programs, maxCount) {
    let html = '';
    programs.forEach((item, index) => {
        const percentage = (item.count / maxCount) * 100;
        
        // マッチング方法のバッジを表示
        const matchBadge = item.match_method === 'user_dict' 
            ? '<span style="background: #28a745; color: white; padding: 2px 8px; border-radius: 10px; font-size: 0.75em; margin-left: 8px;">📖 辞書</span>'
            : '<span style="background: #007bff; color: white; padding: 2px 8px; border-radius: 10px; font-size: 0.75em; margin-left: 8px;">🔍 類似</span>';
        
        // サンプル録画タイトルを表示
        let sampleTitles = '';
        if (item.sample_records && item.sample_records.length > 0) {
            sampleTitles = '<div style="font-size: 0.85em; color: #6c757d; margin-top: 5px;">';
            sampleTitles += '例: ' + item.sample_records.slice(0, 2).map(rec => 
                escapeHtml(rec.original_title.substring(0, 40) + (rec.original_title.length > 40 ? '...' : ''))
            ).join(', ');
            sampleTitles += '</div>';
        }
        
        html += `
            <div class="keyword-item" onclick="selectProgram('${escapeHtml(item.program_name)}')" title="クリックして検索">
                <div class="keyword-header">
                    <span class="keyword-text">${index + 1}. ${escapeHtml(item.program_name)}${matchBadge}</span>
                    <span class="keyword-count">${item.count}件</span>
                </div>
                <div class="keyword-bar">
                    <div class="keyword-bar-fill" style="width: ${percentage}%"></div>
                </div>
                ${sampleTitles}
            </div>
        `;
    });
    
    const keywordsGrid = document.getElementById('keywords-grid');
    if (keywordsGrid) {
        keywordsGrid.innerHTML = html;
    }
}

// 分析結果をソート
function sortAnalysisResults(sortType, buttonElement) {
    if (!window.analysisData) return;
    
    // ボタンの表示を更新
    document.querySelectorAll('.sort-btn').forEach(btn => btn.classList.remove('sort-btn-active'));
    buttonElement.classList.add('sort-btn-active');
    
    let sortedData = [...window.analysisData];
    
    if (sortType === 'count') {
        // ヒット数でソート（降順）
        sortedData.sort((a, b) => b.count - a.count);
    } else if (sortType === 'name') {
        // 番組名でソート（昇順）
        sortedData.sort((a, b) => a.program_name.localeCompare(b.program_name, 'ja'));
    }
    
    renderAnalysisResults(sortedData, window.analysisMaxCount);
}

// 番組を選択（オーナーウィンドウに通知）
function selectProgram(programName) {
    if (window.opener) {
        // 別ウィンドウで開かれた場合：オーナーウィンドウに通知
        window.opener.postMessage({ 
            action: 'selectProgram', 
            program_name: programName 
        }, window.location.origin);
        window.close();
    } else {
        // モーダルで開かれた場合：ローカルに通知
        const event = new CustomEvent('programSelected', { detail: { programName: programName } });
        window.parent.document.dispatchEvent(event);
        window.close();
    }
}
