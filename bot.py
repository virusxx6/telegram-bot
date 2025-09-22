# bot.py
import sqlite3
from flask import Flask, request
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes

# === CONFIGURATION (SIRF YE EDIT KARNA HAI) ===
BOT_TOKEN = "8377968486:AAHhPC7plNnvsGaAmbXfuZCQ5LuszA3RtFM"
ADMIN_ID = 7716876291

# === DATABASE SETUP ===
DB_NAME = "database.db"

def init_db():
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("""
    CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY,
        balance INTEGER DEFAULT 0,
        referred_by INTEGER
    )
    """)
    c.execute("""
    CREATE TABLE IF NOT EXISTS payouts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        amount INTEGER,
        wallet TEXT,
        status TEXT DEFAULT 'pending'
    )
    """)
    conn.commit()
    conn.close()

def add_user(user_id, referred_by=None):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE user_id=?", (user_id,))
    user = c.fetchone()
    if not user:
        c.execute("INSERT INTO users (user_id, referred_by) VALUES (?,?)", (user_id, referred_by))
        if referred_by:
            c.execute("UPDATE users SET balance = balance + 10 WHERE user_id=?", (referred_by,))
    conn.commit()
    conn.close()

def get_balance(user_id):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("SELECT balance FROM users WHERE user_id=?", (user_id,))
    result = c.fetchone()
    conn.close()
    return result[0] if result else 0

def set_balance(user_id, amount):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("UPDATE users SET balance=? WHERE user_id=?", (amount, user_id))
    conn.commit()
    conn.close()

def add_balance(user_id, amount):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("UPDATE users SET balance=balance+? WHERE user_id=?", (amount, user_id))
    conn.commit()
    conn.close()

def get_all_users():
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("SELECT user_id FROM users")
    users = [row[0] for row in c.fetchall()]
    conn.close()
    return users

def create_payout(user_id, amount, wallet):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("INSERT INTO payouts (user_id, amount, wallet) VALUES (?,?,?)", (user_id, amount, wallet))
    conn.commit()
    conn.close()

def get_pending_payouts():
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("SELECT * FROM payouts WHERE status='pending'")
    payouts = c.fetchall()
    conn.close()
    return payouts

def mark_payout_paid(payout_id):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("UPDATE payouts SET status='paid' WHERE id=?", (payout_id,))
    conn.commit()
    conn.close()

# === TELEGRAM BOT SETUP ===
app = Flask(__name__)
application = Application.builder().token(BOT_TOKEN).build()

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    args = context.args

    referred_by = None
    if args:
        try:
            referred_by = int(args[0])
            if referred_by == user_id:
                referred_by = None
        except:
            pass

    add_user(user_id, referred_by)

    keyboard = [
        [InlineKeyboardButton("💰 Earn", callback_data="earn")],
        [InlineKeyboardButton("👤 Profile", callback_data="profile")],
        [InlineKeyboardButton("💸 Withdraw", callback_data="withdraw")]
    ]

    await update.message.reply_text(
        "👋 Welcome! Earn ⭐ by inviting friends.\nEach referral = +2⭐",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user_id = query.from_user.id
    await query.answer()

    if query.data == "earn":
        ref_link = f"https://t.me/{context.bot.username}?start={user_id}"
        await query.edit_message_text(f"💰 *Invite & Earn!*\nShare this link:\n{ref_link}\nEach friend = +2⭐", parse_mode="Markdown")

    elif query.data == "profile":
        balance = get_balance(user_id)
        await query.edit_message_text(f"👤 *Your Profile*\n⭐ Balance: {balance}", parse_mode="Markdown")

    elif query.data == "withdraw":
        balance = get_balance(user_id)
        if balance <15:
            await query.edit_message_text(f"❌ Minimum 15⭐ needed to withdraw.\nCurrent: {balance}")
        else:
            await query.edit_message_text("💸 Send your TON/USDT wallet address (just type it here).")
            context.user_data["awaiting_wallet"] = True

async def handle_wallet(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if context.user_data.get("awaiting_wallet"):
        wallet = update.message.text
        amount = get_balance(user_id)
        create_payout(user_id, amount, wallet)
        set_balance(user_id, 0)
        context.user_data["awaiting_wallet"] = False
        await update.message.reply_text("✅ Withdrawal request sent. You will receive payment soon.")
        await context.bot.send_message(ADMIN_ID, f"💸 New payout request:\nUser: {user_id}\nAmount: {amount}\nWallet: {wallet}")

# === ADMIN COMMANDS ===
async def broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return await update.message.reply_text("⛔ Not authorized.")
    if not context.args:
        return await update.message.reply_text("Usage: /broadcast <message>")
    msg = " ".join(context.args)
    users = get_all_users()
    count = 0
    for uid in users:
        try:
            await context.bot.send_message(uid, msg)
            count += 1
        except:
            pass
    await update.message.reply_text(f"✅ Broadcast sent to {count} users.")

async def payouts(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return await update.message.reply_text("⛔ Not authorized.")
    data = get_pending_payouts()
    if not data:
        return await update.message.reply_text("✅ No pending payouts.")
    text = "💸 Pending Payouts:\n"
    for p in data:
        text += f"ID: {p[0]} | User: {p[1]} | Amount: {p[2]} | Wallet: {p[3]}\n"
    await update.message.reply_text(text)

async def markpaid(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return await update.message.reply_text("⛔ Not authorized.")
    if not context.args:
        return await update.message.reply_text("Usage: /markpaid <payout_id>")
    try:
        payout_id = int(context.args[0])
        mark_payout_paid(payout_id)
        await update.message.reply_text(f"✅ Payout {payout_id} marked as paid.")
    except:
        await update.message.reply_text("Invalid ID.")

# === REGISTER HANDLERS ===
application.add_handler(CommandHandler("start", start))
application.add_handler(CallbackQueryHandler(button_handler))
application.add_handler(CommandHandler("broadcast", broadcast))
application.add_handler(CommandHandler("payouts", payouts))
application.add_handler(CommandHandler("markpaid", markpaid))
application.add_handler(CommandHandler("setbalance", lambda u, c: set_balance(int(c.args[0]), int(c.args[1])) if u.effective_user.id==ADMIN_ID else None))
application.add_handler(CommandHandler("addbalance", lambda u, c: add_balance(int(c.args[0]), int(c.args[1])) if u.effective_user.id==ADMIN_ID else None))
application.add_handler(CommandHandler("help", lambda u, c: u.message.reply_text("Commands:\n/start\n/payouts (admin)\n/markpaid <id> (admin)\n/broadcast <msg> (admin)")))
application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.pop("awaiting_wallet", None)))

application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))
application.add_handler(CommandHandler("help", lambda u, c: u.message.reply_text("Type /start to use the bot.")))
application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))
application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))

