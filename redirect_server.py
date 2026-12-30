import os
import sqlite3
import time
from collections import defaultdict
from flask import Flask, redirect, request, abort

app = Flask(__name__)

DB_PATH = os.environ.get("DB_PATH", "links.db")

# Rate-limiting settings: 1 IP se 60 sec mein max 10 requests
RATE_LIMIT_WINDOW = 60
RATE_LIMIT_MAX = 10
ip_requests = defaultdict(list)


def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS links (
            id TEXT PRIMARY KEY,
            original_url TEXT NOT NULL,
            created_at INTEGER NOT NULL,
            expires_at INTEGER NOT NULL,
            clicks INTEGER NOT NULL DEFAULT 0,
            max_clicks INTEGER NOT NULL
        )
    """)
    conn.commit()
    conn.close()


def is_rate_limited(ip: str) -> bool:
    now = time.time()
    # Purane timestamps hata do
    ip_requests[ip] = [t for t in ip_requests[ip] if now - t < RATE_LIMIT_WINDOW]
    if len(ip_requests[ip]) >= RATE_LIMIT_MAX:
        return True
    ip_requests[ip].append(now)
    return False


@app.route("/")
def health():
    return "OK", 200


@app.route("/r/<link_id>")
def redirect_link(link_id):
    client_ip = request.headers.get("X-Forwarded-For", request.remote_addr or "unknown").split(",")[0].strip()

    if is_rate_limited(client_ip):
        return "Too many requests. Thodi der baad try karo.", 429

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        "SELECT original_url, expires_at, clicks, max_clicks FROM links WHERE id = ?",
        (link_id,),
    )
    row = c.fetchone()

    if not row:
        conn.close()
        abort(404, description="Link nahi mila.")

    original_url, expires_at, clicks, max_clicks = row
    now = int(time.time())

    if now > expires_at:
        conn.close()
        return "Ye link expire ho chuka hai.", 410

    if clicks >= max_clicks:
        conn.close()
        return "Is link ki click limit poori ho chuki hai.", 410

    c.execute("UPDATE links SET clicks = clicks + 1 WHERE id = ?", (link_id,))
    conn.commit()
    conn.close()

    # Seedha HTTP 302 redirect (bina JS/meta-refresh ke)
    return redirect(original_url, code=302)


init_db()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
