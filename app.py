"""
YouTube Otomasyon Web Paneli - Flask Backend
=============================================
Bu dosya, YouTube otomasyonu projesinin web arayüzü için
Flask tabanlı backend API'sini içerir.
Tüm core modüllerini (brain, voice, editor, publisher) sarmalayarak
REST API üzerinden erişim sağlar.
"""

import sys
import json
import os
import uuid
import threading
from pathlib import Path
from datetime import datetime

# Windows encoding support for print/console logs (prevents charmap errors on Unicode/emojis)
if sys.platform.startswith('win'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except AttributeError:
        # Fallback
        import codecs
        sys.stdout = codecs.getwriter("utf-8")(sys.stdout.detach())
        sys.stderr = codecs.getwriter("utf-8")(sys.stderr.detach())

# Proje kök dizinini Python yoluna ekle
sys.path.insert(0, str(Path(__file__).parent))

from flask import Flask, request, jsonify, send_from_directory, send_file
from werkzeug.utils import secure_filename
import requests

from config.settings import (
    GEMINI_API_KEY, INPUT_DIR, OUTPUT_DIR, CACHE_DIR,
    get_settings, save_settings, get_pexels_api_key, get_gemini_api_key, get_tts_voice,
    sanitize_filename
)
from core.brain import ContentBrain
from core.voice import VoiceEngine
from core.editor import VideoEditor
from core.publisher import ContentDatabase

# ─── Flask Uygulaması ───────────────────────────────────────────────────────────
app = Flask(__name__, static_folder='panel', static_url_path='/panel')

# İzin verilen dosya uzantıları (görsel ve video yüklemeleri için)
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'webp', 'gif', 'bmp', 'mp4', 'webm', 'mov', 'avi'}

# ─── Görev Takip Sistemi ────────────────────────────────────────────────────────
# Arka plan görevlerini bellekte ve dosyada takip eden sözlük
# Her görev: status, progress, step, project_name, result, error, created_at
class PersistentDict(dict):
    def __init__(self, filepath, *args, **kwargs):
        self.filepath = Path(filepath)
        self.lock = threading.RLock()
        super().__init__(*args, **kwargs)
        self.load()

    def load(self):
        with self.lock:
            if self.filepath.exists():
                try:
                    with open(self.filepath, 'r', encoding='utf-8') as f:
                        loaded = json.load(f)
                        # Yarım kalan görevleri hata olarak işaretle (çünkü sunucu yeniden başlatıldı/kapatıldı)
                        for tid, t in loaded.items():
                            if t.get('status') not in ['done', 'error']:
                                t['status'] = 'error'
                                t['step'] = 'Görev yarım kaldı (Sunucu yeniden başlatıldı)'
                                t['error'] = 'Sunucu yeniden başlatıldığı için işlem kesildi.'
                        super().clear()
                        # Load and convert nested dicts to ObservedDict
                        for k, v in loaded.items():
                            if isinstance(v, dict):
                                super().__setitem__(k, ObservedDict(v, self))
                            else:
                                super().__setitem__(k, v)
                except Exception as e:
                    print(f"[UYARI] Görev geçmişi yüklenemedi: {e}")

    def save(self):
        with self.lock:
            try:
                self.filepath.parent.mkdir(parents=True, exist_ok=True)
                with open(self.filepath, 'w', encoding='utf-8') as f:
                    json.dump(dict(self), f, ensure_ascii=False, indent=2)
            except Exception as e:
                print(f"[UYARI] Görevler kaydedilemedi: {e}")

    def __setitem__(self, key, value):
        with self.lock:
            if isinstance(value, dict) and not isinstance(value, ObservedDict):
                value = ObservedDict(value, self)
            super().__setitem__(key, value)
            self.save()

    def update(self, *args, **kwargs):
        with self.lock:
            super().update(*args, **kwargs)
            self.save()

    def __getitem__(self, key):
        with self.lock:
            return super().__getitem__(key)

    def get(self, key, default=None):
        with self.lock:
            return super().get(key, default)

    def __contains__(self, key):
        with self.lock:
            return super().__contains__(key)

class ObservedDict(dict):
    def __init__(self, data, parent):
        self.parent = parent
        for k, v in data.items():
            if isinstance(v, dict) and not isinstance(v, ObservedDict):
                data[k] = ObservedDict(v, parent)
        super().__init__(data)

    def __setitem__(self, key, value):
        with self.parent.lock:
            if isinstance(value, dict) and not isinstance(value, ObservedDict):
                value = ObservedDict(value, self.parent)
            super().__setitem__(key, value)
            self.parent.save()

tasks = PersistentDict(Path(CACHE_DIR) / "tasks.json")


