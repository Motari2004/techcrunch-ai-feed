import os
import re
import json
import hashlib
from urllib.parse import quote

import feedparser
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

RSS_URL = "https://techcrunch.com/category/artificial-intelligence/feed/"
RSS_PROXY = "https://api.rss2json.com/v1/api.json?rss_url={}"

CACHE_DIR = os.path.join(os.path.expanduser("~"), ".cache", "aifeed")
IMG_CACHE_DIR = os.path.join(CACHE_DIR, "images")
OG_CACHE_FILE = os.path.join(CACHE_DIR, "og_cache.json")

# Vercel's filesystem is read-only. Fall back to /tmp, and if even that fails,
# disable caching entirely so the app still runs.
try:
    os.makedirs(IMG_CACHE_DIR, exist_ok=True)
    CACHE_ENABLED = True
except OSError:
    try:
        CACHE_DIR = "/tmp/aifeed"
        IMG_CACHE_DIR = os.path.join(CACHE_DIR, "images")
        OG_CACHE_FILE = os.path.join(CACHE_DIR, "og_cache.json")
        os.makedirs(IMG_CACHE_DIR, exist_ok=True)
        CACHE_ENABLED = True
    except OSError:
        CACHE_ENABLED = False
        IMG_CACHE_DIR = ""
        OG_CACHE_FILE = ""

UA = {"User-Agent": "Mozilla/5.0 (compatible; AIFeedReader/1.0)"}

# Shared session with retries so transient RemoteDisconnected doesn't kill refresh
_session = requests.Session()
_session.headers.update(UA)
_retry = Retry(
    total=3,
    backoff_factor=0.5,
    status_forcelist=[429, 500, 502, 503, 504],
    allowed_methods=["GET", "POST"],
)
_session.mount("https://", HTTPAdapter(max_retries=_retry))
_session.mount("http://", HTTPAdapter(max_retries=_retry))

OG_RE = re.compile(
    r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']',
    re.IGNORECASE,
)
TW_RE = re.compile(
    r'<meta[^>]+name=["\']twitter:image["\'][^>]+content=["\']([^"\']+)["\']',
    re.IGNORECASE,
)
WP_IMG_RE = re.compile(
    r'<img[^>]+class=["\'][^"\']*wp-post-image[^"\']*["\'][^>]+src=["\']([^"\']+)["\']'
    r'|<img[^>]+src=["\']([^"\']+)["\'][^>]+class=["\'][^"\']*wp-post-image',
    re.IGNORECASE,
)
BODY_IMG_RE = re.compile(r'<img[^>]+src=["\']([^"\']+)["\']', re.IGNORECASE)


def _load_og_cache():
    if not OG_CACHE_FILE:
        return {}
    if os.path.exists(OG_CACHE_FILE):
        try:
            with open(OG_CACHE_FILE) as f:
                return json.load(f)
        except Exception:
            pass
    return {}


OG_CACHE = _load_og_cache()


def _save_og_cache():
    if not OG_CACHE_FILE:
        return
    try:
        with open(OG_CACHE_FILE, "w") as f:
            json.dump(OG_CACHE, f, indent=2)
    except Exception:
        pass


def strip_html(text):
    return re.sub(r"<[^>]+>", "", text or "").strip()


def sized_url(url, width):
    if not url:
        return url
    if "techcrunch.com/wp-content/uploads/" in url:
        base = url.split("?")[0]
        return f"{base}?w={width}"
    return url


