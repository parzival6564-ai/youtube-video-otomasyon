"""
config/settings.py — Proje ayarları ve ortam değişkenleri yönetimi.

Tüm API anahtarları, yol tanımları ve global konfigürasyonlar
burada merkezi olarak yönetilir.
"""

import os
import json
import re
from pathlib import Path
from dotenv import load_dotenv

# .env dosyasını yükle
load_dotenv()

def sanitize_filename(name: str) -> str:
    """Windows dosya ve dizin adlarında yasaklı karakterleri ve FFmpeg/MoviePy sorunlu karakterlerini temizler."""
    if not name:
        return "project"
    
    # 1. Alfanumerik (kelime karakterleri), tire ve nokta dışındaki tüm özel karakterleri alt tire yap.
    # Bu; Windows geçersiz karakterlerini (\ / : * ? " < > |) ve FFmpeg sorun çıkaranları (', (, ), ,, vb.) temizler.
    cleaned = re.sub(r'[^\w\-\.]', '_', name)
    
    # Birden fazla alt tireyi tek alt tireye indir
    cleaned = re.sub(r'_+', '_', cleaned)
    
    # Nokta ve boşlukları baş ve sondan sil (Windows klasör adları için kritik)
    cleaned = cleaned.strip('. _')
    
    # 2. Windows MAX_PATH (260) aşımını engellemek için dosya adını sınırla (örn: max 50 karakter)
    if len(cleaned) > 50:
        cleaned = cleaned[:50].strip('. _')
        
    if not cleaned:
        cleaned = "project"
    return cleaned

# ==========================================
# Temel Dizin Yolları
# ==========================================
BASE_DIR = Path(__file__).resolve().parent.parent
STORAGE_DIR = BASE_DIR / "storage"
INPUT_DIR = STORAGE_DIR / "input_projects"
CACHE_DIR = STORAGE_DIR / "cache"
OUTPUT_DIR = STORAGE_DIR / "output_videos"
DB_PATH = STORAGE_DIR / "database.db"

# Dizinleri otomatik oluştur
for _dir in [INPUT_DIR, CACHE_DIR, OUTPUT_DIR]:
    _dir.mkdir(parents=True, exist_ok=True)

# ==========================================
# Gemini API (Zorunlu)
# ==========================================
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")

# ==========================================
# Edge-TTS Ses Tercihleri
# ==========================================
EDGE_TTS_VOICE_TR = os.getenv("EDGE_TTS_VOICE_TR", "tr-TR-AhmetNeural")
EDGE_TTS_VOICE_EN = os.getenv("EDGE_TTS_VOICE_EN", "en-US-GuyNeural")

# ==========================================
# ElevenLabs API (Opsiyonel)
# ==========================================
ELEVENLABS_API_KEY = os.getenv("ELEVENLABS_API_KEY", "")

# ==========================================
# YouTube Data API v3
# ==========================================
YOUTUBE_CLIENT_SECRET_PATH = os.getenv(
    "YOUTUBE_CLIENT_SECRET_PATH",
    str(BASE_DIR / "config" / "client_secret.json")
)

# ==========================================
# Twitter (X) API
# ==========================================
TWITTER_API_KEY = os.getenv("TWITTER_API_KEY", "")
TWITTER_API_SECRET = os.getenv("TWITTER_API_SECRET", "")
TWITTER_ACCESS_TOKEN = os.getenv("TWITTER_ACCESS_TOKEN", "")
TWITTER_ACCESS_SECRET = os.getenv("TWITTER_ACCESS_SECRET", "")

# ==========================================
# Pexels API
# ==========================================
PEXELS_API_KEY = os.getenv("PEXELS_API_KEY", "")

# ==========================================
# Video Ayarları
# ==========================================
VIDEO_WIDTH = 1080
VIDEO_HEIGHT = 1920
VIDEO_FPS = 30
VIDEO_DURATION_MIN = 30   # saniye
VIDEO_DURATION_MAX = 60   # saniye

