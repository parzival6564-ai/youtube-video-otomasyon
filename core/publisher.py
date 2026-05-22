"""
core/publisher.py -- Sosyal medya otomatik yayinlama motoru.

Desteklenen platformlar:
- YouTube Shorts (YouTube Data API v3)
- Twitter/X (Tweepy)
- Instagram Reels (Playwright otomasyon - gelecek)
- TikTok (Playwright otomasyon - gelecek)

Her platform icin upload, zamanlama ve durum takibi saglar.
"""

import os
import json
import sqlite3
from pathlib import Path
from datetime import datetime, timedelta

from config.settings import (
    YOUTUBE_CLIENT_SECRET_PATH,
    TWITTER_API_KEY,
    TWITTER_API_SECRET,
    TWITTER_ACCESS_TOKEN,
    TWITTER_ACCESS_SECRET,
    DB_PATH,
)


class ContentDatabase:
    """
    SQLite tabanli icerik ve zamanlama veritabani.

    Tablolar:
    - contents: Video icerik durumu (pending/rendered/published)
    - schedule: Zamanlama bilgileri
    """

    def __init__(self, db_path: str | Path = DB_PATH):
        self.db_path = str(db_path)
        self._init_db()

    def _init_db(self):
        """Veritabani tablolarini olusturur."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS contents (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_name TEXT NOT NULL,
                    status TEXT DEFAULT 'pending',
                    video_path TEXT,
                    audio_path TEXT,
                    script_data TEXT,
                    language TEXT DEFAULT 'tr',
                    scheduled_time DATETIME,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS analytics (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    content_id INTEGER NOT NULL,
                    platform TEXT NOT NULL,
                    views INTEGER DEFAULT 0,
                    likes INTEGER DEFAULT 0,
                    comments INTEGER DEFAULT 0,
                    shares INTEGER DEFAULT 0,
                    date_tracked DATE DEFAULT CURRENT_DATE,
                    FOREIGN KEY (content_id) REFERENCES contents(id)
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS publish_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    content_id INTEGER NOT NULL,
                    platform TEXT NOT NULL,
                    status TEXT DEFAULT 'pending',
                    platform_id TEXT,
                    platform_url TEXT,
                    error_message TEXT,
                    published_at DATETIME,
                    FOREIGN KEY (content_id) REFERENCES contents(id)
                )
            """)
            conn.commit()

    def add_content(
        self,
        project_name: str,
        video_path: str = "",
        audio_path: str = "",
        script_data: str = "",
        language: str = "tr",
        scheduled_time: str | None = None,
    ) -> int:
        """Yeni icerik kaydeder, content_id dondurur."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute("""
                INSERT INTO contents
                (project_name, video_path, audio_path, script_data, language, scheduled_time)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (project_name, video_path, audio_path, script_data, language, scheduled_time))
            conn.commit()
            return cursor.lastrowid

    def update_status(self, content_id: int, status: str, video_path: str = ""):
        """Icerik durumunu gunceller."""
        with sqlite3.connect(self.db_path) as conn:
            if video_path:
                conn.execute("""
                    UPDATE contents
                    SET status = ?, video_path = ?, updated_at = CURRENT_TIMESTAMP
                    WHERE id = ?
                """, (status, video_path, content_id))
            else:
                conn.execute("""
                    UPDATE contents
                    SET status = ?, updated_at = CURRENT_TIMESTAMP
                    WHERE id = ?
                """, (status, content_id))
            conn.commit()

    def log_publish(
        self,
        content_id: int,
        platform: str,
        status: str = "success",
        platform_id: str = "",
        platform_url: str = "",
        error_message: str = "",
    ):
        """Yayinlama logunu kaydeder."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                INSERT INTO publish_log
                (content_id, platform, status, platform_id, platform_url, error_message, published_at)
                VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            """, (content_id, platform, status, platform_id, platform_url, error_message))
            conn.commit()

    def get_pending_content(self) -> list[dict]:
        """Yayinlanmayi bekleyen icerikleri dondurur."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute("""
                SELECT * FROM contents
                WHERE status = 'rendered'
                AND (scheduled_time IS NULL OR scheduled_time <= datetime('now'))
                ORDER BY created_at ASC
            """).fetchall()
            return [dict(row) for row in rows]

    def get_all_content(self, limit: int | None = None, offset: int | None = None) -> list[dict]:
        """Tum icerikleri listeler."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            query = "SELECT * FROM contents ORDER BY created_at DESC"
            params = []
            if limit is not None:
                query += " LIMIT ?"
                params.append(limit)
                if offset is not None:
                    query += " OFFSET ?"
                    params.append(offset)
            rows = conn.execute(query, params).fetchall()
            return [dict(row) for row in rows]

    def get_content_count(self) -> int:
        """Toplam icerik sayisini doner."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM contents")
            row = cursor.fetchone()
            return row[0] if row else 0

    def delete_content(self, content_id: int) -> bool:
        """Belirtilen icerigi veritabanindan siler."""
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.execute("DELETE FROM analytics WHERE content_id = ?", (content_id,))
                conn.execute("DELETE FROM publish_log WHERE content_id = ?", (content_id,))
                conn.execute("DELETE FROM contents WHERE id = ?", (content_id,))
                conn.commit()
            return True
        except Exception as e:
            print(f"[DB] Silme hatası: {e}")
            return False


class Publisher:
    """
    Sosyal medya yayinlama orkestratoru.

    Desteklenen platformlar:
    - youtube: YouTube Shorts (API)
    - twitter: Twitter/X thread (Tweepy)
    - instagram: Instagram Reels (Playwright - gelecek)
    - tiktok: TikTok (Playwright - gelecek)
    """

    def __init__(self):
        self.db = ContentDatabase()

    # ==========================================
    # YouTube Shorts
    # ==========================================
    def upload_youtube_shorts(
        self,
        video_path: str,
        title: str,
        description: str,
        tags: list[str] | None = None,
        content_id: int | None = None,
    ) -> dict:
        """
        YouTube Shorts'a video yukler.

        Gereklilik: YOUTUBE_CLIENT_SECRET_PATH ayarlanmis olmali.

        Args:
            video_path: Video dosyasi yolu
            title: Video basligi
            description: Video aciklamasi
            tags: Etiketler
            content_id: DB icerik ID'si (log icin)

        Returns:
            dict: {"success": bool, "video_id": str, "url": str}
        """
        if not YOUTUBE_CLIENT_SECRET_PATH or not os.path.exists(YOUTUBE_CLIENT_SECRET_PATH):
            result = {
                "success": False,
                "error": "YouTube client_secret.json bulunamadi. "
                         "YOUTUBE_CLIENT_SECRET_PATH ayarlayin.",
            }
            if content_id:
                self.db.log_publish(
                    content_id, "youtube", "error",
                    error_message=result["error"],
                )
            return result

        try:
            from googleapiclient.discovery import build
            from google_auth_oauthlib.flow import InstalledAppFlow
            from google.oauth2.credentials import Credentials
            from google.auth.transport.requests import Request

            SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
            token_path = Path(DB_PATH).parent / "youtube_token.json"
            credentials = None

            if token_path.exists():
                try:
                    credentials = Credentials.from_authorized_user_file(str(token_path), SCOPES)
                except Exception as token_err:
                    print(f"[PUBLISHER] Token file load error: {token_err}")

            if not credentials or not credentials.valid:
                if credentials and credentials.expired and credentials.refresh_token:
                    try:
                        credentials.refresh(Request())
                    except Exception as refresh_err:
                        print(f"[PUBLISHER] Token refresh error: {refresh_err}")
                        credentials = None
                
                if not credentials or not credentials.valid:
                    flow = InstalledAppFlow.from_client_secrets_file(
                        YOUTUBE_CLIENT_SECRET_PATH, SCOPES
                    )
                    credentials = flow.run_local_server(port=0, open_browser=False)
                
                # Token kaydet
                try:
                    with open(token_path, "w") as token_file:
                        token_file.write(credentials.to_json())
                except Exception as save_err:
                    print(f"[PUBLISHER] Token save error: {save_err}")

            youtube = build("youtube", "v3", credentials=credentials)

            body = {
                "snippet": {
                    "title": title[:100],  # YouTube max 100 karakter
                    "description": description,
                    "tags": tags or [],
                    "categoryId": "28",  # Science & Technology
                },
                "status": {
                    "privacyStatus": "public",
                    "selfDeclaredMadeForKids": False,
                    "madeForKids": False,
                },
            }

            from googleapiclient.http import MediaFileUpload
            media = MediaFileUpload(
                video_path, mimetype="video/mp4", resumable=True
            )

            request = youtube.videos().insert(
                part=",".join(body.keys()),
                body=body,
                media_body=media,
            )
            response = request.execute()
            video_id = response["id"]
            url = f"https://youtube.com/shorts/{video_id}"

            if content_id:
                self.db.log_publish(
                    content_id, "youtube", "success",
                    platform_id=video_id, platform_url=url,
                )

            return {"success": True, "video_id": video_id, "url": url}

        except Exception as e:
            error_msg = str(e)
            if content_id:
                self.db.log_publish(
                    content_id, "youtube", "error",
                    error_message=error_msg,
                )
            return {"success": False, "error": error_msg}

    # ==========================================
    # Twitter / X
    # ==========================================
    def post_twitter_thread(
        self,
        tweets: list[str],
        media_path: str | None = None,
        content_id: int | None = None,
    ) -> dict:
        """
        Twitter/X'e thread yayin yapar.

        Args:
            tweets: Tweet metinleri listesi
            media_path: Ilk tweet'e eklenecek medya yolu
            content_id: DB icerik ID'si

        Returns:
            dict: {"success": bool, "tweet_ids": list, "url": str}
        """
        if not all([TWITTER_API_KEY, TWITTER_API_SECRET,
                     TWITTER_ACCESS_TOKEN, TWITTER_ACCESS_SECRET]):
            result = {
                "success": False,
                "error": "Twitter API anahtarlari eksik. .env dosyasini kontrol edin.",
            }
            if content_id:
                self.db.log_publish(
                    content_id, "twitter", "error",
                    error_message=result["error"],
                )
            return result

        try:
            import tweepy

            client = tweepy.Client(
                consumer_key=TWITTER_API_KEY,
                consumer_secret=TWITTER_API_SECRET,
                access_token=TWITTER_ACCESS_TOKEN,
                access_token_secret=TWITTER_ACCESS_SECRET,
            )

            tweet_ids = []
            previous_id = None

            for i, tweet_text in enumerate(tweets):
                # Thread numaralandirmasi
                numbered_text = f"{i+1}/{len(tweets)} {tweet_text}"
                if len(numbered_text) > 280:
                    numbered_text = tweet_text[:280]

                response = client.create_tweet(
                    text=numbered_text,
                    in_reply_to_tweet_id=previous_id,
                )
                tweet_id = response.data["id"]
                tweet_ids.append(tweet_id)
                previous_id = tweet_id

            url = f"https://x.com/i/status/{tweet_ids[0]}" if tweet_ids else ""

            if content_id:
                self.db.log_publish(
                    content_id, "twitter", "success",
                    platform_id=str(tweet_ids[0]) if tweet_ids else "",
                    platform_url=url,
                )

            return {"success": True, "tweet_ids": tweet_ids, "url": url}

        except Exception as e:
            error_msg = str(e)
            if content_id:
                self.db.log_publish(
                    content_id, "twitter", "error",
                    error_message=error_msg,
                )
            return {"success": False, "error": error_msg}

    # ==========================================
    # Instagram Reels (Gelecek)
    # ==========================================
    def upload_instagram_reel(
        self,
        video_path: str,
        caption: str,
        content_id: int | None = None,
    ) -> dict:
        """
        Instagram Reels'a video yukler.
        NOT: Playwright otomasyonu ile gerceklestirilecek (Phase 4+).
        """
        return {
            "success": False,
            "error": "Instagram Reels entegrasyonu henuz hazir degil. Phase 4+'da eklenecek.",
        }

    # ==========================================
    # TikTok (Gelecek)
    # ==========================================
    def upload_tiktok(
        self,
        video_path: str,
        caption: str,
        content_id: int | None = None,
    ) -> dict:
        """
        TikTok'a video yukler.
        NOT: Playwright otomasyonu ile gerceklestirilecek (Phase 4+).
        """
        return {
            "success": False,
            "error": "TikTok entegrasyonu henuz hazir degil. Phase 4+'da eklenecek.",
        }

    # ==========================================
    # Toplu Yayinlama
    # ==========================================
    def publish_all_pending(self, platforms: list[str] | None = None) -> list[dict]:
        """
        Bekleyen tum icerikleri belirtilen platformlara yayin yapar.

        Args:
            platforms: Hedef platformlar listesi (None ise tumu)

        Returns:
            list[dict]: Her icerik icin yayinlama sonuclari
        """
        if platforms is None:
            platforms = ["youtube", "twitter"]

        pending = self.db.get_pending_content()
        results = []

        for content in pending:
            content_result = {
                "content_id": content["id"],
                "project_name": content["project_name"],
                "platforms": {},
            }

            for platform in platforms:
                if platform == "youtube" and content.get("video_path"):
                    script_data = json.loads(content.get("script_data", "{}"))
                    inner_script = script_data.get("script", {})
                    raw_tags = script_data.get("hashtags", [])
                    
                    if isinstance(raw_tags, dict):
                        youtube_tags = raw_tags.get("youtube", [])
                    else:
                        youtube_tags = raw_tags
                        
                    result = self.upload_youtube_shorts(
                        video_path=content["video_path"],
                        title=inner_script.get("title", content["project_name"]),
                        description=inner_script.get("full_script", ""),
                        tags=youtube_tags,
                        content_id=content["id"],
                    )
                    content_result["platforms"]["youtube"] = result

                elif platform == "twitter":
                    script_data = json.loads(content.get("script_data", "{}"))
                    tweets = script_data.get("tweets", [])
                    if tweets:
                        result = self.post_twitter_thread(
                            tweets=tweets,
                            content_id=content["id"],
                        )
                        content_result["platforms"]["twitter"] = result

            # Durumu guncelle
            if any(
                r.get("success") for r in content_result["platforms"].values()
            ):
                self.db.update_status(content["id"], "published")

            results.append(content_result)

        return results
