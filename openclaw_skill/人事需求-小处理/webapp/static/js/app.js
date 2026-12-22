let selectedFile = null;
let currentMode = 'merge';
let processedFilename = null;

const uploadZone = document.getElementById('uploadZone');
const fileInput = document.getElementById('fileInput');
const fileInfo = document.getElementById('fileInfo');
const fileName = document.getElementById('fileName');
const processBtn = document.getElementById('processBtn');
const processBtnText = document.getElementById('processBtnText');
const processSpinner = document.getElementById('processSpinner');
const resultPlaceholder = document.getElementById('resultPlaceholder');
const resultContent = document.getElementById('resultContent');
const resultStatus = document.getElementById('resultStatus');
const resultStats = document.getElementById('resultStats');
const downloadBtn = document.getElementById('downloadBtn');
const updateSheetInput = document.getElementById('updateSheetInput');

uploadZone.addEventListener('click', () => fileInput.click());

uploadZone.addEventListener('dragover', (e) => {
    e.preventDefault();
    uploadZone.classList.add('dragover');
});

uploadZone.addEventListener('dragleave', () => {
    uploadZone.classList.remove('dragover');
});

uploadZone.addEventListener('drop', (e) => {
    e.preventDefault();
    uploadZone.classList.remove('dragover');
    if (e.dataTransfer.files.length > 0) {
        handleFile(e.dataTransfer.files[0]);
    }
});

fileInput.addEventListener('change', (e) => {
    if (e.target.files.length > 0) {
        handleFile(e.target.files[0]);
    }
});

function handleFile(file) {
    if (!file.name.endsWith('.xlsx')) {
        showToast('请选择 .xlsx 格式的文件', 'error');
        return;
    }
    selectedFile = file;
    fileName.textContent = file.name;
    fileInfo.style.display = 'flex';
    processBtn.disabled = false;
    resultPlaceholder.style.display = 'block';
    resultContent.style.display = 'none';
    processedFilename = null;
}

function resetFile() {
    selectedFile = null;
    fileInput.value = '';
    fileInfo.style.display = 'none';
    processBtn.disabled = true;
    processedFilename = null;
}

function selectMode(el, mode) {
    document.querySelectorAll('.mode-option').forEach(o => o.classList.remove('active'));
    el.classList.add('active');
    currentMode = mode;
    updateSheetInput.style.display = mode === 'update' ? 'block' : 'none';
}

function showToast(msg, type) {
    const toast = document.createElement('div');
    toast.className = `toast toast-${type}`;
    const icon = type === 'success' ? 'bi-check-circle-fill' : type === 'error' ? 'bi-x-circle-fill' : 'bi-info-circle-fill';
    toast.innerHTML = `<i class="bi ${icon}"></i> ${msg}`;
    document.body.appendChild(toast);
    setTimeout(() => {
        toast.style.opacity = '0';
        toast.style.transform = 'translateY(-20px)';
        setTimeout(() => toast.remove(), 300);
    }, 3000);
}

async function processFile() {
    if (!selectedFile) return;

    processBtn.disabled = true;
    processBtnText.textContent = '处理中...';
    processSpinner.style.display = 'inline-block';

    const formData = new FormData();
    formData.append('file', selectedFile);
    formData.append('mode', currentMode);
    if (currentMode === 'update') {
        formData.append('update_sheet', document.getElementById('updateSheetName').value.trim() || '主机详情更新表');
    }

    try {
        const response = await fetch('/api/process', { method: 'POST', body: formData });
        const data = await response.json();

        resultPlaceholder.style.display = 'none';
        resultContent.style.display = 'block';

        if (data.success) {
            processedFilename = data.download_url.split('/').pop();
            resultStatus.className = 'result-status success';
            resultStatus.innerHTML = `<i class="bi bi-check-circle-fill"></i> ${data.message}`;

            if (currentMode === 'merge') {
                resultStats.innerHTML = `
                    <div class="stat-item">
                        <div class="stat-value">${data.record_count || 0}</div>
                        <div class="stat-label">记录总数</div>
                    </div>
                    <div class="stat-item">
                        <div class="stat-value">${data.dept_count || 0}</div>
                        <div class="stat-label">处理部门</div>
                    </div>
                `;
            } else {
                resultStats.innerHTML = `
                    <div class="stat-item">
                        <div class="stat-value">${data.updated_count || 0}</div>
                        <div class="stat-label">更新条数</div>
                    </div>
                    <div class="stat-item">
                        <div class="stat-value">${data.added_count || 0}</div>
                        <div class="stat-label">新增条数</div>
                    </div>
                `;
            }
            showToast('处理成功！', 'success');
        } else {
            resultStatus.className = 'result-status error';
            resultStatus.innerHTML = `<i class="bi bi-x-circle-fill"></i> ${data.message}`;
            resultStats.innerHTML = '';
            showToast(data.message, 'error');
        }
    } catch (err) {
        resultPlaceholder.style.display = 'none';
        resultContent.style.display = 'block';
        resultStatus.className = 'result-status error';
        resultStatus.innerHTML = `<i class="bi bi-x-circle-fill"></i> 请求失败：${err.message}`;
        resultStats.innerHTML = '';
        showToast('请求失败，请检查网络连接', 'error');
    } finally {
        processBtn.disabled = false;
        processBtnText.textContent = '开始处理';
        processSpinner.style.display = 'none';
    }
}

function downloadResult() {
    if (!processedFilename) return;
    window.location.href = `/api/download/${processedFilename}`;
}

function downloadTemplate() {
    window.location.href = '/api/download-template';
}

const style = document.createElement('style');
style.textContent = `
.toast {
    position: fixed;
    top: 20px;
    right: 20px;
    padding: 12px 20px;
    border-radius: 10px;
    color: #fff;
    font-size: 14px;
    display: flex;
    align-items: center;
    gap: 8px;
    z-index: 9999;
    box-shadow: 0 8px 24px rgba(0,0,0,0.15);
    transition: all 0.3s ease;
    animation: slideInRight 0.3s ease;
}
.toast-success { background: #52c41a; }
.toast-error { background: #ff4d4f; }
.toast-info { background: #4096ff; }
@keyframes slideInRight {
    from { transform: translateX(100%); opacity: 0; }
    to { transform: translateX(0); opacity: 1; }
}
`;
document.head.appendChild(style);
