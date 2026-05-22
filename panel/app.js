/* ============================================
   AI Video Factory — YouTube Otomasyon Paneli
   Tam JavaScript Uygulama Dosyası
   ============================================ */

// ====== Durum Değişkenleri ======
let currentPage = 'new';              // Aktif sayfa
let uploadedFiles = [];                // Yüklenen dosya nesneleri (görsel/video)
let uploadedFilenames = [];            // Sunucuya yüklenen dosya adları
let features = [];                     // Özellik listesi

let activeSingleTasks = [];            // Aktif tekli render görevleri: { task_id, project_name, status, progress, step, result, error }
let singleInterval = null;             // Tekli görev yoklama zamanlayıcısı

let activeBatchTasks = [];             // Aktif toplu render görevleri: { task_id, project_name, status, progress, step, result, error }
let batchInterval = null;              // Toplu görev yoklama zamanlayıcısı
let batchUploadedFiles = [];           // Toplu yüklenen dosya nesneleri
let currentProjectsPage = 1;           // Sayfa numarası
const projectsPerPage = 6;             // Sayfa başına proje sayısı

// ====== Sayfa Başlık Eşlemeleri ======
const PAGE_CONFIG = {
    new: {
        title: '🎬 Yeni Video Oluştur',
        subtitle: 'AI destekli otomatik video üretimi'
    },
    batch: {
        title: '📦 Toplu Video Üretimi',
        subtitle: 'Çoklu paralel video üretimi ve takibi'
    },
    projects: {
        title: '📁 Projelerim',
        subtitle: 'Tüm video projelerinizi yönetin'
    },
    settings: {
        title: '⚙️ Ayarlar',
        subtitle: 'Uygulama yapılandırması'
    }
};

// ====== DOM Hazır ======
document.addEventListener('DOMContentLoaded', init);

/**
 * Uygulamayı başlat
 */
function init() {
    setupNavigation();
    setupDragAndDrop();
    setupBatchDragAndDrop();
    setupFeatureInput();
    setupLanguageToggle();
    setupFormSubmit();
    setupMobileMenu();
    setupSettings();
    setupBatchPage();
    setupMediaSourceChange();
    setupProjectsPagination();
    loadProjects();
}

/* ============================================
   NAVİGASYON
   ============================================ */

/**
 * Kenar çubuğu navigasyonunu ayarla
 */
function setupNavigation() {
    const navItems = document.querySelectorAll('.nav-item');
    navItems.forEach(item => {
        item.addEventListener('click', () => {
            const page = item.dataset.page;
            if (page === currentPage) return;
            navigateTo(page);
        });
    });
}

/**
 * Belirtilen sayfaya git
 * @param {string} page - Sayfa kimliği
 */
function navigateTo(page) {
    currentPage = page;

    // Navigasyon aktif durumunu güncelle
    document.querySelectorAll('.nav-item').forEach(item => {
        item.classList.toggle('active', item.dataset.page === page);
    });

    // Sayfaları göster / gizle
    document.querySelectorAll('.page-section').forEach(section => {
        section.classList.toggle('active', section.id === `page-${page}`);
    });

    // Başlığı güncelle
    const config = PAGE_CONFIG[page];
    if (config) {
        document.getElementById('page-title').textContent = config.title;
        document.getElementById('page-subtitle').textContent = config.subtitle;
    }

    // Projeler sayfasına gidildiğinde yenile
    if (page === 'projects') {
        currentProjectsPage = 1;
        loadProjects();
    }

    // Ayarlar sayfasına gidildiğinde verileri yükle
    if (page === 'settings') {
        loadSettings();
    }

    // Toplu Üretim sayfasına gidildiğinde listeyi render et
    if (page === 'batch') {
        renderActiveBatchTasks();
    }

    // Mobil menüyü kapat
    closeMobileMenu();
}

/* ============================================
   MOBİL MENÜ
   ============================================ */

function setupMobileMenu() {
    const btn = document.getElementById('mobile-menu-btn');
    const backdrop = document.getElementById('sidebar-backdrop');

    btn.addEventListener('click', toggleMobileMenu);
    backdrop.addEventListener('click', closeMobileMenu);
}

function toggleMobileMenu() {
    const sidebar = document.getElementById('sidebar');
    const backdrop = document.getElementById('sidebar-backdrop');
    sidebar.classList.toggle('open');
    backdrop.classList.toggle('active');
}

function closeMobileMenu() {
    const sidebar = document.getElementById('sidebar');
    const backdrop = document.getElementById('sidebar-backdrop');
    sidebar.classList.remove('open');
    backdrop.classList.remove('active');
}

/* ============================================
   SÜRÜKLE & BIRAK & MEDYA KAYNAĞI DİNAMİK ALANLAR
   ============================================ */

/**
 * Medya kaynağı değiştiğinde yükleme alanını göster/gizle
 */
function setupMediaSourceChange() {
    const select = document.getElementById('input-media-source');
    if (select) {
        select.addEventListener('change', () => {
            const uploadGroup = document.getElementById('media-upload-group');
            if (uploadGroup) {
                if (select.value === 'uploaded') {
                    uploadGroup.classList.remove('hidden');
                } else {
                    uploadGroup.classList.add('hidden');
                }
            }
        });
    }

    const batchSelect = document.getElementById('input-batch-media-source');
    if (batchSelect) {
        batchSelect.addEventListener('change', () => {
            const batchUploadGroup = document.getElementById('batch-media-upload-group');
            if (batchUploadGroup) {
                if (batchSelect.value === 'uploaded') {
                    batchUploadGroup.classList.remove('hidden');
                } else {
                    batchUploadGroup.classList.add('hidden');
                }
            }
        });
    }
}

