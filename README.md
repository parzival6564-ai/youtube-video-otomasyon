# 🏭 AI Video Production & Marketing Factory

Proje görselleri, ham verileri ve açıklamaları girdi olarak alıp, yapay zeka ile viral video scriptleri, seslendirme ve dinamik altyazılar üreten, ardından dikey (9:16) videolar render edip sosyal medyaya otomatik yayınlayan bir otomasyon sistemi.

## 🚀 Hızlı Başlangıç

### 1. Gereksinimleri Kur

```bash
pip install -r requirements.txt
```

### 2. API Anahtarlarını Ayarla

```bash
# .env.example dosyasını kopyala
cp .env.example .env

# .env dosyasını düzenle ve API anahtarlarını ekle
# En az GEMINI_API_KEY gereklidir
```

### 3. YouTube OAuth Ayarı (Opsiyonel — Otomatik Yayınlama İçin)

1. [Google Cloud Console](https://console.cloud.google.com/) üzerinden bir proje oluşturun
2. YouTube Data API v3'ü etkinleştirin
3. OAuth 2.0 Client ID oluşturun (Desktop App)
4. İndirilen JSON dosyasını `config/client_secret.json` olarak kaydedin

> Örnek şablon: [`config/client_secret.example.json`](config/client_secret.example.json)

### 4. FFmpeg Kurulumu (Video render için gerekli)

- **Windows:** [ffmpeg.org](https://ffmpeg.org/download.html) adresinden indir, PATH'e ekle
- **macOS:** `brew install ffmpeg`
- **Linux:** `sudo apt install ffmpeg`

### 5. Çalıştır

```bash
# Web paneli ile
python app.py

# Veya komut satırından
python main.py
```

## 📁 Proje Yapısı

```
youtube-otomasyonu/
├── config/
│   ├── __init__.py
│   ├── settings.py                  # API anahtarları, yollar, global ayarlar
│   └── client_secret.example.json   # OAuth şablon dosyası
├── core/
│   ├── __init__.py
│   ├── brain.py                     # LLM ile script yazma, hashtag üretme
│   ├── voice.py                     # TTS ile seslendirme
│   ├── editor.py                    # Video render motoru
│   ├── publisher.py                 # Sosyal medya yükleme & veritabanı
│   └── analytics.py                 # Metrik toplama
├── panel/
│   ├── index.html                   # Web paneli arayüzü
│   ├── style.css                    # Panel stilleri
│   └── app.js                       # Panel JavaScript
├── storage/
│   ├── input_projects/              # Ham görseller ve metinler
│   ├── cache/                       # Geçici dosyalar
│   └── output_videos/               # Final videolar
├── app.py                           # Flask web sunucusu
├── main.py                          # CLI orkestrasyon scripti
├── requirements.txt
├── .env.example                     # Ortam değişkenleri şablonu
├── .gitignore
├── LICENSE
└── README.md
```

## 🔧 Teknik Stack

| Kategori | Araç |
|---|---|
| Dil | Python 3.10+ |
| LLM | Gemini API |
| Görsel AI | Imagen 4.0 + Pollinations.ai (fallback) |
| TTS | Edge-TTS (ücretsiz) |
| Video | MoviePy + FFmpeg |
| Görsel | Pillow (PIL) |
| Stok Medya | Pexels API |
| Veritabanı | SQLite |
| Web Panel | Flask + Vanilla JS |
| Sosyal Medya | YouTube API, Tweepy, Playwright |

## ⚙️ Ortam Değişkenleri

| Değişken | Açıklama | Zorunlu |
|---|---|---|
| `GEMINI_API_KEY` | Google Gemini API anahtarı | ✅ Evet |
| `PEXELS_API_KEY` | Pexels stok medya API anahtarı | ❌ Hayır |
| `ELEVENLABS_API_KEY` | ElevenLabs TTS API anahtarı | ❌ Hayır |
| `TWITTER_API_KEY` | Twitter/X API anahtarı | ❌ Hayır |
| `TWITTER_API_SECRET` | Twitter/X API secret | ❌ Hayır |
| `TWITTER_ACCESS_TOKEN` | Twitter/X erişim token'ı | ❌ Hayır |
| `TWITTER_ACCESS_SECRET` | Twitter/X erişim secret'ı | ❌ Hayır |

## 📋 Geliştirme Fazları

| Faz | Açıklama | Durum |
|---|---|---|
| Phase 1 | Core Brain & Asset Ingestion | ✅ Tamamlandı |
| Phase 2 | Audio & Subtitle Generation | ✅ Tamamlandı |
| Phase 3 | Automated Video Editing | ✅ Tamamlandı |
| Phase 4 | Auto-Publishing Pipeline | 🔧 Devam Ediyor |
| Phase 5 | Analytics Feedback Loop | 🔲 Bekliyor |

## 🌍 Dil Desteği

Sistem hem **Türkçe** hem de **İngilizce** içerik üretimini destekler.

## 📄 Lisans

Bu proje [MIT Lisansı](LICENSE) altında lisanslanmıştır.