application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))
application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))

application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))
application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))

application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))

application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))
application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))

application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))

application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))

application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))
application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))

application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))

application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))

application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))
application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))

application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))
application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))

application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))
application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))
application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))
application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))

application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))
application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))

application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))
application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))

application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))

application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))

application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))

application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))

application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))
application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))

application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))
application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))

application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))
application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))

application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))
application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))

application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))

application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))
application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))

application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))

application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))
application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))

application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))

application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))

application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))

application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))

application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))
application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))

application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))

application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))

application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))

application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))

application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))

application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))

application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))

application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))

application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))

application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))


application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))

application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))


application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))

application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))

application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))
application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))

application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))

application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))

application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))


application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))

application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))

application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))

application.add_handler(CommandHandler("cancel", lambda u, c: c.user_data.clear()))


@app.route(f"/{BOT_TOKEN}", methods=["POST"])
def webhook():
    update = Update.de_json(request.get_json(force=True), application.bot)
    application.update_queue.put_nowait(update)
    return "OK"

@app.route("/")
def home():
    return "Bot is running!"

if __name__ == "__main__":
    init_db()
    application.run_polling()

import json
import os
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes

# === CONFIG ===
BOT_TOKEN = "8377968486:AAHhPC7plNnvsGaAmbXfuZCQ5LuszA3RtFM" 
ADMIN_ID = 7716876291

# === DATA STORAGE ===
DATA_FILE = "data.json"

def load_data():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r") as f:
            return json.load(f)
    return {"users": {}, "balances": {}}

def save_data():
    with open(DATA_FILE, "w") as f:
        json.dump(data, f)

data = load_data()

# === COMMAND HANDLERS ===
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    user_id = str(user.id)
    args = context.args

    if user_id not in data["users"]:
        data["users"][user_id] = {"referrer": None}
        data["balances"][user_id] = 0

        # Referral system
        if args:
            referrer_id = args[0]
            if referrer_id != user_id:
                data["users"][user_id]["referrer"] = referrer_id
                if referrer_id not in data["balances"]:
                    data["balances"][referrer_id] = 0
                data["balances"][referrer_id] += 10  # reward points per referral
        save_data()

    referral_link = f"https://t.me/{context.bot.username}?start={user_id}"
    text = (
        f"👋 Hello {user.first_name}!\n\n"
        f"💰 Your Balance: {data['balances'][user_id]}\n"
        f"🔗 Your Referral Link:\n{referral_link}\n\n"
        "Invite friends and earn 2⭐ points each!"
    )
    await update.message.reply_text(text)

async def balance(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    balance = data["balances"].get(user_id, 0)
    await update.message.reply_text(f"💰 Your Current Balance: {balance} points")

async def stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    if user_id != str(ADMIN_ID):
        await update.message.reply_text("❌ You are not authorized.")
        return

    total_users = len(data["users"])
    total_points = sum(data["balances"].values())
    await update.message.reply_text(
        f"📊 Total Users: {total_users}\n💰 Total Points Distributed: {total_points}"
    )

async def add_balance(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    if user_id != str(ADMIN_ID):
        await update.message.reply_text("❌ You are not authorized.")
        return

    try:
        target_id = context.args[0]
        amount = int(context.args[1])
        if target_id not in data["balances"]:
            data["balances"][target_id] = 0
        data["balances"][target_id] += amount
        save_data()
        await update.message.reply_text(f"✅ Added {amount} points to {target_id}")
    except:
        await update.message.reply_text("❗ Usage: /addbalance <user_id> <amount>")

# === MAIN ===
app = ApplicationBuilder().token(BOT_TOKEN).build()
app.add_handler(CommandHandler("start", start))
app.add_handler(CommandHandler("balance", balance))
app.add_handler(CommandHandler("stats", stats))
app.add_handler(CommandHandler("addbalance", add_balance))

if __name__ == "__main__":
    app.run_polling()