/**
 * Sürükle & bırak bölgesini ayarla (Tekli)
 */
function setupDragAndDrop() {
    const dropZone = document.getElementById('drop-zone');
    const fileInput = document.getElementById('file-input');

    if (!dropZone || !fileInput) return;

    // Tıklayınca dosya seçici aç
    dropZone.addEventListener('click', () => fileInput.click());

    // Dosya girişi değiştiğinde
    fileInput.addEventListener('change', (e) => {
        handleFiles(e.target.files);
        fileInput.value = ''; // Sıfırla
    });

    // Sürükleme olayları
    dropZone.addEventListener('dragover', (e) => {
        e.preventDefault();
        e.stopPropagation();
        dropZone.classList.add('drag-over');
    });

    dropZone.addEventListener('dragleave', (e) => {
        e.preventDefault();
        e.stopPropagation();
        dropZone.classList.remove('drag-over');
    });

    dropZone.addEventListener('drop', (e) => {
        e.preventDefault();
        e.stopPropagation();
        dropZone.classList.remove('drag-over');
        handleFiles(e.dataTransfer.files);
    });
}

/**
 * Dosyaları işle ve önizleme oluştur (Görsel ve Video Destekli)
 * @param {FileList} fileList - Dosya listesi
 */
function handleFiles(fileList) {
    const files = Array.from(fileList).filter(f => f.type.startsWith('image/') || f.type.startsWith('video/'));

    if (files.length === 0) {
        showToast('Lütfen geçerli görsel veya video dosyaları seçin (MP4, WebM, PNG, JPG vb.).', 'warning');
        return;
    }

    files.forEach(file => {
        // Tekrar eklemeyi önle
        if (uploadedFiles.some(f => f.name === file.name && f.size === file.size)) return;
        uploadedFiles.push(file);
        addImagePreview(file);
    });
}

/**
 * Görsel veya Video önizleme küçük medyasını ekle
 * @param {File} file - Dosya nesnesi
 */
function addImagePreview(file) {
    const grid = document.getElementById('image-preview-grid');
    const item = document.createElement('div');
    item.className = 'image-preview-item';

    const isVideo = file.type.startsWith('video/');
    let mediaEl;

    if (isVideo) {
        mediaEl = document.createElement('video');
        mediaEl.autoplay = false;
        mediaEl.muted = true;
        mediaEl.playsInline = true;
        mediaEl.style.width = '100%';
        mediaEl.style.height = '100%';
        mediaEl.style.objectFit = 'cover';
    } else {
        mediaEl = document.createElement('img');
        mediaEl.alt = file.name;
    }

    // Dosyayı oku ve önizleme göster
    const reader = new FileReader();
    reader.onload = (e) => {
        mediaEl.src = e.target.result;
    };
    reader.readAsDataURL(file);

    const removeBtn = document.createElement('button');
    removeBtn.className = 'remove-image';
    removeBtn.textContent = '✕';
    removeBtn.title = 'Medyayı kaldır';
    removeBtn.addEventListener('click', (e) => {
        e.stopPropagation();
        // Dosyayı listeden çıkar
        uploadedFiles = uploadedFiles.filter(f => !(f.name === file.name && f.size === file.size));
        item.remove();
    });

    item.appendChild(mediaEl);
    item.appendChild(removeBtn);
    grid.appendChild(item);
}

/**
 * Sürükle & bırak bölgesini ayarla (Toplu)
 */
function setupBatchDragAndDrop() {
    const dropZone = document.getElementById('batch-drop-zone');
    const fileInput = document.getElementById('batch-file-input');

    if (!dropZone || !fileInput) return;

    dropZone.addEventListener('click', () => fileInput.click());

    fileInput.addEventListener('change', (e) => {
        handleBatchFiles(e.target.files);
        fileInput.value = '';
    });

    dropZone.addEventListener('dragover', (e) => {
        e.preventDefault();
        e.stopPropagation();
        dropZone.classList.add('drag-over');
    });

    dropZone.addEventListener('dragleave', (e) => {
        e.preventDefault();
        e.stopPropagation();
        dropZone.classList.remove('drag-over');
    });

    dropZone.addEventListener('drop', (e) => {
        e.preventDefault();
        e.stopPropagation();
        dropZone.classList.remove('drag-over');
        handleBatchFiles(e.dataTransfer.files);
    });
}

function handleBatchFiles(fileList) {
    const files = Array.from(fileList).filter(f => f.type.startsWith('image/') || f.type.startsWith('video/'));

    if (files.length === 0) {
        showToast('Lütfen geçerli görsel veya video dosyaları seçin (MP4, WebM, PNG, JPG vb.).', 'warning');
        return;
    }

    files.forEach(file => {
        if (batchUploadedFiles.some(f => f.name === file.name && f.size === file.size)) return;
        batchUploadedFiles.push(file);
        addBatchPreview(file);
    });
}

