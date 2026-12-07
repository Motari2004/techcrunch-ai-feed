import threading
import os
import psycopg2
from flask import Flask, render_template, jsonify, Response, request

import feed_logic
import buffer_client
import auto_post

app = Flask(__name__)

_cache = {"articles": [], "loading": False}
_lock = threading.Lock()


def _refresh_worker():
    try:
        articles = feed_logic.fetch_feed()
        for a in articles:
            if not a["image"]:
                a["image"] = feed_logic.fetch_og_image(a["link"])
        with _lock:
            _cache["articles"] = articles
    except Exception as e:
        print("refresh failed:", e)
    finally:
        with _lock:
            _cache["loading"] = False


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/articles")
def api_articles():
    with _lock:
        articles = list(_cache["articles"])
        loading = _cache["loading"]
    out = [
        {
            "id": a["id"],
            "title": a["title"],
            "link": a["link"],
            "summary": a["summary"],
            "published": a["published"],
            "image": feed_logic.sized_url(a["image"], 800) if a["image"] else "",
            "thumb": feed_logic.sized_url(a["image"], 200) if a["image"] else "",
            "post_image": feed_logic.sized_url(a["image"], 1024) if a["image"] else "",
        }
        for a in articles
    ]
    return jsonify({"articles": out, "loading": loading})


@app.route("/api/refresh", methods=["POST"])
def api_refresh():
    with _lock:
        if _cache["loading"]:
            return jsonify({"ok": True, "already": True})
        _cache["loading"] = True
    threading.Thread(target=_refresh_worker, daemon=True).start()
    return jsonify({"ok": True})


@app.route("/api/post", methods=["POST"])
def api_post():
    body = request.get_json(force=True, silent=True) or {}
    article_id = body.get("id")
    with _lock:
        article = next((a for a in _cache["articles"] if a["id"] == article_id), None)
    if not article:
        return jsonify({"ok": False, "error": "Article not found"}), 404

    article_view = {
        **article,
        "post_image": feed_logic.sized_url(article.get("image", ""), 1024)
        if article.get("image")
        else "",
    }
    ok, result = buffer_client.post_article(article_view)
    return jsonify({"ok": ok, "result": result})


@app.route("/api/image")
def api_image():
    url = request.args.get("url", "")
    data, ctype = feed_logic.get_image_bytes(url)
    if not data:
        return Response(status=404)
    return Response(data, mimetype=ctype, headers={"Cache-Control": "public, max-age=86400"})


@app.route("/api/bot-status")
def bot_status():
    try:
        conn = psycopg2.connect(os.environ.get("DATABASE_URL"))
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM posted_articles WHERE posted_at >= CURRENT_DATE")
        posts_today = cur.fetchone()[0]
        
        cur.execute("SELECT link FROM posted_articles ORDER BY posted_at DESC LIMIT 5")
        recent = [row[0] for row in cur.fetchall()]
        
        cur.close()
        conn.close()
        return jsonify({
            "ok": True,
            "posts_today": posts_today,
            "max_posts": auto_post.MAX_POSTS_PER_DAY,
            "recent_links": recent
        })
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


@app.route("/api/cron")
def run_cron():
    """Endpoint for external cron jobs (e.g., cron-job.org) to trigger auto-post."""
    try:
        ok, message = auto_post.check_and_post()
        return jsonify({"ok": ok, "message": message})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500

@app.route("/api/trigger-auto", methods=["POST"])
def trigger_auto():
    try:
        ok, message = auto_post.check_and_post()
        return jsonify({"ok": ok, "message": message})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


if __name__ == "__main__":
    import auto_post
    auto_post.init_db() # <--- Ensure table exists when app starts
    threading.Thread(target=_refresh_worker, daemon=True).start()
    app.run(debug=True, port=10000)