def clear_old_cache(max_age_days=3):
    import time
    now = time.time()
    count = 0
    if Path(CACHE_DIR).exists():
        for f in Path(CACHE_DIR).rglob("*"):
            if f.is_file():
                if f.name == "tasks.json":
                    continue
                try:
                    if os.stat(f).st_mtime < now - (max_age_days * 86400):
                        os.remove(f)
                        count += 1
                except Exception as e:
                    pass
    if count > 0:
        print(f"[TEMİZLİK] {count} adet eski önbellek dosyası temizlendi.")


def allowed_file(filename):
    """Dosya uzantısının izin verilenler arasında olup olmadığını kontrol et."""
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


# ─── CORS Başlıkları ────────────────────────────────────────────────────────────
@app.after_request
def after_request(response):
    """Tüm yanıtlara CORS başlıklarını ekle (frontend erişimi için)."""
    response.headers.add('Access-Control-Allow-Origin', '*')
    response.headers.add('Access-Control-Allow-Headers', 'Content-Type,Authorization')
    response.headers.add('Access-Control-Allow-Methods', 'GET,PUT,POST,DELETE,OPTIONS')
    return response


# ═══════════════════════════════════════════════════════════════════════════════
# ANA SAYFA ve STATİK DOSYALAR
# ═══════════════════════════════════════════════════════════════════════════════

@app.route('/')
def index():
    """Ana sayfa - panel/index.html dosyasını sun."""
    panel_dir = Path(__file__).parent / 'panel'
    return send_from_directory(str(panel_dir), 'index.html')


@app.route('/panel/<path:filename>')
def serve_panel(filename):
    """Panel klasöründeki statik dosyaları sun (CSS, JS, görseller vb.)."""
    panel_dir = Path(__file__).parent / 'panel'
    return send_from_directory(str(panel_dir), filename)


# ═══════════════════════════════════════════════════════════════════════════════
# ARKA PLAN PIPELINE FONKSİYONU
# ═══════════════════════════════════════════════════════════════════════════════

def download_pexels_video(query, api_key, save_dir, index):
    """Pexels Video API'sinden dikey video arar ve indirir."""
    if not api_key:
        print("[PEXELS] Hata: API Anahtari bos.")
        return None
        
    headers = {"Authorization": api_key}
    url = "https://api.pexels.com/videos/search"
    params = {
        "query": query,
        "per_page": 3,
        "orientation": "portrait"
    }
    
    try:
        print(f"[PEXELS] Video araniyor: '{query}'")
        response = requests.get(url, headers=headers, params=params, timeout=10)
        if response.status_code != 200:
            print(f"[PEXELS] Arama hatasi: HTTP {response.status_code}")
            return None
            
        data = response.json()
        videos = data.get("videos", [])
        if not videos:
            print(f"[PEXELS] '{query}' için portrait video bulunamadı. Genel arama deneniyor...")
            params.pop("orientation", None)
            response = requests.get(url, headers=headers, params=params, timeout=10)
            if response.status_code == 200:
                videos = response.json().get("videos", [])
                
        if not videos:
            print(f"[PEXELS] '{query}' için video bulunamadı.")
            return None
            
        # En uygun mp4 linkini bul
        video = videos[0]
        video_files = video.get("video_files", [])
        
        selected_link = None
        for vf in video_files:
            file_type = vf.get("file_type", "")
            width = vf.get("width", 0)
            if "video/mp4" in file_type or file_type == "":
                link = vf.get("link", "")
                if link:
                    selected_link = link
                    # 720p veya 1080p ise tercih et, yoksa ilk bulduğun mp4
                    if 720 <= width <= 1080:
                        break
                        
        if not selected_link:
            print(f"[PEXELS] Video dosyasi linki bulunamadi.")
            return None
            
        save_path = Path(save_dir) / f"pexels_{index}_{uuid.uuid4().hex[:6]}.mp4"
        save_path.parent.mkdir(parents=True, exist_ok=True)
        
        print(f"[PEXELS] Indiriliyor: {selected_link[:60]}...")
        v_resp = requests.get(selected_link, stream=True, timeout=30)
        if v_resp.status_code == 200:
            with open(save_path, "wb") as f:
                for chunk in v_resp.iter_content(chunk_size=1024*1024):
                    if chunk:
                        f.write(chunk)
            print(f"[PEXELS] Indirildi: {save_path}")
            return str(save_path)
            
    except Exception as e:
        print(f"[PEXELS] Video indirme hatasi: {e}")
        
    return None


def run_pipeline_with_delay(delay, *args, **kwargs):
    """
    Video üretim pipeline'ını belirli bir süre (saniye) gecikmeyle başlatır.
    Bu sayede paralel API isteklerinin çakışması ve rate limit (429) aşımı engellenir.
    """
    if delay > 0:
        import time
        print(f"[THREAD] Gorev baslamadan once {delay} saniye bekleniyor...")
        task_id = args[0]
        if task_id in tasks:
            tasks[task_id]['step'] = f'Limit aşımını önlemek için bekleniyor ({delay} sn)...'
        time.sleep(delay)
    run_pipeline(*args, **kwargs)