function addBatchPreview(file) {
    const grid = document.getElementById('batch-image-preview-grid');
    const item = document.createElement('div');
    item.className = 'image-preview-item';

    const isVideo = file.type.startsWith('video/');
    let mediaEl;

    if (isVideo) {
        mediaEl = document.createElement('video');
        mediaEl.autoplay = false;
        mediaEl.muted = true;
        mediaEl.playsInline = true;
        mediaEl.style.width = '100%';
        mediaEl.style.height = '100%';
        mediaEl.style.objectFit = 'cover';
    } else {
        mediaEl = document.createElement('img');
        mediaEl.alt = file.name;
    }

    const reader = new FileReader();
    reader.onload = (e) => {
        mediaEl.src = e.target.result;
    };
    reader.readAsDataURL(file);

    const removeBtn = document.createElement('button');
    removeBtn.className = 'remove-image';
    removeBtn.textContent = '✕';
    removeBtn.title = 'Medyayı kaldır';
    removeBtn.addEventListener('click', (e) => {
        e.stopPropagation();
        batchUploadedFiles = batchUploadedFiles.filter(f => !(f.name === file.name && f.size === file.size));
        item.remove();
    });

    item.appendChild(mediaEl);
    item.appendChild(removeBtn);
    grid.appendChild(item);
}

async function uploadBatchImages(tempName) {
    const formData = new FormData();
    formData.append('project_name', tempName);

    batchUploadedFiles.forEach(file => {
        formData.append('images', file);
    });

    const response = await fetch('/api/upload-images', {
        method: 'POST',
        body: formData
    });

    if (!response.ok) {
        const errorData = await response.json().catch(() => ({}));
        throw new Error(errorData.error || 'Toplu medya yükleme başarısız.');
    }

    const data = await response.json();
    return data.filenames || [];
}

/* ============================================
   ÖZELLİK GİRİŞİ
   ============================================ */

/**
 * Özellik ekleme alanını ayarla
 */
function setupFeatureInput() {
    const input = document.getElementById('input-feature');
    const btn = document.getElementById('btn-add-feature');

    btn.addEventListener('click', () => addFeature());

    input.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') {
            e.preventDefault();
            addFeature();
        }
    });
}

/**
 * Özellik etiketi ekle
 */
function addFeature() {
    const input = document.getElementById('input-feature');
    const value = input.value.trim();

    if (!value) return;
    if (features.includes(value)) {
        showToast('Bu özellik zaten eklenmiş.', 'warning');
        return;
    }

    features.push(value);
    renderFeatureTags();
    input.value = '';
    input.focus();
}

/**
 * Özellik etiketlerini render et
 */
function renderFeatureTags() {
    const container = document.getElementById('feature-tags');
    container.innerHTML = '';

    features.forEach((feature, index) => {
        const tag = document.createElement('span');
        tag.className = 'feature-tag';
        tag.innerHTML = `
            ${escapeHtml(feature)}
            <button class="remove-tag" title="Kaldır" data-index="${index}">✕</button>
        `;

        tag.querySelector('.remove-tag').addEventListener('click', () => {
            features.splice(index, 1);
            renderFeatureTags();
        });

        container.appendChild(tag);
    });
}

/* ============================================
   DİL TOGGLE
   ============================================ */

/**
 * Dil seçim anahtarını ayarla
 */
function setupLanguageToggle() {
    const toggle = document.getElementById('input-language');
    const labelTr = document.getElementById('lang-tr');
    const labelEn = document.getElementById('lang-en');

    toggle.addEventListener('change', () => {
        if (toggle.checked) {
            labelTr.classList.remove('active-lang');
            labelEn.classList.add('active-lang');
        } else {
            labelTr.classList.add('active-lang');
            labelEn.classList.remove('active-lang');
        }
    });
}

/* ============================================
   FORM GÖNDERİMİ & VİDEO ÜRETİMİ (TEKLİ ÜRETİM)
   ============================================ */

/**
 * Form gönderimini ayarla
 */
function setupFormSubmit() {
    const btn = document.getElementById('btn-generate');
    btn.addEventListener('click', handleGenerate);
}

/**
 * Video oluşturma sürecini başlat (Çoklu video desteği ile)
 */
