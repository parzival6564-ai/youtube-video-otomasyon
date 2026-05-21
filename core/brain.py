"""
core/brain.py — LLM tabanlı içerik üretim motoru.

Gemini API kullanarak:
- Viral video scriptleri
- Twitter thread'leri
- Platform bazlı hashtagler üretir.

Desteklenen diller: Türkçe (tr), İngilizce (en)
"""

import json
import re

import google.generativeai as genai

from config.settings import (
    GEMINI_API_KEY,
    SUPPORTED_LANGUAGES,
    DEFAULT_LANGUAGE,
)


# Gemini API yapılandırması
if GEMINI_API_KEY:
    genai.configure(api_key=GEMINI_API_KEY)

# Kullanılacak model
MODEL_NAME = "gemini-2.5-flash"


class ContentBrain:
    """
    AI içerik üretim motoru.

    Proje verilerini (isim, açıklama, özellikler) alıp
    video scriptleri, tweet thread'leri ve hashtagler üretir.
    """

    def __init__(self, language: str = DEFAULT_LANGUAGE):
        """
        Args:
            language: İçerik dili ("tr" veya "en")
        """
        if language not in SUPPORTED_LANGUAGES:
            raise ValueError(
                f"Desteklenmeyen dil: {language}. "
                f"Desteklenen: {SUPPORTED_LANGUAGES}"
            )
        self.language = language
        
        # API anahtarını dinamik olarak yükle
        from config.settings import get_gemini_api_key
        key = get_gemini_api_key()
        if key:
            genai.configure(api_key=key)
            
        self.model = genai.GenerativeModel(MODEL_NAME)

    def _generate_with_retry(self, prompt: str, max_retries: int = 2, initial_backoff: float = 2.0):
        """
        Gemini API'ye istek atar ve 429 (Rate Limit) durumunda exponential backoff ile tekrar dener.
        Eğer gemini-2.5-flash günlük limiti aşılmışsa otomatik olarak gemini-1.5-flash modeline geçiş yapar.
        """
        import time
        import random
        from google.api_core.exceptions import ResourceExhausted, GoogleAPICallError
        
        backoff = initial_backoff
        for attempt in range(max_retries):
            try:
                # API anahtarını güncel ayarlardan tekrar yapılandır (dinamik değişiklikler için)
                from config.settings import get_gemini_api_key
                key = get_gemini_api_key()
                if key:
                    genai.configure(api_key=key)
                
                return self.model.generate_content(prompt)
            except Exception as e:
                err_msg = str(e)
                is_quota = isinstance(e, (ResourceExhausted, GoogleAPICallError)) or any(
                    x in err_msg for x in ["429", "ResourceExhausted", "Quota exceeded", "quota"]
                )
                
                if is_quota:
                    # 2.5-flash günlük limiti dolduysa gemini-2.0-flash modeline otomatik geçiş
                    if "gemini-2.5-flash" in self.model.model_name:
                        print(f"[UYARI] [Gemini Quota] gemini-2.5-flash kotası aşıldı. Otomatik olarak gemini-2.0-flash modeline geçiliyor...")
                        self.model = genai.GenerativeModel("gemini-2.0-flash")
                        try:
                            return self.model.generate_content(prompt)
                        except Exception as inner_e:
                            err_msg = str(inner_e)
                    
                    # 2.0-flash da dolduysa gemini-flash-latest modeline otomatik geçiş
                    if "gemini-2.0-flash" in self.model.model_name:
                        print(f"[UYARI] [Gemini Quota] gemini-2.0-flash kotası aşıldı. Otomatik olarak gemini-flash-latest modeline geçiliyor...")
                        self.model = genai.GenerativeModel("gemini-flash-latest")
                        try:
                            return self.model.generate_content(prompt)
                        except Exception as inner_e:
                            err_msg = str(inner_e)
                    
                    # Model geçişlerinden sonra hâlâ günlük limit veya kota hatası varsa beklemek anlamsızdır
                    is_daily_limit = any(
                        x.lower() in err_msg.lower()
                        for x in ["daily", "limit: 20", "generaterequestsperday", "freetier"]
                    )
                    if is_daily_limit:
                        print(f"[UYARI] [Gemini Daily Quota] Günlük kota sınırı aşıldı. Bekleme yapılmadan doğrudan hata fırlatılıyor.")
                        raise Exception(f"Gemini Daily Quota Exceeded: {err_msg}")
                    
                    print(f"[UYARI] [Gemini Rate Limit] İstek limiti aşıldı (Deneme {attempt + 1}/{max_retries}): {err_msg}")
                    if attempt == max_retries - 1:
                        raise e
                    
                    sleep_time = backoff + random.uniform(1.0, 2.0)
                    print(f"[BEKLEME] [Gemini Rate Limit] {sleep_time:.2f} saniye bekleniyor ve tekrar denenecek...")
                    time.sleep(sleep_time)
                    backoff *= 1.5
                else:
                    raise e

    # ==========================================
    # Video Script Üretimi
    # ==========================================
    def generate_video_script(
        self,
        project_name: str,
        description: str,
        key_features: list[str] | None = None,
    ) -> dict:
        """
        30-60 saniyelik viral video scripti üretir. Gemini API hata verirse yerel şablon üretir.

        Args:
            project_name: Proje adı
            description: Proje açıklaması
            key_features: Öne çıkan özellikler listesi

        Returns:
            dict: Script verisi
        """
        lang_label = "Türkçe" if self.language == "tr" else "English"
        features_text = self._format_features(key_features)

        prompt = f"""Sen viral video script yazarısın. Aşağıdaki proje için 30-60 saniyelik kısa, dikey (Shorts/Reels) video scripti yaz.

**Proje:** {project_name}
**Açıklama:** {description}
**Öne Çıkan Özellikler:**
{features_text}

**Kurallar:**
1. Dil: {lang_label}
2. İlk 3 saniye: Dikkat çekici, merak uyandıran bir hook cümlesi
3. Orta kısım: Projenin 3-4 en çarpıcı özelliği, kısa ve vurucu cümlelerle (body)
4. Son: Güçlü bir call-to-action (cta) (beğen, takip et, yorum yap)
5. Toplam süre: 30-60 saniye arası (yaklaşık 80-160 kelime)
6. Ton: Enerjik, heyecanlı, giant kitleye hitap eden
7. Her cümle için (1 adet hook, body dizisindeki her cümle ve 1 adet cta için sırasıyla) Pexels sitesinde dikey formatta aranabilecek İngilizce stok video kelime grupları (search_keywords) belirle. Örneğin: "neon cybersecurity", "galaxy space", "woman walking in forest". Toplam kelime grubu sayısı cümle sayısı ile tam eşit olmalıdır.
8. Her cümle için Imagen gibi yapay zeka görsel üreteçlerine verilebilecek detaylı İngilizce görsel promptları (image_prompts) tasarla. Dikey (9:16) formatta, yüksek çözünürlüklü ve estetik açıdan kaliteli görüntüler oluşturacak şekilde açıklayıcı olmalıdır (örneğin: "Cinematic medium shot of a developer working under neon lights in a futuristic cyber city, highly detailed, photorealistic 8k"). Toplam görsel prompt sayısı cümle sayısı ile tam eşit olmalıdır.

Yanıtını MUTLAKA aşağıdaki JSON formatında ver, başka hiçbir şey ekleme:
{{
    "title": "Video başlığı",
    "hook": "İlk 3 saniyelik dikkat çekici cümle",
    "body": ["Cümle 1", "Cümle 2", "Cümle 3", "Cümle 4"],
    "cta": "Call-to-action cümlesi",
    "search_keywords": ["hook search query", "body 1 search query", "body 2 search query", "body 3 search query", "body 4 search query", "cta search query"],
    "image_prompts": ["hook image prompt", "body 1 image prompt", "body 2 image prompt", "body 3 image prompt", "body 4 image prompt", "cta image prompt"]
}}"""

        try:
            response = self._generate_with_retry(prompt)
            result = self._parse_json_response(response.text)
            if "error" in result:
                raise Exception(result["error"])
        except Exception as e:
            print(f"[UYARI] Gemini API cagrisi basarisiz oldu. Kural tabanli yerel script uretiliyor: {e}")
            result = self._generate_fallback_script(project_name, description, key_features)

        # Tam scripti birleştir
        full_script = (
            f"{result['hook']} "
            f"{' '.join(result['body'])} "
            f"{result['cta']}"
        )
        result["full_script"] = full_script
        result["estimated_duration"] = self._estimate_duration(full_script)

        # Arama kelimeleri kontrolü (eksikse fallback üret)
        total_sentences = 1 + len(result.get("body", [])) + 1
        keywords = result.get("search_keywords", [])
        if not isinstance(keywords, list) or len(keywords) < total_sentences:
            fallback_query = f"{project_name} stock video"
            result["search_keywords"] = [fallback_query] * total_sentences

        # Görsel promptları kontrolü (eksikse fallback üret)
        img_prompts = result.get("image_prompts", [])
        if not isinstance(img_prompts, list) or len(img_prompts) < total_sentences:
            fallback_img_prompts = []
            for i in range(total_sentences):
                kw = result["search_keywords"][i] if i < len(result["search_keywords"]) else project_name
                fallback_img_prompts.append(f"High resolution cinematic image of {kw}, 9:16 portrait orientation, beautiful lighting, highly detailed")
            result["image_prompts"] = fallback_img_prompts

        return result

    def _generate_fallback_script(
        self,
        project_name: str,
        description: str,
        key_features: list[str] | None = None,
    ) -> dict:
        """Gemini API'si basarisiz oldugunda yerel olarak calisan kural tabanli script uretici."""
        title = project_name
        hook = f"Karşınızda {project_name}! Merak ediyor musunuz?" if self.language == "tr" else f"Introducing {project_name}! Are you curious?"
        
        sentences = []
        if key_features:
            for f in key_features:
                if f.strip():
                    sentences.append(f.strip())
        
        desc_sentences = [s.strip() for s in re.split(r'[.!?]', description) if s.strip()]
        for ds in desc_sentences:
            if ds not in sentences:
                sentences.append(ds)
                
        if not sentences:
            if self.language == "tr":
                sentences = ["Bu harika projeyi keşfedin.", "Birçok benzersiz özelliğe sahip.", "Hayatınızı kolaylaştırmak için tasarlandı."]
            else:
                sentences = ["Explore this amazing project.", "It has many unique features.", "Designed to make your life easier."]
        else:
            sentences = sentences[:4]
            
        cta = f"Hemen deneyin ve daha fazlası için takipte kalın!" if self.language == "tr" else "Try it now and follow for more!"
        
        # Arama kelimeleri ve görsel promptları üret
        search_keywords = []
        search_keywords.append("future technology computer")
        for idx in range(len(sentences)):
            search_keywords.append("digital background creative neon")
        search_keywords.append("neon cyber space galaxy")
        
        image_prompts = []
        clean_name = "".join(c for c in project_name if c.isalnum() or c in " -_")
        image_prompts.append(f"High resolution cinematic image of {clean_name} technology concept, 9:16 portrait orientation, beautiful lighting, highly detailed")
        for sent in sentences:
            image_prompts.append(f"Cinematic shot illustrating feature: {sent[:50]}, vertical 9:16 aspect ratio, dramatic lights, hyperrealistic 8k")
        image_prompts.append(f"Outro visual of follow and subscribe button, 9:16 portrait, glowing lights, dark design")
        
        return {
            "title": title,
            "hook": hook,
            "body": sentences,
            "cta": cta,
            "search_keywords": search_keywords,
            "image_prompts": image_prompts
        }

    # ==========================================
    # Toplu Video Fikirleri Üretimi (Batch)
    # ==========================================
    def generate_batch_ideas(self, main_topic: str, count: int = 5) -> list[dict]:
        """
        Verilen ana konudan N adet farklı video fikri türetir.
        """
        lang_label = "Türkçe" if self.language == "tr" else "English"
        
        prompt = f"""Sen viral içerik üreticisisin. Aşağıdaki ana konu hakkında kısa ve dikey (Shorts/Reels) formatta yayınlanabilecek {count} adet benzersiz video fikri üret.
        
**Ana Konu:** {main_topic}
**Dil:** {lang_label}

**Kurallar:**
1. Fikirlerin hepsi birbirinden farklı olmalı, konunun farklı yönlerini ele almalı.
2. Her fikir için:
   - "project_name": Kısa, ilgi çekici ve benzersiz bir proje adı (örn: "UzayGirdabi")
   - "description": Videonun amacını ve ne anlatacağını açıklayan kısa bir açıklama/prompt
   - "features": Video için öne çıkan 3 özellikten oluşan bir dizi

Yanıtını MUTLAKA aşağıdaki JSON formatında ver, başka hiçbir şey ekleme:
{{
    "ideas": [
        {{
            "project_name": "Fikir 1 Adı",
            "description": "Fikir 1 Açıklaması",
            "features": ["Özellik 1", "Özellik 2", "Özellik 3"]
        }},
        ...
    ]
}}"""
        try:
            response = self._generate_with_retry(prompt)
            result = self._parse_json_response(response.text)
            return result.get("ideas", [])
        except Exception as e:
            print(f"[UYARI] Toplu video fikirleri üretilirken Gemini API hatası alındı, yerel üretiliyor: {e}")
            ideas = []
            for i in range(1, count + 1):
                if self.language == "tr":
                    ideas.append({
                        "project_name": f"{main_topic.replace(' ', '')}_Idea{i}",
                        "description": f"{main_topic} konusunu anlatan ilham verici {i}. video fikri.",
                        "features": [f"Özellik {i}.1", f"Özellik {i}.2", f"Özellik {i}.3"]
                    })
                else:
                    ideas.append({
                        "project_name": f"{main_topic.replace(' ', '')}_Idea{i}",
                        "description": f"Inspiring video idea {i} about {main_topic}.",
                        "features": [f"Feature {i}.1", f"Feature {i}.2", f"Feature {i}.3"]
                    })
            return ideas


    # ==========================================
    # Twitter Thread Üretimi
    # ==========================================
    def generate_twitter_thread(
        self,
        project_name: str,
        description: str,
        key_features: list[str] | None = None,
    ) -> list[str]:
        """
        Proje için 4-6 tweet'lik Twitter (X) thread'i üretir.
        """
        lang_label = "Türkçe" if self.language == "tr" else "English"
        features_text = self._format_features(key_features)

        prompt = f"""Aşağıdaki proje için 4-6 tweet'lik bir Twitter thread'i yaz.

**Proje:** {project_name}
**Açıklama:** {description}
**Özellikler:**
{features_text}

**Kurallar:**
1. Dil: {lang_label}
2. Her tweet maksimum 280 karakter
3. İlk tweet dikkat çekici ve merak uyandırıcı olmalı
4. Son tweet güçlü bir CTA içermeli
5. Emoji kullan ama abartma
6. Her tweet kendi başına da anlamlı olmalı

Yanıtını MUTLAKA aşağıdaki JSON formatında ver:
{{
    "tweets": ["Tweet 1 metni", "Tweet 2 metni", "Tweet 3 metni", "Tweet 4 metni"]
}}"""

        try:
            response = self._generate_with_retry(prompt)
            result = self._parse_json_response(response.text)
            return result.get("tweets", [])
        except Exception as e:
            print(f"[UYARI] Twitter thread üretilirken Gemini API hatası alındı, yerel üretiliyor: {e}")
            feat1 = key_features[0] if key_features and len(key_features) > 0 else "İnovasyon"
            feat2 = key_features[1] if key_features and len(key_features) > 1 else "Pratiklik"
            if self.language == "tr":
                return [
                    f"🚀 {project_name} hakkında bilmeniz gereken her şey! Bu projeyi sizler için inceledik. #teknoloji #AI",
                    f"💡 Öne çıkan özellikleri:\n- {feat1}\n- {feat2}",
                    f"🌟 Detaylı açıklama: {description[:120]}...",
                    f"👉 Detaylı bilgi almak ve takip etmek için sayfamızı beğenmeyi unutmayın!"
                ]
            else:
                return [
                    f"🚀 Everything you need to know about {project_name}! We reviewed this project for you. #tech #AI",
                    f"💡 Key features:\n- {feat1}\n- {feat2}",
                    f"🌟 Description: {description[:120]}...",
                    f"👉 Follow and like for more updates on this project!"
                ]

    # ==========================================
    # Hashtag Üretimi
    # ==========================================
    def generate_hashtags(
        self,
        project_name: str,
        description: str,
        platform: str = "youtube",
    ) -> list[str]:
        """
        Platform bazlı hashtag üretir.
        """
        platform_rules = {
            "youtube": "5-10 hashtag, genel ve niş karışımı",
            "twitter": "2-3 hashtag, trend ve niş odaklı",
            "instagram": "15-25 hashtag, popüler ve niş karışımı",
            "tiktok": "3-5 hashtag, trend odaklı",
        }
        rule = platform_rules.get(platform, platform_rules["youtube"])

        prompt = f"""Aşağıdaki proje için {platform.upper()} platformuna uygun hashtagler üret.

**Proje:** {project_name}
**Açıklama:** {description}
**Kural:** {rule}

Yanıtını MUTLAKA aşağıdaki JSON formatında ver:
{{
    "hashtags": ["#hashtag1", "#hashtag2", "#hashtag3"]
}}"""

        try:
            response = self._generate_with_retry(prompt)
            result = self._parse_json_response(response.text)
            return result.get("hashtags", [])
        except Exception as e:
            print(f"[UYARI] Hashtag üretilirken Gemini API hatası alındı, yerel üretiliyor: {e}")
            tag = project_name.replace(" ", "").lower()
            if platform == "youtube":
                return [f"#{tag}", "#shorts", "#trending", "#viral", "#video", "#yapayzeka", "#teknoloji"]
            elif platform == "twitter":
                return [f"#{tag}", "#trend", "#AI"]
            elif platform == "instagram":
                return [f"#{tag}", "#instadaily", "#explore", "#shorts", "#videooftheday", "#yapayzeka"]
            else:
                return [f"#{tag}", "#fyp", "#viral", "#trending"]

    # ==========================================
    # Yardımcı Metodlar
    # ==========================================
    def _format_features(self, features: list[str] | None) -> str:
        """Özellik listesini formatlı metne çevirir."""
        if not features:
            return "- Belirtilmemiş"
        return "\n".join(f"- {f}" for f in features)

    def _parse_json_response(self, text: str) -> dict:
        """LLM yanıtından JSON çıkarır ve parse eder."""
        text = text.strip()

        # Markdown code block temizliği
        if text.startswith("```"):
            text = re.sub(r"^```(?:json)?\s*\n?", "", text)
            text = re.sub(r"\n?\s*```$", "", text)

        try:
            return json.loads(text.strip())
        except json.JSONDecodeError as e:
            print(f"[UYARI] JSON parse hatası: {e}")
            print(f"   Ham yanıt (ilk 200 karakter): {text[:200]}")
            return {"error": str(e), "raw_response": text}

    def _estimate_duration(self, text: str) -> int:
        """
        Metin uzunluğundan tahmini video süresini hesaplar.

        Ortalama konuşma hızı ~2.5 kelime/saniye kabul edilir.
        Sonuç 30-60 saniye aralığına clamp edilir.
        """
        word_count = len(text.split())
        return max(30, min(60, int(word_count / 2.5)))
