import os
import certifi
import secrets
import string
import time
from pymongo import MongoClient
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes

BOT_TOKEN = (os.environ.get("BOT_TOKEN") or "").strip().strip('"').strip("'")
YOUR_DOMAIN = (os.environ.get("YOUR_DOMAIN") or "").strip().strip('"').strip("'").rstrip("/")
MONGODB_URI = (os.environ.get("MONGODB_URI") or "").strip().strip('"').strip("'")
MONGO_DB_NAME = (os.environ.get("MONGO_DB_NAME") or "argo_wrapper").strip()

# Hardening settings (environment variable se change kar sakte hain)
LINK_EXPIRY_HOURS = int(os.environ.get("LINK_EXPIRY_HOURS", "900000"))
MAX_CLICKS = int(os.environ.get("MAX_CLICKS", "900000"))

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


def generate_id(length=8):
    chars = string.ascii_letters + string.digits
    return "".join(secrets.choice(chars) for _ in range(length))


def save_link(original_url: str) -> str:
    now = int(time.time())
    expires_at = now + (LINK_EXPIRY_HOURS * 3600)
    while True:
        link_id = generate_id(8)
        if not links_col.find_one({"id": link_id}, {"_id": 1}):
            break

    links_col.insert_one(
        {
            "id": link_id,
            "original_url": original_url,
            "created_at": now,
            "expires_at": expires_at,
            "clicks": 0,
            "max_clicks": MAX_CLICKS,
        }
    )
    return link_id


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Apna Argo link bhejo, main uska secure wrapper link bana dunga.")


async def handle_link(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (update.message.text or "").strip()
    if not (text.startswith("http://") or text.startswith("https://")):
        await update.message.reply_text("Valid link bhejo (http:// ya https:// se start hone wala).")
        return

    if not YOUR_DOMAIN:
        await update.message.reply_text("Error: YOUR_DOMAIN set nahi hai.")
        return

    link_id = save_link(text)
    base = YOUR_DOMAIN if YOUR_DOMAIN.startswith("http") else f"https://{YOUR_DOMAIN}"
    wrapper_url = f"{base}/r/{link_id}"
    await update.message.reply_text(
        f"Wrapper link ready hai:\n{wrapper_url}\n\n"
        f"Validity: {LINK_EXPIRY_HOURS} ghante | Max clicks: {MAX_CLICKS}"
    )


def main():
    if not BOT_TOKEN:
        raise ValueError("BOT_TOKEN environment variable missing hai!")

    init_db()

    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_link))

    print("Bot start ho gaya hai...", flush=True)
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