async function handleGenerate() {
    const projectName = document.getElementById('input-project-name').value.trim();
    const description = document.getElementById('input-description').value.trim();
    const count = parseInt(document.getElementById('input-video-count').value) || 1;
    const language = document.getElementById('input-language').checked ? 'en' : 'tr';
    const mediaSource = document.getElementById('input-media-source').value;
    const overlayEffect = document.getElementById('input-overlay-effect').value;
    const fontSize = parseInt(document.getElementById('input-font-size').value) || 52;
    const fontColor = document.getElementById('input-font-color').value;
    const highlightColor = document.getElementById('input-highlight-color').value;
    const btn = document.getElementById('btn-generate');

    // Doğrulama
    if (!projectName) {
        showToast('Lütfen bir proje adı girin.', 'warning');
        document.getElementById('input-project-name').focus();
        return;
    }

    if (!description) {
        showToast('Lütfen bir açıklama / prompt girin.', 'warning');
        document.getElementById('input-description').focus();
        return;
    }

    if (mediaSource === 'uploaded' && uploadedFiles.length === 0) {
        showToast('Lütfen en az bir adet görsel veya video klip dosyası yükleyin ya da başka bir kaynak seçin.', 'warning');
        return;
    }

    // Butonu devre dışı bırak
    setButtonLoading(btn, true);

    try {
        // 1. Adım: Medya dosyalarını yükle (varsa ve "uploaded" seçildiyse)
        let imageFilenames = [];
        if (mediaSource === 'uploaded' && uploadedFiles.length > 0) {
            showToast('Medya dosyaları yükleniyor...', 'info');
            imageFilenames = await uploadImages(projectName);
        }

        showToast(`${count} adet video üretimi başlatılıyor...`, 'info');

        // Önceden çalışan tekli görevleri temizle ve durdur
        if (singleInterval) {
            clearInterval(singleInterval);
            singleInterval = null;
        }
        activeSingleTasks = [];
        renderActiveSingleTasks();

        // Her bir video için sırayla kuyruğa ekle
        for (let i = 0; i < count; i++) {
            // Eğer birden fazla video varsa çakışmayı önlemek için sonuna ek yap
            const subProjectName = count > 1 ? `${projectName}_Part${i+1}` : projectName;

            const response = await fetch('/api/generate', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    project_name: subProjectName,
                    description: description,
                    features: features,
                    language: language,
                    image_filenames: imageFilenames,
                    image_source: mediaSource,
                    overlay_effect: overlayEffect,
                    font_size: fontSize,
                    font_color: fontColor,
                    highlight_color: highlightColor,
                    index: i
                })
            });

            if (!response.ok) {
                const errorData = await response.json().catch(() => ({}));
                throw new Error(errorData.error || `Sunucu hatası: ${response.status}`);
            }

            const data = await response.json();
            activeSingleTasks.push({
                task_id: data.task_id,
                project_name: subProjectName,
                status: 'pending',
                progress: 0,
                step: 'Kuyruğa alındı...',
                result: null,
                error: null
            });
        }

        // İlerleme listesini göster ve yoklamayı başlat
        renderActiveSingleTasks();
        startSinglePolling();

        showToast('Video üretim görevleri başarıyla başlatıldı!', 'success');

    } catch (error) {
        showToast(`Hata: ${error.message}`, 'error');
    } finally {
        setButtonLoading(btn, false);
    }
}

/**
 * Görsel veya video dosyalarını sunucuya yükle
 * @param {string} projectName - Proje adı
 * @returns {Promise<string[]>} Yüklenen dosya adları
 */
async function uploadImages(projectName) {
    const formData = new FormData();
    formData.append('project_name', projectName);

    uploadedFiles.forEach(file => {
        formData.append('images', file);
    });

    const response = await fetch('/api/upload-images', {
        method: 'POST',
        body: formData
    });

    if (!response.ok) {
        const errorData = await response.json().catch(() => ({}));
        throw new Error(errorData.error || 'Medya yükleme başarısız.');
    }

    const data = await response.json();
    uploadedFilenames = data.filenames || [];
    return uploadedFilenames;
}

/* ============================================
   İLERLEME YOKLAMA & DİNAMİK RENDER (TEKLİ ÜRETİM)
   ============================================ */

/**
 * Tekli video üretimi durum yoklamasını başlat
 */
function startSinglePolling() {
    if (singleInterval) clearInterval(singleInterval);

    singleInterval = setInterval(async () => {
        const pendingIds = activeSingleTasks
            .filter(t => t.status !== 'done' && t.status !== 'error')
            .map(t => t.task_id);

        if (pendingIds.length === 0) {
            clearInterval(singleInterval);
            singleInterval = null;
            return;
        }

        try {
            const response = await fetch('/api/batch-status', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ task_ids: pendingIds })
            });

            if (!response.ok) return;

            const statuses = await response.json();

            activeSingleTasks.forEach(task => {
                if (statuses[task.task_id]) {
                    const updated = statuses[task.task_id];
                    task.status = updated.status;
                    task.progress = updated.progress;
                    task.step = updated.step;
                    task.error = updated.error;
                    task.result = updated.result;
                } else if (task.status !== 'done' && task.status !== 'error') {
                    task.status = 'error';
                    task.step = 'Görev bulunamadı (Sunucu yeniden başlatılmış olabilir)';
                    task.error = 'Görev bilgisi sunucudan alınamadı.';
                }
            });

            renderActiveSingleTasks();

        } catch (error) {
            console.error('Single status polling error:', error);
        }
    }, 1500);
}

/**
 * Tekli görev takip listesini ekrana render et
 */
