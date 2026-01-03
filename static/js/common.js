/**
 * 共通機能 - 複数ページで使用される関数
 */

// HTMLエスケープ
function escapeHtml(text) {
    const map = {
        '&': '&amp;',
        '<': '&lt;',
        '>': '&gt;',
        '"': '&quot;',
        "'": '&#039;'
    };
    return text ? text.replace(/[&<>"']/g, m => map[m]) : '';
}

// ファイルサイズをフォーマット
function formatFileSize(bytes) {
    if (!bytes) return '不明';
    const units = ['B', 'KB', 'MB', 'GB', 'TB'];
    let size = bytes;
    let unitIndex = 0;
    while (size >= 1024 && unitIndex < units.length - 1) {
        size /= 1024;
        unitIndex++;
    }
    return `${size.toFixed(2)} ${units[unitIndex]}`;
}

// キーワード分析を実行
async function analyzeKeywords() {
    const response = await fetch('/api/analyze/keywords');
    const data = await response.json();
    
    if (data.status === 'error') {
        return { error: data.message };
    }
    
    return data;
}

// モーダルを閉じる
function closeModal(modalId) {
    const modal = document.getElementById(modalId);
    if (modal) {
        modal.style.display = 'none';
    }
}

// メッセージを表示
function showMessage(message, type = 'info') {
    const messageDiv = document.createElement('div');
    messageDiv.className = `message ${type}`;
    messageDiv.textContent = message;
    
    // メッセージコンテナが存在しなければ作成
    let messageContainer = document.getElementById('message-container');
    if (!messageContainer) {
        messageContainer = document.createElement('div');
        messageContainer.id = 'message-container';
        messageContainer.style.position = 'fixed';
        messageContainer.style.top = '20px';
        messageContainer.style.right = '20px';
        messageContainer.style.zIndex = '10000';
        document.body.appendChild(messageContainer);
    }
    
    messageContainer.appendChild(messageDiv);
    setTimeout(() => messageDiv.remove(), 5000);
}
