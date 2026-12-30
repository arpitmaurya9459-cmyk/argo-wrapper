import os
import sqlite3
import secrets
import string
import time
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes

BOT_TOKEN = os.environ.get("BOT_TOKEN")
YOUR_DOMAIN = os.environ.get("YOUR_DOMAIN", "").rstrip("/")
DB_PATH = os.environ.get("DB_PATH", "links.db")

# Hardening settings (environment variable se change kar sakte hain)
LINK_EXPIRY_HOURS = int(os.environ.get("LINK_EXPIRY_HOURS", "900000"))
MAX_CLICKS = int(os.environ.get("MAX_CLICKS", "900000"))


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


def generate_id(length=8):
    chars = string.ascii_letters + string.digits
    return "".join(secrets.choice(chars) for _ in range(length))


def save_link(original_url: str) -> str:
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()

    now = int(time.time())
    expires_at = now + (LINK_EXPIRY_HOURS * 3600)

    while True:
        link_id = generate_id(8)
        c.execute("SELECT 1 FROM links WHERE id = ?", (link_id,))
        if not c.fetchone():
            break

    c.execute(
        "INSERT INTO links (id, original_url, created_at, expires_at, clicks, max_clicks) VALUES (?, ?, ?, ?, 0, ?)",
        (link_id, original_url, now, expires_at, MAX_CLICKS),
    )
    conn.commit()
    conn.close()
    return link_id


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Apna Argo link bhejo, main uska secure wrapper link bana dunga."
    )


async def handle_link(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (update.message.text or "").strip()

    if not (text.startswith("http://") or text.startswith("https://")):
        await update.message.reply_text(
            "Valid link bhejo (http:// ya https:// se start hone wala)."
        )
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

    print("Bot start ho gaya hai...")
    app.run_polling()


if __name__ == "__main__":
    main()
