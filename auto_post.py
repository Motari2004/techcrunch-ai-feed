import os
import time
import psycopg2
import feed_logic
import buffer_client

def init_db():
    """Creates the table if it doesn't exist."""
    try:
        conn = psycopg2.connect(os.environ.get("DATABASE_URL"))
        cur = conn.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS posted_articles (
                link TEXT PRIMARY KEY,
                posted_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
            );
        """)
        conn.commit()
        cur.close()
        conn.close()
    except Exception as e:
        print(f"Database init failed: {e}")

MAX_POSTS_PER_DAY = 7

def get_db_connection():
    return psycopg2.connect(os.environ.get("DATABASE_URL"))

def check_and_post():
    """Runs once. Returns (ok, message)."""
    init_db() # <--- Auto-create table if missing
    
    # 1. Connect to DB FIRST. If this fails, stop immediately.
    try:
        conn = get_db_connection()
        cur = conn.cursor()
    except Exception as e:
        print(f"[AutoPost] ❌ Database connection failed: {e}")
        return False, f"Database error: {e}"

    try:
        # 2. Check how many posts today
        cur.execute("SELECT COUNT(*) FROM posted_articles WHERE posted_at >= CURRENT_DATE")
        posts_today = cur.fetchone()[0]
        
        if posts_today >= MAX_POSTS_PER_DAY:
            return True, f"Daily limit reached ({posts_today}/{MAX_POSTS_PER_DAY})"

        # 3. Fetch feed
        articles = feed_logic.fetch_feed()
        if not articles:
            return True, "No articles found."

        # 4. Find newest unposted article
        article_to_post = None
        for article in articles:
            cur.execute("SELECT 1 FROM posted_articles WHERE link = %s", (article["link"],))
            if not cur.fetchone():
                article_to_post = article
                break
                
        if not article_to_post:
            return True, "No new articles available."

        # 5. Image & Buffer
        if not article_to_post["image"]:
            article_to_post["image"] = feed_logic.fetch_og_image(article_to_post["link"])
        
        article_to_post["post_image"] = feed_logic.sized_url(article_to_post["image"], 1024) if article_to_post["image"] else ""
        
        ok, result = buffer_client.post_article(article_to_post)
        
        # 6. Save to DB
        if ok:
            cur.execute(
                "INSERT INTO posted_articles (link) VALUES (%s) ON CONFLICT (link) DO NOTHING",
                (article_to_post["link"],)
            )
            conn.commit()
            return True, f"Posted: {article_to_post['title']}"
        else:
            return False, f"Buffer failed: {result}"

    except Exception as e:
        return False, f"Unexpected error: {e}"
    
    finally:
        # Always close the connection
        cur.close()
        conn.close()