function renderActiveSingleTasks() {
    const container = document.getElementById('single-generation-results-container');
    if (!container) return;

    container.innerHTML = '';

    if (activeSingleTasks.length === 0) {
        return;
    }

    activeSingleTasks.forEach(task => {
        const card = document.createElement('div');
        card.className = 'card';
        card.style.padding = '20px';
        card.style.marginBottom = '20px';
        card.style.background = 'rgba(255, 255, 255, 0.02)';
        card.style.border = '1px solid rgba(255, 255, 255, 0.06)';

        const percent = task.progress || 0;
        const stepText = task.step || 'Bekleniyor...';
        const statusBadge = getStatusBadge(task.status);

        let resultHtml = '';
        if (task.status === 'done' && task.result) {
            const filename = task.result.video_filename || task.result.filename || '';
            resultHtml = `
                <div style="margin-top: 15px; border-top: 1px solid rgba(255,255,255,0.06); padding-top: 15px;">
                    <video controls src="/api/preview/${encodeURIComponent(filename)}" style="width: 100%; max-height: 360px; border-radius: 8px; background: #000; margin-bottom: 12px;"></video>
                    <div style="display: flex; gap: 10px; justify-content: flex-end;">
                        <a class="btn btn-secondary btn-small" href="/api/preview/${encodeURIComponent(filename)}" target="_blank">👁️ Önizle</a>
                        <a class="btn btn-secondary btn-small" href="/api/preview/${encodeURIComponent(filename)}" download="${encodeURIComponent(filename)}">📥 İndir</a>
                    </div>
                </div>
            `;
        } else if (task.status === 'error') {
            resultHtml = `
                <div style="margin-top: 12px; color: #e74c3c; font-size: 0.85rem; padding: 10px; background: rgba(231, 76, 60, 0.1); border-radius: 6px;">
                    Hata: ${escapeHtml(task.error || 'Video üretilemedi.')}
                </div>
            `;
        }

        card.innerHTML = `
            <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px;">
                <strong style="font-size: 0.95rem; color: var(--text-primary);">${escapeHtml(task.project_name)}</strong>
                ${statusBadge}
            </div>
            <div class="progress-bar-container" style="height: 8px; margin-bottom: 10px; background: rgba(255,255,255,0.06); border-radius: 4px; overflow: hidden;">
                <div class="progress-bar" style="width: ${percent}%; height: 100%; background: var(--color-primary); transition: width 0.3s ease;"></div>
            </div>
            <div style="display: flex; justify-content: space-between; font-size: 0.8rem; color: var(--text-muted);">
                <span>${escapeHtml(stepText)}</span>
                <span>%${percent}</span>
            </div>
            ${resultHtml}
        `;
        container.appendChild(card);
    });
}

/* ============================================
   TOPLU VİDEO ÜRETİMİ (BATCH PRODUCTION)
   ============================================ */

/**
 * Toplu Video Üretimi Sayfa Olaylarını Ayarla
 */
function setupBatchPage() {
    const btn = document.getElementById('btn-generate-batch');
    if (btn) {
        btn.addEventListener('click', handleGenerateBatch);
    }

    const toggle = document.getElementById('input-batch-language');
    const labelTr = document.getElementById('lang-batch-tr');
    const labelEn = document.getElementById('lang-batch-en');
    if (toggle) {
        toggle.addEventListener('change', () => {
            if (toggle.checked) {
                labelTr.classList.remove('active-lang');
                labelEn.classList.add('active-lang');
            } else {
                labelTr.classList.add('active-lang');
                labelEn.classList.remove('active-lang');
            }
        });
    }
}

/**
 * Toplu video üretme görevlerini başlat
 */
async function handleGenerateBatch() {
    const topic = document.getElementById('input-batch-topic').value.trim();
    const count = parseInt(document.getElementById('input-batch-count').value) || 5;
    const language = document.getElementById('input-batch-language').checked ? 'en' : 'tr';
    const mediaSource = document.getElementById('input-batch-media-source').value;
    const overlayEffect = document.getElementById('input-batch-overlay-effect').value;
    const fontSize = parseInt(document.getElementById('input-batch-font-size').value) || 52;
    const fontColor = document.getElementById('input-batch-font-color').value;
    const highlightColor = document.getElementById('input-batch-highlight-color').value;
    const btn = document.getElementById('btn-generate-batch');

    if (!topic) {
        showToast('Lütfen toplu üretilecek video serisi için bir ana tema veya konu girin.', 'warning');
        document.getElementById('input-batch-topic').focus();
        return;
    }

    if (mediaSource === 'uploaded' && batchUploadedFiles.length === 0) {
        showToast('Lütfen en az bir adet görsel veya video klip dosyası yükleyin ya da başka bir kaynak seçin.', 'warning');
        return;
    }

    setButtonLoading(btn, true);

    try {
        let tempName = "";
        let imageFilenames = [];
        if (mediaSource === 'uploaded' && batchUploadedFiles.length > 0) {
            tempName = `batch_temp_${Date.now()}`;
            showToast('Toplu medya dosyaları yükleniyor...', 'info');
            imageFilenames = await uploadBatchImages(tempName);
        }

        showToast('Toplu üretim fikirleri hazırlanıyor ve görevler başlatılıyor...', 'info');

        const response = await fetch('/api/generate-batch', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                topic: topic,
                count: count,
                language: language,
                image_source: mediaSource,
                overlay_effect: overlayEffect,
                font_size: fontSize,
                font_color: fontColor,
                highlight_color: highlightColor,
                batch_media_folder: tempName,
                image_filenames: imageFilenames
            })
        });

        if (!response.ok) {
            const errData = await response.json().catch(() => ({}));
            throw new Error(errData.error || `Sunucu hatası: ${response.status}`);
        }

        const data = await response.json();
        const newTasks = data.tasks || [];

        if (newTasks.length === 0) {
            throw new Error('Toplu video üretimi için hiçbir görev başlatılamadı.');
        }

        showToast(`${newTasks.length} adet paralel video render görevi başlatıldı!`, 'success');

        // Mevcut toplu görevlerin yanına ekle
        newTasks.forEach(task => {
            activeBatchTasks.push({
                task_id: task.task_id,
                project_name: task.project_name,
                status: 'pending',
                progress: 0,
                step: 'Kuyruğa alındı...'
            });
        });

        renderActiveBatchTasks();
        startBatchPolling();

        // Formu sıfırla
        document.getElementById('input-batch-topic').value = '';
        
        // Yüklenen dosyaları temizle
        batchUploadedFiles = [];
        const previewGrid = document.getElementById('batch-image-preview-grid');
        if (previewGrid) previewGrid.innerHTML = '';

    } catch (error) {
        showToast(`Toplu üretim hatası: ${error.message}`, 'error');
    } finally {
        setButtonLoading(btn, false);
    }
}