def extract_image_from_feed_entry(entry):
    def get(k):
        return entry.get(k)

    for key in ("media_content", "media_thumbnail"):
        for m in get(key) or []:
            if isinstance(m, dict) and m.get("url"):
                return m["url"]

    for enc in get("enclosures") or []:
        href = enc.get("href") if isinstance(enc, dict) else None
        etype = enc.get("type", "") if isinstance(enc, dict) else ""
        if href and (
            "image" in etype
            or href.lower().endswith((".jpg", ".jpeg", ".png", ".webp"))
        ):
            return href

    for key in ("thumbnail", "thumbnail_url", "image"):
        v = get(key)
        if isinstance(v, str) and v:
            return v

    for key in ("summary", "description", "content"):
        raw = get(key)
        if isinstance(raw, list) and raw:
            raw = raw[0].get("value") if isinstance(raw[0], dict) else str(raw[0])
        if isinstance(raw, str):
            m = BODY_IMG_RE.search(raw)
            if m:
                return m.group(1)
    return ""


def fetch_og_image(article_url):
    if not article_url:
        return ""
    if article_url in OG_CACHE:
        return OG_CACHE[article_url]

    url = ""
    try:
        resp = _session.get(article_url, timeout=15)
        resp.raise_for_status()
        html = resp.text
        m = OG_RE.search(html) or TW_RE.search(html)
        if m:
            url = m.group(1).strip()
        else:
            m = WP_IMG_RE.search(html)
            if m:
                url = (m.group(1) or m.group(2) or "").strip()
            else:
                m = BODY_IMG_RE.search(html)
                if m:
                    url = m.group(1).strip()
    except Exception:
        url = ""

    OG_CACHE[article_url] = url
    _save_og_cache()
    return url


def _articles_from_feedparser_entries(entries):
    articles = []
    for e in entries:
        articles.append(
            {
                "id": hashlib.sha256(
                    (e.get("link") or e.get("title") or "").encode()
                ).hexdigest()[:12],
                "title": strip_html(e.get("title")),
                "link": e.get("link") or "",
                "summary": strip_html(e.get("summary") or e.get("description") or ""),
                "published": e.get("published") or e.get("pubDate") or "",
                "image": extract_image_from_feed_entry(e),
            }
        )
    return articles


def _articles_from_json_items(items):
    articles = []
    for e in items:
        articles.append(
            {
                "id": hashlib.sha256(
                    (e.get("link") or e.get("title") or "").encode()
                ).hexdigest()[:12],
                "title": strip_html(e.get("title")),
                "link": e.get("link") or e.get("url") or "",
                "summary": strip_html(e.get("description") or e.get("summary") or ""),
                "published": e.get("pubDate") or "",
                "image": extract_image_from_feed_entry(e),
            }
        )
    return articles


def fetch_feed():
    # Fetch with requests (sets UA, retries, follows redirects)
    try:
        resp = _session.get(RSS_URL, timeout=30)
        resp.raise_for_status()
        feed = feedparser.parse(resp.content)
        entries = feed.entries
        if entries:
            return _articles_from_feedparser_entries(entries)
    except Exception as e:
        print("direct feed fetch failed:", e)

    # Fallback: JSON proxy
    resp = _session.get(RSS_PROXY.format(RSS_URL), timeout=30)
    resp.raise_for_status()
    return _articles_from_json_items(resp.json().get("items", []))


def _image_cache_path(url):
    if not IMG_CACHE_DIR:
        return ""
    h = hashlib.sha256(url.encode()).hexdigest()
    return os.path.join(IMG_CACHE_DIR, h + ".img")


def get_image_bytes(url):
    if not url:
        return None, None
    path = _image_cache_path(url)
    if path and os.path.exists(path):
        try:
            with open(path, "rb") as f:
                return f.read(), _guess_mime(url)
        except Exception:
            pass
    try:
        resp = _session.get(url, timeout=20)
        resp.raise_for_status()
        data = resp.content
        ctype = resp.headers.get("Content-Type", _guess_mime(url))
        if path:
            try:
                with open(path, "wb") as f:
                    f.write(data)
            except Exception:
                pass
        return data, ctype
    except Exception:
        return None, None


def _guess_mime(url):
    lower = url.lower()
    if lower.endswith(".png") or ".png?" in lower:
        return "image/png"
    if lower.endswith(".webp") or ".webp?" in lower:
        return "image/webp"
    return "image/jpeg"