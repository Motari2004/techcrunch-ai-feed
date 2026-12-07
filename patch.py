"""
patch.py — Make feed_logic.py Vercel-safe (no writes to read-only FS).

Usage:
    python patch.py
"""

import os

ROOT = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(ROOT, "feed_logic.py")

with open(PATH, encoding="utf-8") as f:
    src = f.read()

# 1. Replace the hard makedirs with a safe version
OLD_DIRS = '''CACHE_DIR = os.path.join(os.path.expanduser("~"), ".cache", "aifeed")
IMG_CACHE_DIR = os.path.join(CACHE_DIR, "images")
OG_CACHE_FILE = os.path.join(CACHE_DIR, "og_cache.json")
os.makedirs(IMG_CACHE_DIR, exist_ok=True)
'''

NEW_DIRS = '''CACHE_DIR = os.path.join(os.path.expanduser("~"), ".cache", "aifeed")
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
'''

if OLD_DIRS not in src:
    print("! could not find the makedirs block — file may have changed")
else:
    src = src.replace(OLD_DIRS, NEW_DIRS, 1)
    print("patched cache directory setup")

# 2. Make _load_og_cache tolerate missing file
OLD_LOAD = '''def _load_og_cache():
    if os.path.exists(OG_CACHE_FILE):
'''

NEW_LOAD = '''def _load_og_cache():
    if not OG_CACHE_FILE:
        return {}
    if os.path.exists(OG_CACHE_FILE):
'''

if OLD_LOAD in src:
    src = src.replace(OLD_LOAD, NEW_LOAD, 1)
    print("patched _load_og_cache")

# 3. Make _save_og_cache tolerate disabled cache
OLD_SAVE = '''def _save_og_cache():
    try:
        with open(OG_CACHE_FILE, "w") as f:
            json.dump(OG_CACHE, f, indent=2)
    except Exception:
        pass
'''

NEW_SAVE = '''def _save_og_cache():
    if not OG_CACHE_FILE:
        return
    try:
        with open(OG_CACHE_FILE, "w") as f:
            json.dump(OG_CACHE, f, indent=2)
    except Exception:
        pass
'''

if OLD_SAVE in src:
    src = src.replace(OLD_SAVE, NEW_SAVE, 1)
    print("patched _save_og_cache")

# 4. Make _image_cache_path return "" when cache is disabled
OLD_PATH = '''def _image_cache_path(url):
    h = hashlib.sha256(url.encode()).hexdigest()
    return os.path.join(IMG_CACHE_DIR, h + ".img")
'''

NEW_PATH = '''def _image_cache_path(url):
    if not IMG_CACHE_DIR:
        return ""
    h = hashlib.sha256(url.encode()).hexdigest()
    return os.path.join(IMG_CACHE_DIR, h + ".img")
'''

if OLD_PATH in src:
    src = src.replace(OLD_PATH, NEW_PATH, 1)
    print("patched _image_cache_path")

# 5. In get_image_bytes, skip file read/write if path is ""
OLD_GET = '''    path = _image_cache_path(url)
    if os.path.exists(path):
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
        with open(path, "wb") as f:
            f.write(data)
        return data, ctype
    except Exception:
        return None, None
'''

NEW_GET = '''    path = _image_cache_path(url)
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
'''

if OLD_GET in src:
    src = src.replace(OLD_GET, NEW_GET, 1)
    print("patched get_image_bytes")

with open(PATH, "w", encoding="utf-8") as f:
    f.write(src)

print("\n✅ feed_logic.py is now Vercel-safe.")
print("Commit, push, and redeploy:")
print("  git add feed_logic.py")
print("  git commit -m 'Make cache FS-safe for Vercel'")
print("  git push")