/**
 * Toplu görev yoklamasını başlat
 */
function startBatchPolling() {
    if (batchInterval) clearInterval(batchInterval);

    batchInterval = setInterval(async () => {
        const pendingIds = activeBatchTasks
            .filter(t => t.status !== 'done' && t.status !== 'error')
            .map(t => t.task_id);

        if (pendingIds.length === 0) {
            clearInterval(batchInterval);
            batchInterval = null;
            return;
        }

        try {
            const response = await fetch('/api/batch-status', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ task_ids: pendingIds })
            });

            if (!response.ok) return;

            const statuses = await response.json();

            activeBatchTasks.forEach(task => {
                if (statuses[task.task_id]) {
                    const updated = statuses[task.task_id];
                    task.status = updated.status;
                    task.progress = updated.progress;
                    task.step = updated.step;
                    task.error = updated.error;
                    task.result = updated.result;
                } else if (task.status !== 'done' && task.status !== 'error') {
                    task.status = 'error';
                    task.step = 'Görev bulunamadı (Sunucu yeniden başlatılmış olabilir)';
                    task.error = 'Görev bilgisi sunucudan alınamadı.';
                }
            });

            renderActiveBatchTasks();

        } catch (error) {
            console.error('Batch status error:', error);
        }
    }, 2000);
}

/**
 * Toplu görev takip listesini ekrana render et
 */
function renderActiveBatchTasks() {
    const container = document.getElementById('batch-tasks-container');
    if (!container) return;

    if (activeBatchTasks.length === 0) {
        container.innerHTML = `
            <p class="progress-text" style="text-align: left; color: var(--text-muted);">Aktif çalışan toplu üretim görevi yok.</p>
        `;
        return;
    }

    container.innerHTML = '';
    activeBatchTasks.forEach(task => {
        const card = document.createElement('div');
        card.className = 'card';
        card.style.padding = '18px';
        card.style.background = 'rgba(255, 255, 255, 0.02)';
        card.style.border = '1px solid rgba(255, 255, 255, 0.06)';
        card.style.marginBottom = '12px';

        const statusBadge = getStatusBadge(task.status);
        const percent = task.progress || 0;
        const stepText = task.step || 'Bekleniyor...';

        card.innerHTML = `
            <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px;">
                <strong style="font-size: 0.9rem; color: var(--text-primary); text-overflow: ellipsis; overflow: hidden; white-space: nowrap; max-width: 240px;" title="${escapeHtml(task.project_name)}">${escapeHtml(task.project_name)}</strong>
                ${statusBadge}
            </div>
            <div class="progress-bar-container" style="height: 6px; margin-bottom: 8px; background: rgba(255,255,255,0.06);">
                <div class="progress-bar" style="width: ${percent}%"></div>
            </div>
            <div style="display: flex; justify-content: space-between; font-size: 0.78rem; color: var(--text-muted);">
                <span>${escapeHtml(stepText)}</span>
                <span>%${percent}</span>
            </div>
        `;
        container.appendChild(card);
    });
}

/* ============================================
   PROJELER SAYFASI (LİSTELEME VE SİLME)
   ============================================ */

/**
 * Projeleri yükle ve göster
 */
async function loadProjects() {
    const grid = document.getElementById('projects-grid');
    const emptyState = document.getElementById('projects-empty');
    const paginationContainer = document.getElementById('projects-pagination');
    const pageInfo = document.getElementById('page-info');
    const btnPrev = document.getElementById('btn-prev-page');
    const btnNext = document.getElementById('btn-next-page');

    grid.innerHTML = `
        <div class="loading-state" style="grid-column: 1 / -1;">
            <div class="spinner"></div>
            <span class="loading-state-text">Projeler yükleniyor...</span>
        </div>
    `;
    emptyState.classList.add('hidden');
    if (paginationContainer) paginationContainer.style.display = 'none';

    try {
        const response = await fetch(`/api/projects?page=${currentProjectsPage}&limit=${projectsPerPage}`);

        if (!response.ok) {
            throw new Error('Projeler yüklenemedi.');
        }

        const data = await response.json();
        const projects = data.projects || [];
        const total = data.total || 0;
        const limit = data.limit || projectsPerPage;
        const totalPages = Math.ceil(total / limit) || 1;

        if (projects.length === 0) {
            if (currentProjectsPage > 1) {
                currentProjectsPage--;
                loadProjects();
                return;
            }
            grid.innerHTML = '';
            emptyState.classList.remove('hidden');
            if (paginationContainer) paginationContainer.style.display = 'none';
            return;
        }

        emptyState.classList.add('hidden');
        grid.innerHTML = '';

        projects.forEach(project => {
            grid.appendChild(createProjectCard(project));
        });

        // Sayfalama kontrollerini guncelle
        if (paginationContainer && pageInfo && btnPrev && btnNext) {
            if (total > limit) {
                paginationContainer.style.display = 'flex';
                pageInfo.textContent = `Sayfa ${currentProjectsPage} / ${totalPages}`;
                btnPrev.disabled = currentProjectsPage === 1;
                btnNext.disabled = currentProjectsPage === totalPages;
            } else {
                paginationContainer.style.display = 'none';
            }
        }

    } catch (error) {
        grid.innerHTML = '';
        emptyState.classList.remove('hidden');
        if (paginationContainer) paginationContainer.style.display = 'none';
    }
}

