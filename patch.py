"""
patch.py — Adds the /api/cron route to app.py for Vercel deployment.
"""

import os

ROOT = os.path.dirname(os.path.abspath(__file__))

ANCHOR = '''@app.route("/api/trigger-auto", methods=["POST"])'''

CRON_ROUTE = '''@app.route("/api/cron")
def run_cron():
    """Endpoint for external cron jobs (e.g., cron-job.org) to trigger auto-post."""
    try:
        ok, message = auto_post.check_and_post()
        return jsonify({"ok": ok, "message": message})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500

'''

def main():
    path = os.path.join(ROOT, "app.py")
    with open(path, encoding="utf-8") as f:
        src = f.read()

    if "def run_cron():" in src:
        print("Cron route already exists!")
        return

    if ANCHOR in src:
        src = src.replace(ANCHOR, CRON_ROUTE + ANCHOR, 1)
        with open(path, "w", encoding="utf-8") as f:
            f.write(src)
        print("✅ Added /api/cron route successfully.")
    else:
        print("❌ Could not find the anchor text to insert the cron route.")

if __name__ == "__main__":
    main()