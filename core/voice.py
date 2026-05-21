"""
core/voice.py -- Seslendirme ve altyazi uretim motoru.

Edge-TTS kullanarak:
- Metinden konusma (TTS) sesi uretir
- Cumle ve kelime bazli zaman damgalari hesaplar
- SRT formatinda altyazi dosyasi olusturur

Desteklenen diller: Turkce (tr), Ingilizce (en)
"""

import asyncio
from pathlib import Path
from dataclasses import dataclass, field

import edge_tts

from config.settings import (
    EDGE_TTS_VOICE_TR,
    EDGE_TTS_VOICE_EN,
    CACHE_DIR,
    SUPPORTED_LANGUAGES,
    DEFAULT_LANGUAGE,
)


@dataclass
class SubtitleSegment:
    """Altyazi segmenti -- zamanlanmis bir metin parcasi."""
    index: int
    text: str
    start_ms: int   # Baslangic zamani (milisaniye)
    end_ms: int     # Bitis zamani (milisaniye)

    @property
    def start_srt(self) -> str:
        """SRT formatinda baslangic zamani (HH:MM:SS,mmm)."""
        return self._ms_to_srt(self.start_ms)

    @property
    def end_srt(self) -> str:
        """SRT formatinda bitis zamani (HH:MM:SS,mmm)."""
        return self._ms_to_srt(self.end_ms)

    @property
    def duration_ms(self) -> int:
        """Segment suresi (milisaniye)."""
        return self.end_ms - self.start_ms

    @staticmethod
    def _ms_to_srt(ms: int) -> str:
        """Milisaniyeyi SRT zaman formatina cevirir."""
        hours = ms // 3_600_000
        minutes = (ms % 3_600_000) // 60_000
        seconds = (ms % 60_000) // 1_000
        millis = ms % 1_000
        return f"{hours:02d}:{minutes:02d}:{seconds:02d},{millis:03d}"

    def to_srt_block(self) -> str:
        """SRT formatinda tek bir blok uretir."""
        return f"{self.index}\n{self.start_srt} --> {self.end_srt}\n{self.text}\n"

    def split_words(self) -> list["SubtitleSegment"]:
        """
        Segmenti kelimelere boler, zamani esit dagilir.
        Dinamik altyazi (kelime kelime gosterim) icin kullanilir.
        """
        words = self.text.split()
        if not words:
            return []

        total_duration = self.duration_ms
        per_word = total_duration / len(words) if words else 0
        result = []

        for i, word in enumerate(words):
            w_start = self.start_ms + int(i * per_word)
            w_end = self.start_ms + int((i + 1) * per_word)
            result.append(SubtitleSegment(
                index=i + 1,
                text=word,
                start_ms=w_start,
                end_ms=w_end,
            ))

        return result