/**
 * Sayfalama butonlarını dinle
 */
function setupProjectsPagination() {
    const btnPrev = document.getElementById('btn-prev-page');
    const btnNext = document.getElementById('btn-next-page');

    if (btnPrev && btnNext) {
        btnPrev.addEventListener('click', () => {
            if (currentProjectsPage > 1) {
                currentProjectsPage--;
                loadProjects();
            }
        });

        btnNext.addEventListener('click', () => {
            currentProjectsPage++;
            loadProjects();
        });
    }
}

/**
 * Proje kartı oluştur
 * @param {Object} project - Proje verisi
 * @returns {HTMLElement}
 */
function createProjectCard(project) {
    const card = document.createElement('div');
    card.className = 'project-card';

    // Script verisini çöz
    let scriptData = {};
    if (project.script_data) {
        try {
            scriptData = typeof project.script_data === 'string'
                ? JSON.parse(project.script_data)
                : project.script_data;
        } catch (e) {
            scriptData = {};
        }
    }

    const title = project.title || scriptData.title || project.project_name || project.name || 'İsimsiz Proje';
    const status = project.status || 'pending';
    const language = project.language || 'tr';
    const date = project.created_at || project.date || '';
    const videoPath = project.video_path || '';
    const videoFilename = videoPath ? videoPath.split(/[\\/]/).pop() : '';
    const contentId = project.id || project.content_id || '';

    card.innerHTML = `
        <div class="project-card-header" style="align-items: center; gap: 8px;">
            <span class="project-card-name">${escapeHtml(title)}</span>
            ${getStatusBadge(status)}
        </div>
        <div class="project-card-meta">
            <span class="project-card-date">${formatDate(date)}</span>
            <span class="badge badge-lang">${language.toUpperCase()}</span>
        </div>
        <div class="project-card-actions">
            ${videoFilename ? `
                <button class="btn btn-secondary btn-icon" title="Önizle" data-action="view" data-filename="${escapeHtml(videoFilename)}">👁️</button>
                <button class="btn btn-secondary btn-icon" title="İndir" data-action="download" data-filename="${escapeHtml(videoFilename)}">📥</button>
            ` : ''}
            <button class="btn btn-danger btn-icon" title="Sil" data-action="delete" data-id="${escapeHtml(String(contentId))}">🗑️</button>
        </div>
    `;

    // Eylem butonlarını bağla
    card.querySelectorAll('[data-action]').forEach(btn => {
        btn.addEventListener('click', () => handleProjectAction(btn, project, scriptData));
    });

    return card;
}

/**
 * Proje eylem butonlarını işle
 * @param {HTMLElement} btn - Buton elementi
 * @param {Object} project - Proje verisi
 * @param {Object} scriptData - Script verisi
 */
function handleProjectAction(btn, project, scriptData) {
    const action = btn.dataset.action;

    switch (action) {
        case 'view':
            window.open(`/api/preview/${encodeURIComponent(btn.dataset.filename)}`, '_blank');
            break;

        case 'download':
            window.location.href = `/api/preview/${encodeURIComponent(btn.dataset.filename)}?download=true`;
            break;

        case 'delete':
            if (confirm('Bu projeyi silmek istediğinize emin misiniz? Bu işlem video dosyasını diskten kaldırır.')) {
                deleteProject(btn.dataset.id);
            }
            break;
    }
}

/**
 * Projeyi sil
 * @param {string} contentId - İçerik kimliği
 */
async function deleteProject(contentId) {
    try {
        const response = await fetch(`/api/projects/${contentId}`, {
            method: 'DELETE'
        });

        if (!response.ok) {
            throw new Error('Proje silinemedi.');
        }

        showToast('Proje başarıyla silindi.', 'success');
        loadProjects();

    } catch (error) {
        showToast(`Hata: ${error.message}`, 'error');
    }
}

/**
 * Durum rozeti HTML'i oluştur
 * @param {string} status - Durum
 * @returns {string}
 */
function getStatusBadge(status) {
    const config = {
        'pending':    { label: 'Bekliyor',   class: 'badge-pending' },
        'processing': { label: 'İşleniyor',  class: 'badge-rendering' },
        'rendering':  { label: 'Render',     class: 'badge-rendering' },
        'generating_script': { label: 'Script', class: 'badge-rendering' },
        'generating_audio':  { label: 'Ses',    class: 'badge-rendering' },
        'rendered':   { label: 'Hazır',      class: 'badge-rendered' },
        'completed':  { label: 'Tamamlandı', class: 'badge-completed' },
        'done':       { label: 'Tamamlandı', class: 'badge-completed' },
        'published':  { label: 'Yayında',    class: 'badge-published' },
        'error':      { label: 'Hata',       class: 'badge-error' },
        'failed':     { label: 'Başarısız',  class: 'badge-error' }
    };

    const c = config[status] || { label: status, class: 'badge-pending' };
    return `<span class="badge ${c.class}">${c.label}</span>`;
}

/* ============================================
   TOAST BİLDİRİM SİSTEMİ
   ============================================ */

/**
 * Toast bildirimi göster
 * @param {string} message - Mesaj metni
 * @param {string} type - Bildirim tipi: success, error, warning, info
 */
