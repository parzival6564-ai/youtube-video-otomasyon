"""
core/editor.py -- Otomatik video render motoru.

Gorsel ve ses dosyalarindan dikey (9:16) format videolar uretir:
- Gorselleri 1080x1920 canvas'a sigdirir
- Pan/zoom efektleri uygular
- Dinamik renkli altyazilari video uzerine yakar
- Final videoyu MP4 olarak render eder

Bagimliliklar: MoviePy, Pillow, FFmpeg
"""

import os
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import numpy as np

from moviepy import (
    ImageClip,
    AudioFileClip,
    TextClip,
    CompositeVideoClip,
    concatenate_videoclips,
    vfx,
    VideoFileClip,
)

from config.settings import (
    VIDEO_WIDTH,
    VIDEO_HEIGHT,
    VIDEO_FPS,
    OUTPUT_DIR,
    CACHE_DIR,
)


class VideoEditor:
    """
    Otomatik video render motoru.

    Gorseller + ses + altyazi -> Dikey (9:16) video uretir.
    """

    def __init__(
        self,
        width: int = VIDEO_WIDTH,
        height: int = VIDEO_HEIGHT,
        fps: int = VIDEO_FPS,
        bg_color: tuple = (15, 15, 25),
    ):
        """
        Args:
            width: Video genisligi (px)
            height: Video yuksekligi (px)
            fps: Kare hizi
            bg_color: Arka plan rengi (R, G, B)
        """
        self.width = width
        self.height = height
        self.fps = fps
        self.bg_color = bg_color

    # ==========================================
    # Gorsel Isleme
    # ==========================================
    def resize_to_vertical(
        self,
        image_path: str | Path,
        output_path: str | Path | None = None,
        padding: int = 40,
    ) -> str:
        """
        Gorseli 9:16 dikey canvas'a sigdirir.

        Gorseli oranini koruyarak canvas'in %80'ine sigdirir,
        arka plani bg_color ile doldurur.

        Args:
            image_path: Girdi gorsel yolu
            output_path: Cikti yolu (None ise cache'e kaydeder)
            padding: Kenar boslugu (px)

        Returns:
            str: Cikti gorsel yolu
        """
        image_path = Path(image_path)
        if output_path is None:
            output_path = CACHE_DIR / f"resized_{image_path.stem}.png"
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        # Canvas olustur
        canvas = Image.new("RGB", (self.width, self.height), self.bg_color)

        # Gorseli ac ve boyutlandir
        img = Image.open(image_path).convert("RGB")

        # Kullanilabilir alan (padding cikartilmis)
        available_w = self.width - (padding * 2)
        available_h = self.height - (padding * 2)

        # Orani koruyarak boyutlandir
        img.thumbnail((available_w, available_h), Image.LANCZOS)

        # Ortala
        x = (self.width - img.width) // 2
        y = (self.height - img.height) // 2

        canvas.paste(img, (x, y))
        canvas.save(str(output_path), quality=95)

        return str(output_path)

    # ==========================================
    # Video Olusturma
    # ==========================================
    def create_image_clip(
        self,
        image_path: str | Path,
        duration: float,
        effect: str = "zoom_in",
    ) -> ImageClip:
        """
        Gorseldan animasyonlu video klibi olusturur.

        Args:
            image_path: Gorsel dosyasi yolu
            duration: Klip suresi (saniye)
            effect: Efekt turu ("zoom_in", "zoom_out", "pan_left", "pan_right", "none")

        Returns:
            ImageClip: MoviePy klip objesi
        """
        # Gorseli dikey formata cevir
        resized = self.resize_to_vertical(image_path)
        clip = ImageClip(resized).with_duration(duration)

        # Efekt uygula
        if effect == "zoom_in":
            clip = self._apply_zoom(clip, start_scale=1.0, end_scale=1.15)
        elif effect == "zoom_out":
            clip = self._apply_zoom(clip, start_scale=1.15, end_scale=1.0)
        elif effect == "pan_left":
            clip = self._apply_pan(clip, direction="left")
        elif effect == "pan_right":
            clip = self._apply_pan(clip, direction="right")

        return clip

    def _apply_zoom(
        self,
        clip: ImageClip,
        start_scale: float = 1.0,
        end_scale: float = 1.15,
    ) -> ImageClip:
        """Zoom efekti uygular (yavas yaklasma/uzaklasma)."""
        w, h = clip.size

        def zoom_effect(get_frame, t):
            progress = t / clip.duration if clip.duration > 0 else 0
            scale = start_scale + (end_scale - start_scale) * progress

            frame = get_frame(t)

            # PIL ile resize
            img = Image.fromarray(frame)
            new_w = int(w * scale)
            new_h = int(h * scale)
            img = img.resize((new_w, new_h), Image.LANCZOS)

            # Ortadan kırp
            left = (new_w - w) // 2
            top = (new_h - h) // 2
            img = img.crop((left, top, left + w, top + h))

            return np.array(img)

        return clip.transform(zoom_effect)

    def _apply_pan(
        self,
        clip: ImageClip,
        direction: str = "left",
        amount: float = 0.05,
    ) -> ImageClip:
        """Yatay pan (kayma) efekti uygular."""
        w, h = clip.size

        def pan_effect(get_frame, t):
            progress = t / clip.duration if clip.duration > 0 else 0
            frame = get_frame(t)

            img = Image.fromarray(frame)
            # Biraz buyut
            new_w = int(w * 1.1)
            new_h = int(h * 1.1)
            img = img.resize((new_w, new_h), Image.LANCZOS)

            # Pan offset hesapla
            max_offset = new_w - w
            if direction == "left":
                offset_x = int(max_offset * progress)
            else:
                offset_x = int(max_offset * (1 - progress))
            offset_y = (new_h - h) // 2

            img = img.crop((offset_x, offset_y, offset_x + w, offset_y + h))
            return np.array(img)

        return clip.transform(pan_effect)

    # ==========================================
    # Altyazi Yakma
    # ==========================================
    def create_subtitle_clips(
        self,
        segments,
        font_size: int = 52,
        font_color: str = "white",
        stroke_color: str = "black",
        stroke_width: int = 3,
        highlight_color: str = "yellow",
        position: str = "bottom",
    ) -> list:
        """
        Altyazi segmentlerinden TextClip listesi olusturur.

        Args:
            segments: SubtitleSegment listesi
            font_size: Yazi boyutu
            font_color: Yazi rengi
            stroke_color: Dis cizgi rengi
            stroke_width: Dis cizgi kalinligi
            highlight_color: Vurgulama rengi
            position: Konum ("bottom", "center", "top")

        Returns:
            list: TextClip listesi
        """
        subtitle_clips = []
        y_pos = self._get_subtitle_y(position)

        for seg in segments:
            if not seg.text.strip():
                continue

            start_sec = seg.start_ms / 1000.0
            end_sec = seg.end_ms / 1000.0
            duration = max(0.1, end_sec - start_sec)

            # Altyazi gorseli olustur (Pillow ile)
            sub_img = self._render_subtitle_image(
                text=seg.text,
                font_size=font_size,
                text_color=font_color,
                stroke_color=stroke_color,
                stroke_width=stroke_width,
            )

            clip = (
                ImageClip(np.array(sub_img))
                .with_duration(duration)
                .with_start(start_sec)
                .with_position(("center", y_pos))
            )

            subtitle_clips.append(clip)

        return subtitle_clips

    def _render_subtitle_image(
        self,
        text: str,
        font_size: int = 52,
        text_color: str = "white",
        stroke_color: str = "black",
        stroke_width: int = 3,
        max_width: int | None = None,
    ) -> Image.Image:
        """
        Pillow ile altyazi gorseli olusturur (seffaf arka plan).

        Args:
            text: Altyazi metni
            font_size: Yazi boyutu

        Returns:
            PIL Image (RGBA)
        """
        if max_width is None:
            max_width = self.width - 80

        # Font yukle (sistem fontu veya fallback)
        import platform
        font_path = "arial.ttf"
        try:
            font = ImageFont.truetype(font_path, font_size)
        except (OSError, IOError):
            sys_plat = platform.system()
            if sys_plat == "Windows":
                font_path = "C:/Windows/Fonts/arial.ttf"
            elif sys_plat == "Darwin":  # macOS
                font_path = "/Library/Fonts/Arial.ttf"
            else:  # Linux
                font_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
            
            try:
                font = ImageFont.truetype(font_path, font_size)
            except (OSError, IOError):
                font = ImageFont.load_default()

        # Metin boyutunu hesapla
        dummy_img = Image.new("RGBA", (1, 1))
        dummy_draw = ImageDraw.Draw(dummy_img)
        bbox = dummy_draw.textbbox((0, 0), text, font=font)
        text_w = bbox[2] - bbox[0]
        text_h = bbox[3] - bbox[1]

        # Padding ekle
        padding = stroke_width * 2 + 10
        img_w = text_w + padding * 2
        img_h = text_h + padding * 2

        # Seffaf gorsel olustur
        img = Image.new("RGBA", (img_w, img_h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        # Stroke (dis cizgi) ciz
        x, y = padding, padding
        if stroke_width > 0:
            for dx in range(-stroke_width, stroke_width + 1):
                for dy in range(-stroke_width, stroke_width + 1):
                    if dx * dx + dy * dy <= stroke_width * stroke_width:
                        draw.text(
                            (x + dx, y + dy), text,
                            font=font, fill=stroke_color,
                        )

        # Ana metin
        draw.text((x, y), text, font=font, fill=text_color)

        return img

    def _get_subtitle_y(self, position: str) -> int:
        """Altyazi Y konumunu hesaplar."""
        if position == "top":
            return int(self.height * 0.1)
        elif position == "center":
            return int(self.height * 0.45)
        else:  # bottom
            return int(self.height * 0.78)

    # ==========================================
    # Final Render
    # ==========================================
    def render_video(
        self,
        image_paths: list[str | Path],
        audio_path: str | Path,
        subtitle_segments=None,
        output_path: str | Path | None = None,
        effects: list[str] | None = None,
        overlay_effect: str = "none",
        font_size: int = 52,
        font_color: str = "white",
        highlight_color: str = "yellow",
        font_name: str = "arial.ttf",
    ) -> str:
        """
        Final videoyu render eder. Hem resimleri hem de video kliplerini destekler.

        Args:
            image_paths: Gorsel veya video dosya yollari listesi
            audio_path: Ses dosyasi yolu
            subtitle_segments: SubtitleSegment listesi (opsiyonel)
            output_path: Cikti video yolu
            effects: Her gorsel icin efekt listesi
            overlay_effect: Uygulanacak atmosfer efekti ("grain", "vhs", "light_leak", "none")
            font_size: Altyazi boyutu
            font_color: Altyazi rengi
            highlight_color: Altyazi vurgulama rengi
            font_name: Altyazi font ismi (sistemde kurulu veya ttf dosyasi)

        Returns:
            str: Render edilen video dosyasi yolu
        """
        if output_path is None:
            output_path = OUTPUT_DIR / "output.mp4"
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        # Ses dosyasini yukle
        audio = AudioFileClip(str(audio_path))
        total_duration = audio.duration

        # Efekt listesi
        effect_cycle = effects or ["zoom_in", "zoom_out", "pan_left", "pan_right"]
        if not image_paths:
            raise ValueError("En az bir gorsel veya video klibi gerekli!")

        # Her klip icin sure hesapla
        per_image_duration = total_duration / len(image_paths)

        # Klipleri olustur
        clips = []
        for i, media_path in enumerate(image_paths):
            media_path = Path(media_path)
            ext = media_path.suffix.lower()
            
            # Video dosyası kontrolü
            if ext in [".mp4", ".webm", ".mov", ".avi", ".mkv"]:
                try:
                    print(f"[RENDER] Video klip yukleniyor: {media_path}")
                    clip = VideoFileClip(str(media_path))
                    clip = clip.without_audio()
                    
                    # Orani koruyarak dikey 9:16 formatina kes
                    w_vid, h_vid = clip.size
                    target_ratio = 9.0 / 16.0
                    current_ratio = w_vid / h_vid
                    
                    if current_ratio > target_ratio:
                        new_w = int(h_vid * target_ratio)
                        x1 = (w_vid - new_w) // 2
                        clip = clip.with_effects([vfx.Crop(x1=x1, y1=0, x2=x1 + new_w, y2=h_vid)])
                    elif current_ratio < target_ratio:
                        new_h = int(w_vid / target_ratio)
                        y1 = (h_vid - new_h) // 2
                        clip = clip.with_effects([vfx.Crop(x1=0, y1=y1, x2=w_vid, y2=y1 + new_h)])
                        
                    # Target cozunurluge resize et
                    clip = clip.with_effects([vfx.Resize(new_size=(self.width, self.height))])
                    
                    # Süre ayarlaması
                    if clip.duration < per_image_duration:
                        # Tekrarla (loop)
                        clip = clip.with_effects([vfx.Loop(duration=per_image_duration)])
                    else:
                        clip = clip.subclipped(0, per_image_duration)
                        
                    # Transition crossfade
                    clip = clip.with_effects([vfx.CrossFadeIn(0.3)])
                    clips.append(clip)
                except Exception as e:
                    print(f"[UYARI] Video yukleme hatasi: {e}. Resim fallback denenecek.")
                    # Eğer hata olursa düz renk slide yap
                    canvas = Image.new("RGB", (self.width, self.height), self.bg_color)
                    fallback_path = CACHE_DIR / f"fallback_{media_path.stem}.png"
                    canvas.save(str(fallback_path))
                    clip = self.create_image_clip(str(fallback_path), per_image_duration, "zoom_in")
                    clip = clip.with_effects([vfx.CrossFadeIn(0.3)])
                    clips.append(clip)
            else:
                # Görsel dosyası
                clip = self.create_image_clip(
                    image_path=media_path,
                    duration=per_image_duration,
                    effect=effect_cycle[i % len(effect_cycle)],
                )
                clip = clip.with_effects([vfx.CrossFadeIn(0.3)])
                clips.append(clip)

        # Klipleri birlestir
        video = concatenate_videoclips(clips, method="compose")
        video = video.with_duration(total_duration)

        # ── Atmosfer / Overlay Efektleri Uygula ──────────────────────────────
        def apply_film_grain(img_array):
            h, w, c = img_array.shape
            # Uniform gürültü ekle
            noise = np.random.randint(-12, 12, (h, w, c), dtype=np.int16)
            noisy_img = np.clip(img_array.astype(np.int16) + noise, 0, 255).astype(np.uint8)
            return noisy_img

        def apply_vhs_glitch(img_array, t):
            h, w, c = img_array.shape
            img = img_array.copy()
            
            # Zaman tabanlı satır kayması (glitch)
            if int(t * 12) % 22 == 0:
                glitch_y = int(np.random.rand() * (h - 60))
                glitch_h = int(np.random.rand() * 25) + 8
                shift = int(np.random.randint(-12, 12))
                img[glitch_y:glitch_y+glitch_h, :, :] = np.roll(img[glitch_y:glitch_y+glitch_h, :, :], shift, axis=1)
                
            # RGB renk ayrışması (split)
            r = np.roll(img[:, :, 0], -1, axis=1)
            g = img[:, :, 1]
            b = np.roll(img[:, :, 2], 1, axis=1)
            img = np.stack([r, g, b], axis=2)
            
            # Scanline (yatay çizgiler)
            img[::3, :, :] = (img[::3, :, :].astype(float) * 0.85).astype(np.uint8)
            return img

        def apply_light_leak(img_array, t):
            h, w, c = img_array.shape
            img_pil = Image.fromarray(img_array)
            overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            draw = ImageDraw.Draw(overlay)
            
            # Hareketli turuncu/kızıl ışık
            cx = int(w * (0.2 + 0.3 * np.sin(t * 0.7)))
            cy = int(h * (0.85 + 0.1 * np.cos(t * 0.4)))
            for r in range(350, 100, -40):
                alpha = int((1.0 - (r / 350.0)) * 35 * (0.6 + 0.4 * np.sin(t * 1.3)))
                draw.ellipse([cx-r, cy-r, cx+r, cy+r], fill=(255, 95, 10, alpha))
                
            # Hareketli mor/pembe ışık
            cx2 = int(w * (0.85 + 0.15 * np.cos(t * 1.0)))
            cy2 = int(h * (0.15 + 0.15 * np.sin(t * 0.8)))
            for r in range(250, 80, -30):
                alpha = int((1.0 - (r / 250.0)) * 25 * (0.5 + 0.5 * np.cos(t * 1.8)))
                draw.ellipse([cx2-r, cy2-r, cx2+r, cy2+r], fill=(138, 43, 226, alpha))
                
            img_pil.paste(overlay, (0, 0), overlay)
            return np.array(img_pil)

        if overlay_effect == "grain":
            print("[RENDER] Film Grain efekti uygulaniyor...")
            video = video.transform(lambda gf, t: apply_film_grain(gf(t)))
        elif overlay_effect == "vhs":
            print("[RENDER] VHS Glitch efekti uygulaniyor...")
            video = video.transform(lambda gf, t: apply_vhs_glitch(gf(t), t))
        elif overlay_effect == "light_leak":
            print("[RENDER] Light Leak efekti uygulaniyor...")
            video = video.transform(lambda gf, t: apply_light_leak(gf(t), t))

        # Altyazi ekle
        layers = [video]
        if subtitle_segments:
            # Custom font ve stil tercihleriyle altyazıları oluştur
            sub_clips = self.create_subtitle_clips(
                subtitle_segments,
                font_size=font_size,
                font_color=font_color,
                highlight_color=highlight_color,
            )
            layers.extend(sub_clips)

        # Tum katmanlari birlesik video yap
        final = CompositeVideoClip(layers, size=(self.width, self.height))
        final = final.with_audio(audio)

        # Render
        print(f"[RENDER] Video olusturuluyor: {output_path}")
        final.write_videofile(
            str(output_path),
            fps=self.fps,
            codec="libx264",
            audio_codec="aac",
            preset="medium",
            threads=4,
            logger="bar",
        )

        # Temizlik
        audio.close()
        for clip in clips:
            clip.close()
        final.close()

        print(f"[RENDER] Tamamlandi: {output_path}")
        return str(output_path)