class VoiceEngine:
    """
    Edge-TTS tabanli seslendirme motoru.

    Metin -> Ses dosyasi + zamanlanmis altyazi segmentleri uretir.
    SubMaker API kullanarak cumle bazli timestamp alir,
    istege bagli olarak kelime bazli parcalama yapar.
    """

    # Dil -> Ses eslemesi
    VOICE_MAP = {
        "tr": EDGE_TTS_VOICE_TR,
        "en": EDGE_TTS_VOICE_EN,
    }

    def __init__(self, language: str = DEFAULT_LANGUAGE, voice: str | None = None):
        """
        Args:
            language: Ses dili ("tr" veya "en")
            voice: Özel ses adı (örneğin "tr-TR-AhmetNeural")
        """
        if language not in SUPPORTED_LANGUAGES:
            raise ValueError(
                f"Desteklenmeyen dil: {language}. "
                f"Desteklenen: {SUPPORTED_LANGUAGES}"
            )
        self.language = language
        self.voice = voice if voice else self.VOICE_MAP[language]

    def generate_audio(
        self,
        text: str,
        output_path: str | Path | None = None,
        rate: str = "+0%",
        volume: str = "+0%",
        split_to_words: bool = False,
        max_words_per_segment: int = 5,
    ) -> dict:
        """
        Metni sese cevirir ve zamanlanmis altyazi segmentleri dondurur.

        Args:
            text: Seslendirilecek metin
            output_path: Cikti ses dosyasi yolu (None ise cache'e kaydeder)
            rate: Konusma hizi (orn: "+10%", "-20%")
            volume: Ses seviyesi (orn: "+50%", "-10%")
            split_to_words: True ise cumleleri kelimelere boler
            max_words_per_segment: Kelime bazli bolmede segment basina maks kelime

        Returns:
            dict: {
                "audio_path": str,              # Ses dosyasi yolu
                "segments": list,               # SubtitleSegment listesi
                "word_segments": list | None,   # Kelime bazli segmentler (opsiyonel)
                "duration_ms": int,             # Toplam sure (ms)
                "srt_content": str,             # SRT altyazi icerigi
            }
        """
        # Varsayilan cikti yolu
        if output_path is None:
            output_path = CACHE_DIR / "tts_output.mp3"
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        # Async fonksiyonu senkron calistir
        return asyncio.run(
            self._generate_async(
                text, output_path, rate, volume,
                split_to_words, max_words_per_segment,
            )
        )

    async def _generate_async(
        self,
        text: str,
        output_path: Path,
        rate: str,
        volume: str,
        split_to_words: bool,
        max_words_per_segment: int,
    ) -> dict:
        """Edge-TTS ile asenkron ses ve altyazi uretimi."""
        communicate = edge_tts.Communicate(
            text=text,
            voice=self.voice,
            rate=rate,
            volume=volume,
        )

        # SubMaker ile altyazi verisi topla
        submaker = edge_tts.SubMaker()

        with open(output_path, "wb") as audio_file:
            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    audio_file.write(chunk["data"])
                else:
                    submaker.feed(chunk)

        # SubMaker cues'larini SubtitleSegment'lere donustur
        segments = self._parse_submaker_cues(submaker)

        # SRT icerigi
        srt_content = submaker.get_srt()

        # Toplam sure
        duration_ms = segments[-1].end_ms if segments else 0

        # Kelime bazli bolme (opsiyonel)
        word_segments = None
        if split_to_words and segments:
            word_segments = self._split_to_word_segments(
                segments, max_words_per_segment
            )

        return {
            "audio_path": str(output_path),
            "segments": segments,
            "word_segments": word_segments,
            "duration_ms": duration_ms,
            "srt_content": srt_content,
        }

    def _parse_submaker_cues(
        self, submaker: edge_tts.SubMaker
    ) -> list[SubtitleSegment]:
        """SubMaker cues'larini SubtitleSegment listesine donusturur."""
        segments = []

        for cue in submaker.cues:
            # timedelta -> milisaniye
            start_ms = int(cue.start.total_seconds() * 1000)
            end_ms = int(cue.end.total_seconds() * 1000)

            segments.append(SubtitleSegment(
                index=cue.index,
                text=cue.content,
                start_ms=start_ms,
                end_ms=end_ms,
            ))

        return segments

    def _split_to_word_segments(
        self,
        segments: list[SubtitleSegment],
        max_words: int = 5,
    ) -> list[SubtitleSegment]:
        """
        Cumle segmentlerini kelime gruplarina boler.

        Her segment max_words kelime icerir, zamanlar
        cumle suresi uzerinden esit dagitilir.

        Args:
            segments: Cumle bazli segmentler
            max_words: Grup basina maks kelime

        Returns:
            list: Kelime gruplarina bolunmus segmentler
        """
        word_segments = []
        index = 1

        for seg in segments:
            words = seg.text.split()
            if not words:
                continue

            # Kelimeleri gruplara bol
            per_word_ms = seg.duration_ms / len(words) if words else 0

            for group_start in range(0, len(words), max_words):
                group_words = words[group_start:group_start + max_words]
                group_text = " ".join(group_words)

                w_start = seg.start_ms + int(group_start * per_word_ms)
                w_end = seg.start_ms + int(
                    (group_start + len(group_words)) * per_word_ms
                )

                word_segments.append(SubtitleSegment(
                    index=index,
                    text=group_text,
                    start_ms=w_start,
                    end_ms=w_end,
                ))
                index += 1

        return word_segments

    def generate_srt(
        self,
        segments: list[SubtitleSegment],
        output_path: str | Path | None = None,
    ) -> str:
        """
        SubtitleSegment listesinden SRT altyazi dosyasi uretir.

        Args:
            segments: Altyazi segmentleri
            output_path: Cikti SRT dosyasi yolu

        Returns:
            str: SRT dosya icerigi
        """
        srt_content = "\n".join(seg.to_srt_block() for seg in segments)

        if output_path:
            output_path = Path(output_path)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(srt_content, encoding="utf-8")
            print(f"[SRT] Dosya kaydedildi: {output_path}")

        return srt_content

    def list_voices(self, language_filter: str | None = None) -> list[dict]:
        """
        Kullanilabilir Edge-TTS seslerini listeler.

        Args:
            language_filter: Dil filtresi (orn: "tr", "en")

        Returns:
            list[dict]: Ses bilgileri
        """
        voices = asyncio.run(edge_tts.list_voices())

        if language_filter:
            lang_prefix = f"{language_filter}-"
            voices = [
                v for v in voices
                if v["Locale"].lower().startswith(lang_prefix)
            ]

        return voices