function showToast(message, type = 'info') {
    const container = document.getElementById('toast-container');

    const icons = {
        success: '✅',
        error: '❌',
        warning: '⚠️',
        info: 'ℹ️'
    };

    const toast = document.createElement('div');
    toast.className = `toast toast-${type}`;
    toast.innerHTML = `
        <span class="toast-icon">${icons[type] || icons.info}</span>
        <span class="toast-message">${escapeHtml(message)}</span>
        <button class="toast-close" title="Kapat">✕</button>
    `;

    // Kapat butonu
    toast.querySelector('.toast-close').addEventListener('click', () => {
        dismissToast(toast);
    });

    container.appendChild(toast);

    // Otomatik kapat — 4 saniye
    setTimeout(() => {
        dismissToast(toast);
    }, 4000);
}

/**
 * Toast bildirimini kaldır
 * @param {HTMLElement} toast - Toast elementi
 */
function dismissToast(toast) {
    if (!toast || toast.classList.contains('removing')) return;
    toast.classList.add('removing');
    setTimeout(() => {
        toast.remove();
    }, 300);
}

/* ============================================
   YARDIMCI FONKSİYONLAR
   ============================================ */

/**
 * Tarihi biçimlendir
 * @param {string} dateStr - Tarih dizgesi
 * @returns {string}
 */
function formatDate(dateStr) {
    if (!dateStr) return '—';
    try {
        const date = new Date(dateStr);
        if (isNaN(date.getTime())) return dateStr;
        return date.toLocaleDateString('tr-TR', {
            year: 'numeric',
            month: 'short',
            day: 'numeric',
            hour: '2-digit',
            minute: '2-digit'
        });
    } catch {
        return dateStr;
    }
}

/**
 * Süreyi biçimlendir (saniye → dk:sn)
 * @param {number} seconds - Saniye cinsinden süre
 * @returns {string}
 */
function formatDuration(seconds) {
    if (!seconds || isNaN(seconds)) return '0:00';
    const mins = Math.floor(seconds / 60);
    const secs = Math.floor(seconds % 60);
    return `${mins}:${secs.toString().padStart(2, '0')}`;
}

/**
 * HTML özel karakterleri kaçış
 * @param {string} text - Ham metin
 * @returns {string}
 */
function escapeHtml(text) {
    if (!text) return '';
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

/**
 * Buton yükleniyor durumunu ayarla
 * @param {HTMLElement} btn - Buton elementi
 * @param {boolean} loading - Yükleniyor durumu
 */
function setButtonLoading(btn, loading) {
    if (loading) {
        btn.classList.add('loading');
        btn.disabled = true;
    } else {
        btn.classList.remove('loading');
        btn.disabled = false;
    }
}

/* ============================================
   AYARLAR YÖNETİMİ
   ============================================ */

/**
 * Ayarları sunucudan yükle ve form alanlarını doldur
 */
async function loadSettings() {
    try {
        const response = await fetch('/api/settings');
        if (!response.ok) throw new Error('Ayarlar yüklenemedi.');
        const settings = await response.json();

        const geminiKeyEl = document.getElementById('setting-gemini-key');
        const pexelsKeyEl = document.getElementById('setting-pexels-key');
        const voiceTrEl = document.getElementById('setting-voice-tr');
        const voiceEnEl = document.getElementById('setting-voice-en');
        const resEl = document.getElementById('setting-res');
        const fpsEl = document.getElementById('setting-val-fps');

        if (geminiKeyEl) geminiKeyEl.value = settings.gemini_api_key || settings.GEMINI_API_KEY || '';
        if (pexelsKeyEl) pexelsKeyEl.value = settings.pexels_api_key || settings.PEXELS_API_KEY || '';
        if (voiceTrEl) voiceTrEl.value = settings.tts_voice_tr || settings.TTS_VOICE_TR || '';
        if (voiceEnEl) voiceEnEl.value = settings.tts_voice_en || settings.TTS_VOICE_EN || '';
        if (resEl) resEl.value = settings.resolution || settings.RESOLUTION || '';
        if (fpsEl) fpsEl.value = settings.fps || settings.FPS || '30';
    } catch (error) {
        showToast(`Ayarlar yüklenirken hata: ${error.message}`, 'error');
    }
}

/**
 * Ayarlar kaydetme olayını kur
 */
function setupSettings() {
    const btn = document.getElementById('btn-save-settings');
    if (!btn) return;
    btn.addEventListener('click', async () => {
        const gemini_api_key = document.getElementById('setting-gemini-key').value.trim();
        const pexels_api_key = document.getElementById('setting-pexels-key').value.trim();
        const tts_voice_tr = document.getElementById('setting-voice-tr').value.trim();
        const tts_voice_en = document.getElementById('setting-voice-en').value.trim();
        const resolution = document.getElementById('setting-res').value.trim();
        const fps = parseInt(document.getElementById('setting-val-fps').value) || 30;

        setButtonLoading(btn, true);
        try {
            const response = await fetch('/api/settings/save', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    gemini_api_key,
                    pexels_api_key,
                    tts_voice_tr,
                    tts_voice_en,
                    resolution,
                    fps
                })
            });
            if (!response.ok) throw new Error('Ayarlar kaydedilemedi.');
            showToast('Ayarlar başarıyla kaydedildi.', 'success');
        } catch (error) {
            showToast(`Ayarlar kaydedilirken hata: ${error.message}`, 'error');
        } finally {
            setButtonLoading(btn, false);
        }
    });
}
