import os
import time
import certifi
from collections import defaultdict
from flask import Flask, redirect, request, abort
from pymongo import MongoClient

app = Flask(__name__)

MONGODB_URI = (os.environ.get("MONGODB_URI") or "").strip().strip('"').strip("'")
MONGO_DB_NAME = (os.environ.get("MONGO_DB_NAME") or "argo_wrapper").strip()

# Rate-limiting settings: 1 IP se 60 sec mein max 10 requests
RATE_LIMIT_WINDOW = 60
RATE_LIMIT_MAX = 10
ip_requests = defaultdict(list)

mongo_client = None
links_col = None


def init_db():
    global mongo_client, links_col
    if not MONGODB_URI:
        raise ValueError("MONGODB_URI environment variable missing hai!")

    mongo_client = MongoClient(
        MONGODB_URI,
        serverSelectionTimeoutMS=10000,
        tls=True,
        tlsCAFile=certifi.where(),
    )
    mongo_client.admin.command("ping")

    db = mongo_client[MONGO_DB_NAME]
    links_col = db["links"]
    links_col.create_index("id", unique=True)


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

    doc = links_col.find_one({"id": link_id})
    if not doc:
        abort(404, description="Link nahi mila.")

    original_url = doc["original_url"]
    expires_at = doc["expires_at"]
    clicks = doc["clicks"]
    max_clicks = doc["max_clicks"]

    now = int(time.time())
    if now > expires_at:
        return "Ye link expire ho chuka hai.", 410
    if clicks >= max_clicks:
        return "Is link ki click limit poori ho chuki hai.", 410

    links_col.update_one({"id": link_id}, {"$inc": {"clicks": 1}})

    # Seedha HTTP 302 redirect (bina JS/meta-refresh ke)
    return redirect(original_url, code=302)


init_db()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
