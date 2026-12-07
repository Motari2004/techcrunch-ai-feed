"""
patch.py — Fixes Vercel serverless crashes by initializing DB on import.
"""

import os

ROOT = os.path.dirname(os.path.abspath(__file__))
path = os.path.join(ROOT, "app.py")

with open(path, encoding="utf-8") as f:
    src = f.read()

# 1. Force init_db() to run right after app is created
OLD_APP = 'app = Flask(__name__)'
NEW_APP = '''app = Flask(__name__)

# Initialize DB immediately for Vercel
import auto_post
auto_post.init_db()'''

if "auto_post.init_db()" not in src:
    src = src.replace(OLD_APP, NEW_APP, 1)

# 2. Remove the __main__ call to avoid duplicates
OLD_MAIN = '''if __name__ == "__main__":
    import auto_post
    auto_post.init_db() # <--- Ensure table exists when app starts
    threading.Thread(target=_refresh_worker, daemon=True).start()
    app.run(debug=True, port=10000)'''
NEW_MAIN = '''if __name__ == "__main__":
    threading.Thread(target=_refresh_worker, daemon=True).start()
    app.run(debug=True, port=10000)'''

src = src.replace(OLD_MAIN, NEW_MAIN, 1)

with open(path, "w", encoding="utf-8") as f:
    f.write(src)

print("✅ Patched app.py to initialize DB on import.")