# ==========================================
# Dil Desteği
# ==========================================
SUPPORTED_LANGUAGES = ["tr", "en"]
DEFAULT_LANGUAGE = "tr"


# ==========================================
# Dinamik Ayarlar Yükleme & Kaydetme
# ==========================================
SETTINGS_JSON_PATH = STORAGE_DIR / "settings.json"

def get_settings():
    """Lokal settings.json ve .env dosyalarini birlestirerek ayarları doner."""
    try:
        load_dotenv(override=True)
    except Exception as e:
        print(f"[SETTINGS] .env yuklenirken hata olustu: {e}")

    user_settings = {}
    if SETTINGS_JSON_PATH.exists():
        try:
            with open(SETTINGS_JSON_PATH, "r", encoding="utf-8") as f:
                user_settings = json.load(f)
        except Exception as e:
            print(f"[SETTINGS] Hata: settings.json okunamadi: {e}")
    
    def get_val(key_name, env_default):
        # Once settings.json'da kucuk harfle, sonra buyuk harfle ara, en son .env/ortam degiskenine bak
        val = user_settings.get(key_name.lower())
        if val is None:
            val = user_settings.get(key_name.upper())
        if val is None or val == "":
            val = os.getenv(key_name.upper(), env_default)
        return val
    
    gemini_key = get_val("gemini_api_key", GEMINI_API_KEY)
    pexels_key = get_val("pexels_api_key", PEXELS_API_KEY)
    voice_tr = get_val("tts_voice_tr", EDGE_TTS_VOICE_TR)
    voice_en = get_val("tts_voice_en", EDGE_TTS_VOICE_EN)
    resolution = get_val("resolution", f"{VIDEO_WIDTH}x{VIDEO_HEIGHT}")
    
    try:
        fps = int(get_val("fps", VIDEO_FPS))
    except:
        fps = VIDEO_FPS
    
    return {
        "gemini_api_key": gemini_key,
        "pexels_api_key": pexels_key,
        "tts_voice_tr": voice_tr,
        "tts_voice_en": voice_en,
        "resolution": resolution,
        "fps": fps,
        # Frontend (app.js) uyumlulugu icin buyuk harfli anahtarlar
        "GEMINI_API_KEY": gemini_key,
        "PEXELS_API_KEY": pexels_key,
        "TTS_VOICE_TR": voice_tr,
        "TTS_VOICE_EN": voice_en,
        "RESOLUTION": resolution,
        "FPS": fps
    }

def save_settings(settings_dict):
    """Ayarlari settings.json dosyasina kaydeder."""
    STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    try:
        # Mevcut ayarlari oku
        current = {}
        if SETTINGS_JSON_PATH.exists():
            with open(SETTINGS_JSON_PATH, "r", encoding="utf-8") as f:
                current = json.load(f)
        
        # Yenileri ekle/guncelle
        current.update(settings_dict)
        
        with open(SETTINGS_JSON_PATH, "w", encoding="utf-8") as f:
            json.dump(current, f, indent=4, ensure_ascii=False)
        return True
    except Exception as e:
        print(f"[SETTINGS] Hata: Ayarlar kaydedilemedi: {e}")
        return False

# Uygulama icinde dinamik guncellenen degerleri donduren yardimci fonksiyonlar
def get_gemini_api_key():
    return get_settings()["gemini_api_key"]

def get_pexels_api_key():
    return get_settings()["pexels_api_key"]

def get_tts_voice(lang):
    cfg = get_settings()
    return cfg["tts_voice_en"] if lang == "en" else cfg["tts_voice_tr"]

def get_video_dims():
    res = get_settings()["resolution"]
    try:
        w, h = map(int, res.split("x"))
        return w, h
    except:
        return VIDEO_WIDTH, VIDEO_HEIGHT

def get_video_fps():
    return get_settings()["fps"]

