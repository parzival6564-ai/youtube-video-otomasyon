"""
main.py -- AI Video Production Factory ana orkestrasyon scripti.

Tam pipeline: Girdi -> Script -> Ses -> Video -> Yayinla -> Analiz

Kullanim:
    python main.py              # Interaktif demo
    python main.py --help       # Yardim
"""

import sys
import json
import os
from pathlib import Path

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

# Proje kokunu sys.path'e ekle
sys.path.insert(0, str(Path(__file__).parent))

from config.settings import GEMINI_API_KEY, INPUT_DIR, OUTPUT_DIR, CACHE_DIR, sanitize_filename


def print_divider():
    print("=" * 60)


def print_header(text: str):
    print_divider()
    print(f"  {text}")
    print_divider()


def print_step(step: int, text: str):
    print(f"\n[{step}] {text}")
    print("-" * 40)


def run_full_pipeline():
    """Tam pipeline: Script -> Ses -> Video uretimi."""

    print_header("AI Video Production Factory")
    print("Tam otomasyon pipeline'i baslatiliyor...\n")

    # ==========================================
    # Adim 0: API Key Kontrolu
    # ==========================================
    if not GEMINI_API_KEY:
        print("[HATA] GEMINI_API_KEY bulunamadi!")
        print("  1. .env.example dosyasini .env olarak kopyalayin")
        print("  2. GEMINI_API_KEY degerini doldurun")
        print("  Ornek: GEMINI_API_KEY=your_api_key_here")
        return

    # ==========================================
    # Adim 1: Dil ve Proje Secimi
    # ==========================================
    print_step(1, "Proje Ayarlari")

    print("Dil secin / Select language:")
    print("  1. Turkce (tr)")
    print("  2. English (en)")
    lang_choice = input("Seciminiz (1/2) [1]: ").strip() or "1"
    language = "en" if lang_choice == "2" else "tr"

    print(f"\nProje adi girin (veya Enter ile demo proje kullanin):")
    project_name = input("Proje adi: ").strip()

    if not project_name:
        # Demo proje
        if language == "tr":
            project_name = "TaskMaster Pro"
            description = (
                "Yapay zeka destekli gorev yonetim uygulamasi. "
                "Gorevleri otomatik onceliklendirir, deadline hatirlatmalari "
                "gonderir ve ekip ici isbirligini kolaylastirir."
            )
            features = [
                "AI ile otomatik gorev onceliklendirme",
                "Akilli deadline hatirlatmalari",
                "Ekip isbirligi ve gercek zamanli senkronizasyon",
                "Sesli komut ile gorev ekleme",
            ]
        else:
            project_name = "TaskMaster Pro"
            description = (
                "AI-powered task management app. Automatically prioritizes "
                "tasks, sends deadline reminders, and facilitates team collaboration."
            )
            features = [
                "AI-driven automatic task prioritization",
                "Smart deadline reminders",
                "Team collaboration with real-time sync",
                "Voice command task creation",
            ]
        print(f"  Demo proje kullaniliyor: {project_name}")
    else:
        description = input("Proje aciklamasi: ").strip()
        features_input = input("Ozellikler (virgul ile ayirin): ").strip()
        features = [f.strip() for f in features_input.split(",") if f.strip()]

    # ==========================================
    # Adim 2: Script Uretimi (brain.py)
    # ==========================================
    print_step(2, "Script Uretimi (Gemini API)")

    from core.brain import ContentBrain
    brain = ContentBrain(language=language)

    print("  Video scripti uretiliyor...")
    script = brain.generate_video_script(
        project_name=project_name,
        description=description,
        key_features=features,
    )

    if "error" in script:
        print(f"  [HATA] Script uretim hatasi: {script['error']}")
        return

    print(f"  Baslik: {script.get('title', 'N/A')}")
    print(f"  Hook: {script.get('hook', 'N/A')}")
    print(f"  Tahmini sure: {script.get('estimated_duration', '?')} sn")
    print(f"  Tam script: {script.get('full_script', 'N/A')[:100]}...")

    print("\n  Twitter thread uretiliyor...")
    tweets = brain.generate_twitter_thread(
        project_name=project_name,
        description=description,
        key_features=features,
    )
    print(f"  {len(tweets)} tweet uretildi.")

    print("\n  Hashtagler uretiliyor...")
    hashtags = {}
    for platform in ["youtube", "twitter", "instagram", "tiktok"]:
        ht = brain.generate_hashtags(
            project_name=project_name,
            description=description,
            platform=platform,
        )
        hashtags[platform] = ht
        print(f"    {platform}: {len(ht)} hashtag")

    # ==========================================
    # Adim 3: Seslendirme (voice.py)
    # ==========================================
    print_step(3, "Seslendirme (Edge-TTS)")

    from core.voice import VoiceEngine
    voice = VoiceEngine(language=language)

    project_name_safe = sanitize_filename(project_name)
    audio_path = CACHE_DIR / f"{project_name_safe}_audio.mp3"

    print(f"  Ses uretiliyor ({language.upper()})...")
    voice_result = voice.generate_audio(
        text=script.get("full_script", ""),
        output_path=audio_path,
        split_to_words=True,
        max_words_per_segment=5,
    )

    print(f"  Ses dosyasi: {voice_result['audio_path']}")
    print(f"  Sure: {voice_result['duration_ms']/1000:.1f} saniye")
    print(f"  Segment sayisi: {len(voice_result['segments'])}")

    # SRT kaydet
    srt_path = CACHE_DIR / f"{project_name_safe}_subtitles.srt"
    segments_for_srt = voice_result["word_segments"] or voice_result["segments"]
    voice.generate_srt(segments_for_srt, srt_path)

    # ==========================================
    # Adim 4: Video Render (editor.py)
    # ==========================================
    print_step(4, "Video Render")

    # Gorsel kontrolu
    input_dir = INPUT_DIR / project_name_safe
    image_paths = []

    if input_dir.exists():
        for ext in ["*.png", "*.jpg", "*.jpeg", "*.webp"]:
            image_paths.extend(input_dir.glob(ext))

    if not image_paths:
        print("  [UYARI] Gorsel bulunamadi! Demo gorsel olusturuluyor...")
        # Demo gorsel olustur (Pillow ile)
        from PIL import Image, ImageDraw, ImageFont

        demo_dir = CACHE_DIR / "demo_images"
        demo_dir.mkdir(exist_ok=True)

        colors = [
            (41, 128, 185),   # Mavi
            (39, 174, 96),    # Yesil
            (142, 68, 173),   # Mor
            (231, 76, 60),    # Kirmizi
        ]

        for i, color in enumerate(colors):
            img = Image.new("RGB", (800, 600), color)
            draw = ImageDraw.Draw(img)

            try:
                font = ImageFont.truetype("arial.ttf", 48)
                small_font = ImageFont.truetype("arial.ttf", 28)
            except (OSError, IOError):
                font = ImageFont.load_default()
                small_font = font

            # Baslik
            title_text = project_name
            bbox = draw.textbbox((0, 0), title_text, font=font)
            tw = bbox[2] - bbox[0]
            draw.text(((800 - tw) // 2, 200), title_text, fill="white", font=font)

            # Alt yazi
            if features and i < len(features):
                feat_text = features[i]
                bbox2 = draw.textbbox((0, 0), feat_text, font=small_font)
                fw = bbox2[2] - bbox2[0]
                draw.text(((800 - fw) // 2, 320), feat_text, fill="white", font=small_font)

            path = demo_dir / f"slide_{i+1}.png"
            img.save(str(path))
            image_paths.append(path)

        print(f"  {len(image_paths)} demo gorsel olusturuldu.")

    print(f"  {len(image_paths)} gorsel bulundu.")

    from core.editor import VideoEditor
    editor = VideoEditor()

    video_filename = f"{project_name_safe}_shorts.mp4"
    output_video = OUTPUT_DIR / video_filename

    print(f"  Video render ediliyor...")
    print(f"  Cikti: {output_video}")

    try:
        rendered_path = editor.render_video(
            image_paths=[str(p) for p in image_paths],
            audio_path=str(voice_result["audio_path"]),
            subtitle_segments=segments_for_srt,
            output_path=output_video,
        )
        print(f"  [OK] Video basariyla olusturuldu: {rendered_path}")
    except Exception as e:
        print(f"  [HATA] Video render hatasi: {e}")
        rendered_path = None

    # ==========================================
    # Adim 5: Veritabanina Kaydet
    # ==========================================
    print_step(5, "Veritabanina Kayit")

    from core.publisher import ContentDatabase
    db = ContentDatabase()

    script_data = json.dumps({
        "script": script,
        "tweets": tweets,
        "hashtags": hashtags,
    }, ensure_ascii=False)

    content_id = db.add_content(
        project_name=project_name,
        video_path=str(rendered_path or ""),
        audio_path=str(voice_result["audio_path"]),
        script_data=script_data,
        language=language,
    )

    if rendered_path:
        db.update_status(content_id, "rendered", str(rendered_path))

    print(f"  Icerik kaydedildi (ID: {content_id})")

    # ==========================================
    # Ozet
    # ==========================================
    print_header("Pipeline Tamamlandi!")
    print(f"  Proje: {project_name}")
    print(f"  Dil: {language.upper()}")
    print(f"  Script: {script.get('estimated_duration', '?')} sn")
    print(f"  Ses: {voice_result['duration_ms']/1000:.1f} sn")
    print(f"  Video: {rendered_path or 'Olusturulamadi'}")
    print(f"  DB ID: {content_id}")
    print(f"\n  Yayinlamak icin:")
    print(f"    1. .env dosyasinda API anahtarlarini ayarlayin")
    print(f"    2. Publisher modulunu kullanin")
    print_divider()


def run_quick_script():
    """Sadece script uretimi (hizli test)."""

    if not GEMINI_API_KEY:
        print("[HATA] GEMINI_API_KEY bulunamadi!")
        return

    from core.brain import ContentBrain

    print_header("Hizli Script Uretimi")

    lang = input("Dil (tr/en) [tr]: ").strip() or "tr"
    name = input("Proje adi: ").strip() or "Demo Proje"
    desc = input("Aciklama: ").strip() or "Harika bir uygulama"

    brain = ContentBrain(language=lang)
    script = brain.generate_video_script(name, desc)

    print("\n" + json.dumps(script, ensure_ascii=False, indent=2))


def main():
    """Ana giris noktasi."""
    print("\nAI Video Production Factory")
    print("-" * 30)
    print("  1. Tam Pipeline (Script -> Ses -> Video)")
    print("  2. Sadece Script Uretimi (Hizli Test)")
    print("  3. Cikis")

    choice = input("\nSeciminiz (1/2/3) [1]: ").strip() or "1"

    if choice == "1":
        run_full_pipeline()
    elif choice == "2":
        run_quick_script()
    else:
        print("Cikis.")


if __name__ == "__main__":
    main()
