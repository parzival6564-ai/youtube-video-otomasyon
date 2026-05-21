"""
core/analytics.py -- Performans metrikleri ve geri bildirim dongusu.

Sosyal medya platformlarindan metrik toplar:
- YouTube: goruntulenme, begeni, yorum
- Twitter: begeni, retweet, yanit
- Instagram/TikTok: goruntulenme, begeni, yorum, paylasim

Basarili icerik yapilarini analiz ederek brain.py'ye
geri bildirim saglar (prompt optimizasyonu).
"""

import json
import sqlite3
from datetime import datetime, date
from pathlib import Path

from config.settings import DB_PATH


class AnalyticsEngine:
    """
    Performans metrikleri toplama ve analiz motoru.

    Metrik toplama -> Veritabanina kaydetme -> Basari analizi
    -> brain.py'ye geri bildirim dongusu.
    """

    def __init__(self, db_path: str | Path = DB_PATH):
        self.db_path = str(db_path)
        self._ensure_tables()

    def _ensure_tables(self):
        """Analytics tablolarinin varligini kontrol eder."""
        with sqlite3.connect(self.db_path) as conn:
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
            conn.commit()

    # ==========================================
    # Metrik Kaydetme
    # ==========================================
    def record_metrics(
        self,
        content_id: int,
        platform: str,
        views: int = 0,
        likes: int = 0,
        comments: int = 0,
        shares: int = 0,
    ):
        """
        Bir icerik icin platform metriklerini kaydeder.

        Args:
            content_id: Icerik ID'si
            platform: Platform adi (youtube, twitter, instagram, tiktok)
            views: Goruntulenme sayisi
            likes: Begeni sayisi
            comments: Yorum sayisi
            shares: Paylasim sayisi
        """
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                INSERT INTO analytics
                (content_id, platform, views, likes, comments, shares)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (content_id, platform, views, likes, comments, shares))
            conn.commit()

    # ==========================================
    # YouTube Metrik Toplama
    # ==========================================
    def fetch_youtube_metrics(self, video_id: str) -> dict:
        """
        YouTube Data API ile video metriklerini ceker.

        Args:
            video_id: YouTube video ID'si

        Returns:
            dict: {"views": int, "likes": int, "comments": int}
        """
        try:
            from googleapiclient.discovery import build
            from config.settings import GEMINI_API_KEY  # YouTube API key olarak

            youtube = build("youtube", "v3", developerKey=GEMINI_API_KEY)
            response = youtube.videos().list(
                part="statistics",
                id=video_id,
            ).execute()

            if response["items"]:
                stats = response["items"][0]["statistics"]
                return {
                    "views": int(stats.get("viewCount", 0)),
                    "likes": int(stats.get("likeCount", 0)),
                    "comments": int(stats.get("commentCount", 0)),
                }
        except Exception as e:
            print(f"[ANALYTICS] YouTube metrik hatasi: {e}")

        return {"views": 0, "likes": 0, "comments": 0}

    # ==========================================
    # Performans Analizi
    # ==========================================
    def get_content_performance(self, content_id: int) -> list[dict]:
        """Bir icerigin tum platform metriklerini dondurur."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute("""
                SELECT * FROM analytics
                WHERE content_id = ?
                ORDER BY date_tracked DESC
            """, (content_id,)).fetchall()
            return [dict(row) for row in rows]

    def get_top_performing(self, limit: int = 10) -> list[dict]:
        """
        En basarili icerikleri dondurur (toplam engagement bazli).

        Returns:
            list[dict]: En yuksek engagement'a sahip icerikler
        """
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute("""
                SELECT
                    a.content_id,
                    c.project_name,
                    c.language,
                    SUM(a.views) as total_views,
                    SUM(a.likes) as total_likes,
                    SUM(a.comments) as total_comments,
                    SUM(a.shares) as total_shares,
                    SUM(a.views + a.likes * 10 + a.comments * 20 + a.shares * 30) as engagement_score
                FROM analytics a
                JOIN contents c ON a.content_id = c.id
                GROUP BY a.content_id
                ORDER BY engagement_score DESC
                LIMIT ?
            """, (limit,)).fetchall()
            return [dict(row) for row in rows]

    def get_platform_summary(self) -> dict:
        """
        Platform bazli toplam metrikleri dondurur.

        Returns:
            dict: {platform: {views, likes, comments, shares, count}}
        """
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute("""
                SELECT
                    platform,
                    COUNT(DISTINCT content_id) as content_count,
                    SUM(views) as total_views,
                    SUM(likes) as total_likes,
                    SUM(comments) as total_comments,
                    SUM(shares) as total_shares
                FROM analytics
                GROUP BY platform
            """).fetchall()

            return {
                row["platform"]: {
                    "content_count": row["content_count"],
                    "total_views": row["total_views"],
                    "total_likes": row["total_likes"],
                    "total_comments": row["total_comments"],
                    "total_shares": row["total_shares"],
                }
                for row in rows
            }

    # ==========================================
    # Geri Bildirim Dongusu
    # ==========================================
    def generate_feedback_report(self) -> dict:
        """
        brain.py icin geri bildirim raporu uretir.

        Basarili iceriklerin ortak ozelliklerini analiz eder
        ve gelecek icerik uretiminde kullanilacak oneriler sunar.

        Returns:
            dict: {
                "top_content": list,
                "avg_engagement": dict,
                "recommendations": list[str],
            }
        """
        top = self.get_top_performing(5)
        summary = self.get_platform_summary()

        # Basit oneriler (ileride LLM ile zenginlestirilebilir)
        recommendations = []

        if top:
            avg_views = sum(c.get("total_views", 0) for c in top) / len(top)
            avg_likes = sum(c.get("total_likes", 0) for c in top) / len(top)

            if avg_views > 1000:
                recommendations.append(
                    "Yuksek goruntulenme yakalayan icerikler mevcut. "
                    "Benzer formati tekrar edin."
                )
            if avg_likes / max(avg_views, 1) > 0.05:
                recommendations.append(
                    "Begeni orani yuksek (%5+). "
                    "Icerik kalitesi iyi, bu tarzi koruyun."
                )

            # Dil analizi
            tr_count = sum(1 for c in top if c.get("language") == "tr")
            en_count = sum(1 for c in top if c.get("language") == "en")
            if tr_count > en_count:
                recommendations.append("Turkce icerikler daha iyi performans gosteriyor.")
            elif en_count > tr_count:
                recommendations.append("Ingilizce icerikler daha iyi performans gosteriyor.")

        if not recommendations:
            recommendations.append(
                "Henuz yeterli veri yok. Daha fazla icerik uretip "
                "yayin yaparak analiz verisi biriktirin."
            )

        return {
            "top_content": top,
            "platform_summary": summary,
            "recommendations": recommendations,
            "generated_at": datetime.now().isoformat(),
        }