def run_pipeline(task_id, project_name, description, features, language, image_filenames,
                 image_source="uploaded", overlay_effect="none", font_size=52, font_color="white", highlight_color="yellow", batch_media_folder=None):
    """
    Video üretim boru hattını arka planda çalıştır.
    """
    try:
        project_name_safe = sanitize_filename(project_name)
        
        # ── Adım 0: Geçici toplu dosyaları kopyala (Gerekliyse) ──────────────
        project_dir = INPUT_DIR / project_name_safe
        if batch_media_folder:
            import shutil
            temp_dir = INPUT_DIR / sanitize_filename(batch_media_folder)
            if temp_dir.exists():
                project_dir.mkdir(parents=True, exist_ok=True)
                for f in temp_dir.iterdir():
                    if f.is_file():
                        shutil.copy2(f, project_dir / f.name)
                print(f"[BATCH COPY] Copied batch files from {batch_media_folder} to project directory {project_dir}")

        # ── Adım 1: Script üretimi (ilerleme %0-25) ────────────────────────
        tasks[task_id]['status'] = 'generating_script'
        tasks[task_id]['step'] = 'Script üretiliyor (Gemini AI)...'
        tasks[task_id]['progress'] = 10

        brain = ContentBrain(language=language)
        script = brain.generate_video_script(project_name, description, features)

        if 'error' in script:
            raise Exception(f"Script hatası: {script['error']}")

        tasks[task_id]['progress'] = 20
        tasks[task_id]['step'] = 'Hashtagler üretiliyor...'
        hashtags = brain.generate_hashtags(project_name, description, platform='youtube')

        # Twitter thread üretimi
        tasks[task_id]['step'] = 'Twitter thread üretiliyor...'
        tweets = brain.generate_twitter_thread(project_name, description, features)

        # ── Adım 2: Seslendirme üretimi (ilerleme %25-50) ──────────────────
        tasks[task_id]['status'] = 'generating_audio'
        tasks[task_id]['step'] = 'Seslendirme üretiliyor (Edge-TTS)...'
        tasks[task_id]['progress'] = 30

        tts_voice = get_tts_voice(language)
        voice = VoiceEngine(language=language, voice=tts_voice)
        
        full_script = script.get('full_script', '')
        audio_path = CACHE_DIR / f"{project_name_safe}_audio.mp3"

        voice_result = voice.generate_audio(
            text=full_script,
            output_path=audio_path,
            split_to_words=True,
            max_words_per_segment=5,
        )

        tasks[task_id]['progress'] = 50

        # SRT altyazı dosyası oluştur
        srt_path = CACHE_DIR / f"{project_name_safe}_subtitles.srt"
        segments_for_srt = voice_result['word_segments'] or voice_result['segments']
        voice.generate_srt(segments_for_srt, srt_path)

        # ── Adım 3: Görsel/Video Klipleri Hazırla ──────────────────────────
        tasks[task_id]['step'] = 'Klipler hazırlanıyor...'
        tasks[task_id]['progress'] = 55

        image_paths = []

        # AI Yapay Zeka Görsel Üretimi (Imagen)
        if image_source == "ai":
            tasks[task_id]['step'] = 'Yapay Zeka (AI) görselleri üretiliyor...'
            api_key = get_gemini_api_key()
            image_prompts = script.get('image_prompts', [])
            
            if image_prompts:
                ai_dir = CACHE_DIR / "ai_images" / project_name_safe
                ai_dir.mkdir(parents=True, exist_ok=True)
                
                # Gemini client'ı başlatmayı dene
                client = None
                if api_key:
                    try:
                        from google import genai
                        from google.genai import types
                        client = genai.Client(api_key=api_key)
                        print("[AI IMAGE] Google GenAI client başarıyla başlatıldı.")
                    except Exception as e:
                        print(f"[AI IMAGE] Google GenAI client başlatılamadı, doğrudan Pollinations.ai kullanılacak. Hata: {e}")
                else:
                    print("[AI IMAGE] Gemini API key bulunamadı, doğrudan Pollinations.ai kullanılacak.")
                
                for idx, prompt_text in enumerate(image_prompts):
                    tasks[task_id]['step'] = f'AI görsel üretiliyor ({idx+1}/{len(image_prompts)})...'
                    tasks[task_id]['progress'] = 55 + int((idx / len(image_prompts)) * 10)
                    
                    save_path = ai_dir / f"ai_{idx}_{uuid.uuid4().hex[:6]}.jpg"
                    image_generated = False
                    
                    # 1. Aşama: Gemini Imagen ile üretmeyi dene
                    if client:
                        try:
                            print(f"[AI IMAGE] Gemini Imagen ile görsel {idx+1} üretiliyor: '{prompt_text}'")
                            response = client.models.generate_images(
                                model='imagen-4.0-generate-001',
                                prompt=prompt_text,
                                config=types.GenerateImagesConfig(
                                    number_of_images=1,
                                    aspect_ratio="9:16",
                                    output_mime_type="image/jpeg"
                                )
                            )
                            if response.generated_images:
                                response.generated_images[0].image.save(str(save_path))
                                image_paths.append(str(save_path))
                                image_generated = True
                                print(f"[AI IMAGE] Görsel {idx+1} Gemini ile kaydedildi: {save_path}")
                            else:
                                raise Exception("Response returned no generated images.")
                        except Exception as inner_e:
                            print(f"[AI IMAGE ERROR] Gemini ile üretilemedi. Hata: {inner_e}")
                    
                    # 2. Aşama: Gemini başarısız olduysa Pollinations.ai ile dene
                    if not image_generated:
                        try:
                            print(f"[AI FALLBACK] Pollinations.ai ile görsel {idx+1} üretiliyor: '{prompt_text}'")
                            import urllib.parse
                            import time
                            # Pollinations.ai rate limitlerini aşmamak için bekleme ekliyoruz
                            time.sleep(1.5)
                            encoded_prompt = urllib.parse.quote(prompt_text)
                            poll_url = f"https://image.pollinations.ai/prompt/{encoded_prompt}?width=720&height=1280&nologo=true&model=flux"
                            poll_resp = requests.get(poll_url, timeout=30)
                            if poll_resp.status_code == 200:
                                with open(save_path, "wb") as f:
                                    f.write(poll_resp.content)
                                image_paths.append(str(save_path))
                                image_generated = True
                                print(f"[AI FALLBACK SUCCESS] Görsel {idx+1} Pollinations.ai ile kaydedildi: {save_path}")
                            else:
                                print(f"[AI FALLBACK ERROR] Pollinations.ai HTTP {poll_resp.status_code} döndürdü.")
                        except Exception as poll_e:
                            print(f"[AI FALLBACK ERROR] Pollinations.ai başarısız oldu. Hata: {poll_e}")
                    
                    # 3. Aşama: Kullanıcı yapay zeka seçtiği için Pexels stok videosu indirilmeyi pas geçiyoruz.
                    # Doğrudan son çare düz renkli slayta düşecek.
                    
                    # 4. Aşama: Son çare düz renkli slayt
                    if not image_generated:
                        print(f"[AI FALLBACK] Son çare renkli slayt oluşturuluyor...")
                        from PIL import Image, ImageDraw, ImageFont
                        demo_dir = CACHE_DIR / 'demo_images'
                        demo_dir.mkdir(exist_ok=True)
                        colors = [(41, 128, 185), (39, 174, 96), (142, 68, 173), (231, 76, 60)]
                        color = colors[idx % len(colors)]
                        img = Image.new('RGB', (1080, 1920), color)
                        draw = ImageDraw.Draw(img)
                        try:
                            font = ImageFont.truetype('arial.ttf', 60)
                        except:
                            font = ImageFont.load_default()
                        search_keywords = script.get('search_keywords', [])
                        kw = search_keywords[idx] if idx < len(search_keywords) else project_name
                        text = f"{project_name}\n\nBölüm {idx+1}\n\n{kw}"
                        bbox = draw.textbbox((0, 0), text, font=font)
                        tw = bbox[2] - bbox[0]
                        th = bbox[3] - bbox[1]
                        draw.text(((1080 - tw) // 2, (1920 - th) // 2), text, fill='white', font=font, align="center")
                        slide_path = demo_dir / f'{project_name_safe}_slide_{idx+1}.png'
                        img.save(str(slide_path))
                        image_paths.append(str(slide_path))
            else:
                print("[UYARI] Yapay Zeka görsel promptları (image_prompts) boş. AI görsel üretimi yapılamıyor.")

        # Pexels stok videosu indirilecekse
        if image_source == "pexels":
            tasks[task_id]['step'] = 'Pexels stok videoları aranıyor...'
            pexels_key = get_pexels_api_key()
            search_keywords = script.get('search_keywords', [])
            
            if pexels_key and search_keywords:
                pexels_dir = CACHE_DIR / "pexels_videos" / project_name_safe
                for idx, keyword in enumerate(search_keywords):
                    tasks[task_id]['step'] = f'Stok video indiriliyor ({idx+1}/{len(search_keywords)}): {keyword}'
                    tasks[task_id]['progress'] = 55 + int((idx / len(search_keywords)) * 10)
                    
                    video_file = download_pexels_video(keyword, pexels_key, pexels_dir, idx)
                    if video_file:
                        image_paths.append(video_file)
            else:
                print("[UYARI] Pexels API Key veya anahtar kelimeler eksik. Görsel fallback'e geçiliyor.")

        # Yüklenen veya otomatik klasördeki medya dosyaları kullanılacaksa
        if not image_paths:
            tasks[task_id]['step'] = 'Görseller taranıyor...'
            if image_filenames:
                for fname in image_filenames:
                    p = project_dir / fname
                    if p.exists():
                        image_paths.append(str(p))

            if not image_paths and project_dir.exists():
                for ext in ['*.png', '*.jpg', '*.jpeg', '*.webp', '*.mp4', '*.webm', '*.mov', '*.avi']:
                    image_paths.extend([str(p) for p in project_dir.glob(ext)])

        # Hiç medya yoksa demo dikey renk slaytları oluştur
        if not image_paths:
            tasks[task_id]['step'] = 'Demo slaytlar hazırlanıyor...'
            from PIL import Image, ImageDraw, ImageFont

            demo_dir = CACHE_DIR / 'demo_images'
            demo_dir.mkdir(exist_ok=True)

            colors = [(41, 128, 185), (39, 174, 96), (142, 68, 173), (231, 76, 60)]
            for i in range(len(segments_for_srt) or 4):
                color = colors[i % len(colors)]
                img = Image.new('RGB', (1080, 1920), color)
                draw = ImageDraw.Draw(img)

                try:
                    font = ImageFont.truetype('arial.ttf', 60)
                except:
                    font = ImageFont.load_default()

                text = f"{project_name}\n\nBölüm {i+1}"
                bbox = draw.textbbox((0, 0), text, font=font)
                tw = bbox[2] - bbox[0]
                th = bbox[3] - bbox[1]
                draw.text(((1080 - tw) // 2, (1920 - th) // 2), text, fill='white', font=font, align="center")

                path = demo_dir / f'{sanitize_filename(project_name)}_slide_{i+1}.png'
                img.save(str(path))
                image_paths.append(str(path))

        # ── Adım 4: Video render (ilerleme %65-90) ──────────────────────────
        tasks[task_id]['status'] = 'rendering'
        tasks[task_id]['step'] = 'Video render ediliyor...'
        tasks[task_id]['progress'] = 65

        editor = VideoEditor()
        video_filename = f"{project_name_safe}_shorts.mp4"
        output_video = OUTPUT_DIR / video_filename

        rendered_path = editor.render_video(
            image_paths=image_paths,
            audio_path=str(voice_result['audio_path']),
            subtitle_segments=segments_for_srt,
            output_path=output_video,
            overlay_effect=overlay_effect,
            font_size=font_size,
            font_color=font_color,
            highlight_color=highlight_color
        )

        tasks[task_id]['progress'] = 90

        # ── Adım 5: Veritabanına kaydet ─────────────────────────────────────
        tasks[task_id]['step'] = 'Veritabanına kaydediliyor...'
        tasks[task_id]['progress'] = 95

        db = ContentDatabase()
        script_data = json.dumps({
            'script': script,
            'tweets': tweets,
            'hashtags': hashtags,
        }, ensure_ascii=False)

        content_id = db.add_content(
            project_name=project_name,
            video_path=str(rendered_path),
            audio_path=str(voice_result['audio_path']),
            script_data=script_data,
            language=language,
        )
        db.update_status(content_id, 'rendered', str(rendered_path))

        # ── Tamamlandı! ─────────────────────────────────────────────────────
        tasks[task_id]['status'] = 'done'
        tasks[task_id]['step'] = 'Tamamlandı!'
        tasks[task_id]['progress'] = 100
        tasks[task_id]['result'] = {
            'content_id': content_id,
            'video_path': str(rendered_path),
            'video_filename': video_filename,
            'title': script.get('title', project_name),
            'description': script.get('full_script', ''),
            'hashtags': hashtags,
            'duration_ms': voice_result['duration_ms'],
            'script': script,
        }

        print(f"[OK] Pipeline tamamlandi: {project_name} (gorev: {task_id})")

    except Exception as e:
        tasks[task_id]['status'] = 'error'
        tasks[task_id]['step'] = f'Hata: {str(e)}'
        tasks[task_id]['error'] = str(e)
        print(f"[HATA] Pipeline hatasi: {project_name} - {str(e)}")
        import traceback
        traceback.print_exc()


# ═══════════════════════════════════════════════════════════════════════════════
# API ENDPOİNTLERİ
# ═══════════════════════════════════════════════════════════════════════════════

# ─── 1) Video Üretim Pipeline'ını Başlat ─────────────────────────────────────
@app.route('/api/generate', methods=['POST'])
def generate():
    """
    Video üretim boru hattını arka planda başlat.
    """
    data = request.get_json()

    if not data or not data.get('project_name') or not data.get('description'):
        return jsonify({
            'error': 'project_name ve description alanları zorunludur.'
        }), 400

    project_name = data['project_name']
    description = data['description']
    features = data.get('features', [])
    language = data.get('language', 'tr')
    image_filenames = data.get('image_filenames', [])
    
    # Gelişmiş tasarım tercihleri
    image_source = data.get('image_source', 'uploaded')
    overlay_effect = data.get('overlay_effect', 'none')
    font_size = int(data.get('font_size', 52))
    font_color = data.get('font_color', 'white')
    highlight_color = data.get('highlight_color', 'yellow')
    
    index = int(data.get('index', 0))
    delay = index * 20

    task_id = str(uuid.uuid4())

    tasks[task_id] = {
        'status': 'pending',
        'progress': 0,
        'step': 'Görev kuyruğa alındı...',
        'project_name': project_name,
        'result': None,
        'error': None,
        'created_at': datetime.now().isoformat(),
    }

    thread = threading.Thread(
        target=run_pipeline_with_delay,
        args=(delay, task_id, project_name, description, features, language, image_filenames),
        kwargs={
            'image_source': image_source,
            'overlay_effect': overlay_effect,
            'font_size': font_size,
            'font_color': font_color,
            'highlight_color': highlight_color
        },
        daemon=True,
    )
    thread.start()

    print(f"[START] Pipeline baslatildi: {project_name} (gorev: {task_id}) (gecikme: {delay}s)")

    return jsonify({'task_id': task_id}), 202


# ─── 2) Görev Durumu Sorgulama ───────────────────────────────────────────────
@app.route('/api/status/<task_id>', methods=['GET'])
def get_status(task_id):
    """
    Belirtilen görev kimliğinin mevcut durumunu döndür.
    Çıkış JSON:
        - status, progress, step, project_name, result, error, created_at
    """
    task = tasks.get(task_id)

    if not task:
        return jsonify({'error': 'Görev bulunamadı.'}), 404

    return jsonify(task)


# ─── 3) Tüm Projeleri Listele ────────────────────────────────────────────────
@app.route('/api/projects', methods=['GET'])
def get_projects():
    """
    Veritabanındaki tüm içerikleri listele.
    Her kayıt için script_data JSON ayrıştırılır ve
    title, hashtags, full_script gibi alanlar eklenir.
    """
    try:
        page = request.args.get('page', type=int)
        limit = request.args.get('limit', type=int)
        
        db = ContentDatabase()
        total_projects = db.get_content_count()
        
        if page is not None or limit is not None:
            if page is None:
                page = 1
            if limit is None:
                limit = 10
            offset = (page - 1) * limit
            all_content = db.get_all_content(limit=limit, offset=offset)
        else:
            all_content = db.get_all_content()

        # Her kayıt için script_data'yı ayrıştır ve zenginleştir
        enriched = []
        for item in all_content:
            record = dict(item) if not isinstance(item, dict) else item

            # script_data JSON alanını ayrıştır
            script_data_raw = record.get('script_data', '{}')
            try:
                parsed = json.loads(script_data_raw) if isinstance(script_data_raw, str) else script_data_raw
            except (json.JSONDecodeError, TypeError):
                parsed = {}

            # Ayrıştırılmış alanları kayda ekle
            script_info = parsed.get('script', {})
            record['title'] = script_info.get('title', record.get('project_name', ''))
            record['hashtags'] = parsed.get('hashtags', [])
            record['full_script'] = script_info.get('full_script', '')
            record['hook'] = script_info.get('hook', '')
            record['cta'] = script_info.get('cta', '')
            record['estimated_duration'] = script_info.get('estimated_duration', 0)
            record['parsed_script_data'] = parsed

            enriched.append(record)

        return jsonify({
            'projects': enriched,
            'total': total_projects,
            'page': page or 1,
            'limit': limit or total_projects
        })

    except Exception as e:
        print(f"[HATA] Proje listeleme hatasi: {str(e)}")
        return jsonify({'error': f'Projeler yüklenirken hata oluştu: {str(e)}'}), 500


# ─── 3.1) Proje Sil ──────────────────────────────────────────────────────────
@app.route('/api/projects/<int:content_id>', methods=['DELETE'])
def delete_project(content_id):
    """
    Belirtilen projeyi veritabanından siler.
    """
    try:
        db = ContentDatabase()
        all_content = db.get_all_content()
        video_path = None
        for item in all_content:
            record = dict(item) if not isinstance(item, dict) else item
            if str(record.get('id')) == str(content_id) or str(record.get('content_id')) == str(content_id):
                video_path = record.get('video_path', '')
                break
                
        if video_path and Path(video_path).exists():
            try:
                os.remove(video_path)
                print(f"[DOSYA] Silindi: {video_path}")
            except Exception as fe:
                print(f"[UYARI] Video dosyası silinemedi: {fe}")
                
        success = db.delete_content(content_id)
        if success:
            return jsonify({'success': True})
        return jsonify({'error': 'Proje silinemedi.'}), 500
    except Exception as e:
        print(f"[HATA] Proje silme hatasi: {str(e)}")
        return jsonify({'error': f'Proje silinirken hata oluştu: {str(e)}'}), 500


# ─── 4) Görsel Yükleme ───────────────────────────────────────────────────────
@app.route('/api/upload-images', methods=['POST'])
def upload_images():
    """
    Çoklu görsel dosyası yükle ve INPUT_DIR/<proje_adı>/ altına kaydet.
    Form verileri:
        - project_name (str): Proje adı (form alanı)
        - images (dosya[]): Yüklenecek görsel dosyaları
    Çıkış JSON:
        - filenames (list[str]): Kaydedilen dosya adları
    """
    # Proje adı kontrolü
    project_name = request.form.get('project_name')
    if not project_name:
        return jsonify({'error': 'project_name alanı zorunludur.'}), 400

    # Dosya kontrolü
    if 'images' not in request.files:
        return jsonify({'error': 'Yüklenecek dosya bulunamadı.'}), 400

    files = request.files.getlist('images')
    if not files or all(f.filename == '' for f in files):
        return jsonify({'error': 'Seçili dosya yok.'}), 400

    # Proje klasörünü oluştur
    project_dir = INPUT_DIR / sanitize_filename(project_name)
    project_dir.mkdir(parents=True, exist_ok=True)

    saved_filenames = []

    for file in files:
        if file and file.filename and allowed_file(file.filename):
            # Güvenli dosya adı oluştur
            filename = secure_filename(file.filename)

            # Aynı isimde dosya varsa yeniden adlandır
            filepath = project_dir / filename
            if filepath.exists():
                name, ext = os.path.splitext(filename)
                filename = f"{name}_{uuid.uuid4().hex[:8]}{ext}"
                filepath = project_dir / filename

            file.save(str(filepath))
            saved_filenames.append(filename)
            print(f"[DOSYA] Gorsel kaydedildi: {filepath}")
        else:
            print(f"[UYARI] Gecersiz dosya atlandi: {file.filename}")

    if not saved_filenames:
        return jsonify({'error': 'Geçerli görsel dosyası bulunamadı. İzin verilen uzantılar: png, jpg, jpeg, webp, gif, bmp'}), 400

    return jsonify({
        'filenames': saved_filenames,
        'project_name': project_name,
        'upload_dir': str(project_dir),
    })


# ─── 5) Dosya Önizleme (OUTPUT ve CACHE) ─────────────────────────────────────
@app.route('/api/preview/<path:filename>', methods=['GET'])
def preview_file(filename):
    """
    OUTPUT_DIR ve CACHE_DIR'dan dosya sun.
    Önce OUTPUT_DIR'da arar, bulamazsa CACHE_DIR'a bakar.
    Video önizleme ve ses dosyaları için kullanılır.
    """
    as_attachment = request.args.get('download', 'false').lower() == 'true'

    # Önce OUTPUT_DIR'da ara
    output_path = Path(OUTPUT_DIR) / filename
    if output_path.exists() and output_path.is_file():
        return send_file(str(output_path), as_attachment=as_attachment)

    # Bulunamazsa CACHE_DIR'da ara
    cache_path = Path(CACHE_DIR) / filename
    if cache_path.exists() and cache_path.is_file():
        return send_file(str(cache_path), as_attachment=as_attachment)

    return jsonify({'error': 'Dosya bulunamadı.'}), 404


# (YouTube publishing features have been removed)


# ─── 7) Çıktı Dosyası Sunma ──────────────────────────────────────────────────
@app.route('/api/output/<path:filename>', methods=['GET'])
def serve_output(filename):
    """
    OUTPUT_DIR'dan video ve diğer çıktı dosyalarını sun.
    Tamamlanan videoların indirilmesi/izlenmesi için kullanılır.
    """
    output_path = Path(OUTPUT_DIR) / filename

    if output_path.exists() and output_path.is_file():
        return send_file(str(output_path))

    return jsonify({'error': 'Çıktı dosyası bulunamadı.'}), 404


# ─── 8) Toplu Video Üretimi Başlat ───────────────────────────────────────────
@app.route('/api/generate-batch', methods=['POST'])
def generate_batch():
    """
    Toplu video üretimini arka planda başlat.
    """
    data = request.get_json()
    if not data:
        return jsonify({'error': 'İstek verisi bulunamadı.'}), 400
        
    language = data.get('language', 'tr')
    image_source = data.get('image_source', 'slides')
    overlay_effect = data.get('overlay_effect', 'none')
    font_size = int(data.get('font_size', 52))
    font_color = data.get('font_color', 'white')
    highlight_color = data.get('highlight_color', 'yellow')
    
    batch_media_folder = data.get('batch_media_folder')
    image_filenames = data.get('image_filenames', [])
    
    video_ideas = []
    
    # 1. Tema Modu (Ana konuyu Gemini AI ile parçalayarak N video üretmek)
    if data.get('topic'):
        topic = data['topic']
        count = int(data.get('count', 5))
        
        try:
            print(f"[BATCH] Konu parçalama başlatılıyor: '{topic}' ({count} video)")
            brain = ContentBrain(language=language)
            video_ideas = brain.generate_batch_ideas(topic, count)
        except Exception as e:
            return jsonify({'error': f'Fikir türetme hatası: {str(e)}'}), 500
            
    # 2. Çoklu Prompt Modu
    elif data.get('prompts') and isinstance(data['prompts'], list):
        video_ideas = data['prompts']
        
    if not video_ideas:
        return jsonify({'error': 'Geçerli video fikri bulunamadı.'}), 400
        
    launched_tasks = []
    
    for idx, idea in enumerate(video_ideas):
        project_name = idea.get('project_name') or f"TopluProje_{idx+1}_{uuid.uuid4().hex[:4]}"
        description = idea.get('description') or ""
        features = idea.get('features', [])
        
        if not description:
            continue
            
        task_id = str(uuid.uuid4())
        
        tasks[task_id] = {
            'status': 'pending',
            'progress': 0,
            'step': 'Toplu görev kuyruğa alındı...',
            'project_name': project_name,
            'result': None,
            'error': None,
            'created_at': datetime.now().isoformat(),
        }
        
        delay = idx * 20  # Her görevi 20 saniye arayla başlatarak rate limit engellenir
        thread = threading.Thread(
            target=run_pipeline_with_delay,
            args=(delay, task_id, project_name, description, features, language, image_filenames),
            kwargs={
                'image_source': image_source,
                'overlay_effect': overlay_effect,
                'font_size': font_size,
                'font_color': font_color,
                'highlight_color': highlight_color,
                'batch_media_folder': batch_media_folder
            },
            daemon=True
        )
        thread.start()
        
        launched_tasks.append({
            'task_id': task_id,
            'project_name': project_name
        })
        
    print(f"[BATCH] {len(launched_tasks)} adet paralel görev başlatıldı.")
    return jsonify({'tasks': launched_tasks}), 202


# ─── 9) Çoklu Görev Durum Sorgulama ──────────────────────────────────────────
@app.route('/api/batch-status', methods=['POST'])
def get_batch_status():
    data = request.get_json() or {}
    task_ids = data.get('task_ids', [])
    
    results = {}
    for tid in task_ids:
        if tid in tasks:
            results[tid] = tasks[tid]
            
    return jsonify(results)


def mask_key(key):
    if not key: return ""
    if len(key) <= 8: return "****"
    return f"{key[:6]}...{key[-4:]}"


# ─── 10) Ayarları Getir ──────────────────────────────────────────────────────
@app.route('/api/settings', methods=['GET'])
def get_api_settings():
    settings = get_settings()
    settings["gemini_api_key"] = mask_key(settings.get("gemini_api_key"))
    settings["pexels_api_key"] = mask_key(settings.get("pexels_api_key"))
    settings["GEMINI_API_KEY"] = settings["gemini_api_key"]
    settings["PEXELS_API_KEY"] = settings["pexels_api_key"]
    return jsonify(settings)


# ─── 11) Ayarları Kaydet ─────────────────────────────────────────────────────
@app.route('/api/settings/save', methods=['POST'])
def save_api_settings():
    data = request.get_json() or {}
    
    def is_masked(val):
        if not val:
            return False
        return val == "****" or "..." in val

    for key in ["gemini_api_key", "GEMINI_API_KEY"]:
        if key in data:
            if is_masked(data[key]):
                del data[key]
    for key in ["pexels_api_key", "PEXELS_API_KEY"]:
        if key in data:
            if is_masked(data[key]):
                del data[key]

    success = save_settings(data)
    if success:
        return jsonify({'success': True})
    return jsonify({'error': 'Ayarlar kaydedilemedi.'}), 500


# (YouTube batch publishing features have been removed)


# ═══════════════════════════════════════════════════════════════════════════════
# UYGULAMA BAŞLATMA
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == '__main__':
    # Gerekli dizinlerin var oldugundan emin ol
    Path(INPUT_DIR).mkdir(parents=True, exist_ok=True)
    Path(OUTPUT_DIR).mkdir(parents=True, exist_ok=True)
    Path(CACHE_DIR).mkdir(parents=True, exist_ok=True)

    # Eski cache dosyalarını temizle (3 günden eski)
    try:
        clear_old_cache(max_age_days=3)
    except Exception as e:
        print(f"[TEMİZLİK] Hata: {e}")

    print("=" * 60)
    print("[*] YouTube Otomasyon Web Paneli Baslatiliyor...")
    print(f"[DIR] Giris dizini   : {INPUT_DIR}")
    print(f"[DIR] Cikis dizini   : {OUTPUT_DIR}")
    print(f"[DIR] Onbellek dizini: {CACHE_DIR}")
    print(f"[KEY] Gemini API     : {'Yapilandirilmis' if GEMINI_API_KEY else 'EKSIK!'}")
    print("=" * 60)
    print("[WEB] Panel adresi: http://localhost:5000")
    print("=" * 60)

    # Flask uygulamasini baslat
    app.run(host='127.0.0.1', port=5000, debug=True)
