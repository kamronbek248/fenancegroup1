"""
Finance Guru (Moliya Yordamchisi) - Telegram Bot
Kerakli kutubxonalar:
    pip install python-telegram-bot matplotlib requests

Ishlatish:
    1. @BotFather orqali bot yarating va token oling
    2. BOT_TOKEN o'zgaruvchisiga tokeningizni kiriting
    3. python finance_guru_bot.py
"""

import os
import io
import json
import logging
import datetime
import requests
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from collections import defaultdict
from telegram import (
    Update,
    ReplyKeyboardMarkup,
    KeyboardButton,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
)
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ConversationHandler,
    ContextTypes,
    filters,
)

# ─────────────────────────────────────────────
# SOZLAMALAR
# ─────────────────────────────────────────────
BOT_TOKEN = "8454291414:AAF6gIsUvQirHYbRg0UJaWlV1qTcIi8PtAs"   

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)

# ─────────────────────────────────────────────
# HOLAT KONSTANTALARI (ConversationHandler uchun)
# ─────────────────────────────────────────────
(
    MAIN_MENU,
    ADD_CATEGORY,
    ADD_AMOUNT,
    ADD_CURRENCY,
    SET_LIMIT,
    DEBT_NAME,
    DEBT_AMOUNT,
    DEBT_CURRENCY,
    DEBT_TYPE,
) = range(9)

# ─────────────────────────────────────────────
# FOYDALANUVCHI MA'LUMOTLARI (xotira ichida)
# Haqiqiy loyihada SQLite yoki PostgreSQL ishlatiladi
# ─────────────────────────────────────────────
# user_data[user_id] = {
#   "expenses": [{"category": ..., "amount": ..., "currency": ..., "date": ...}],
#   "monthly_limit": float | None,
#   "debts": [{"name": ..., "amount": ..., "currency": ..., "type": "berish"|"olish"}],
# }
user_data: dict[int, dict] = defaultdict(
    lambda: {"expenses": [], "monthly_limit": None, "debts": []}
)

CATEGORIES = ["🍔 Ovqat", "🚌 Transport", "🏠 Ijara", "💊 Sog'liq",
              "🎮 Ko'ngil ochar", "👗 Kiyim", "📚 Ta'lim", "🔧 Boshqa"]

# ─────────────────────────────────────────────
# YORDAMCHI FUNKSIYALAR
# ─────────────────────────────────────────────

def get_usd_to_uzs() -> float:
    """USD → UZS kursini CBU API dan oladi."""
    try:
        r = requests.get(
            "https://cbu.uz/uz/arkhiv-kursov-valyut/json/USD/",
            timeout=5,
        )
        data = r.json()
        return float(data[0]["Rate"])
    except Exception:
        return 12900.0  # fallback

def convert_to_uzs(amount: float, currency: str) -> float:
    if currency == "UZS":
        return amount
    rate = get_usd_to_uzs()
    return amount * rate

def current_month_expenses(uid: int) -> list:
    now = datetime.datetime.now()
    return [
        e for e in user_data[uid]["expenses"]
        if e["date"].month == now.month and e["date"].year == now.year
    ]

def total_spent_uzs(uid: int) -> float:
    return sum(convert_to_uzs(e["amount"], e["currency"])
               for e in current_month_expenses(uid))

def check_limit(uid: int, context) -> str | None:
    limit = user_data[uid]["monthly_limit"]
    if limit is None:
        return None
    spent = total_spent_uzs(uid)
    if spent >= limit:
        return (
            f"⛔ <b>STOP!</b> Siz oylik limitingizdan ({limit:,.0f} UZS) "
            f"oshib ketdingiz!\nJami sarflangan: <b>{spent:,.0f} UZS</b>"
        )
    elif spent >= limit * 0.8:
        return (
            f"⚠️ Diqqat! Limitingizning 80% dan oshib ketdingiz.\n"
            f"Sarflangan: <b>{spent:,.0f} / {limit:,.0f} UZS</b>"
        )
    return None

# ─────────────────────────────────────────────
# ASOSIY MENYU
# ─────────────────────────────────────────────

def main_menu_keyboard():
    return ReplyKeyboardMarkup(
        [
            ["➕ Xarajat qo'shish", "📊 Grafik hisobot"],
            ["💸 Oylik limit", "📋 Oylik xulosa"],
            ["💳 Qarz daftari", "💱 Valyuta kursi"],
            ["ℹ️ Yordam"],
        ],
        resize_keyboard=True,
    )

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_html(
        "👋 Salom! Men <b>Finance Guru</b> — moliyaviy yordamchingizman.\n\n"
        "Quyidagi bo'limlardan birini tanlang:",
        reply_markup=main_menu_keyboard(),
    )
    return MAIN_MENU

# ─────────────────────────────────────────────
# XARAJAT QO'SHISH
# ─────────────────────────────────────────────

async def add_expense_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    kb = ReplyKeyboardMarkup(
        [[c] for c in CATEGORIES] + [["🔙 Orqaga"]],
        resize_keyboard=True,
    )
    await update.message.reply_text("Kategoriyani tanlang:", reply_markup=kb)
    return ADD_CATEGORY

async def add_expense_category(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    if text == "🔙 Orqaga":
        await update.message.reply_text("Asosiy menyu:", reply_markup=main_menu_keyboard())
        return MAIN_MENU
    context.user_data["exp_category"] = text
    await update.message.reply_text(
        f"Kategoriya: <b>{text}</b>\nMiqdorni kiriting (masalan: 50000):",
        parse_mode="HTML",
        reply_markup=ReplyKeyboardMarkup([["🔙 Orqaga"]], resize_keyboard=True),
    )
    return ADD_AMOUNT

async def add_expense_amount(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    if text == "🔙 Orqaga":
        return await add_expense_start(update, context)
    try:
        amount = float(text.replace(",", "").replace(" ", ""))
        context.user_data["exp_amount"] = amount
    except ValueError:
        await update.message.reply_text("❌ Iltimos, faqat raqam kiriting.")
        return ADD_AMOUNT

    kb = ReplyKeyboardMarkup([["UZS", "USD"], ["🔙 Orqaga"]], resize_keyboard=True)
    await update.message.reply_text("Valyutani tanlang:", reply_markup=kb)
    return ADD_CURRENCY

async def add_expense_currency(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    if text == "🔙 Orqaga":
        return await add_expense_category(update, context)
    if text not in ("UZS", "USD"):
        await update.message.reply_text("UZS yoki USD ni tanlang.")
        return ADD_CURRENCY

    uid = update.effective_user.id
    cat = context.user_data["exp_category"]
    amt = context.user_data["exp_amount"]

    user_data[uid]["expenses"].append({
        "category": cat,
        "amount": amt,
        "currency": text,
        "date": datetime.datetime.now(),
    })

    reply = f"✅ Xarajat saqlandi!\n📂 {cat} — <b>{amt:,.0f} {text}</b>"

    warning = check_limit(uid, context)
    if warning:
        reply += "\n\n" + warning

    await update.message.reply_html(reply, reply_markup=main_menu_keyboard())
    return MAIN_MENU

# ─────────────────────────────────────────────
# GRAFIK HISOBOT
# ─────────────────────────────────────────────

async def show_chart(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    expenses = current_month_expenses(uid)
    if not expenses:
        await update.message.reply_text(
            "📭 Bu oy hali xarajat kiritilmagan.", reply_markup=main_menu_keyboard()
        )
        return MAIN_MENU

    totals: dict[str, float] = defaultdict(float)
    for e in expenses:
        totals[e["category"]] += convert_to_uzs(e["amount"], e["currency"])

    labels = list(totals.keys())
    values = list(totals.values())
    colors = plt.cm.Set3.colors[:len(labels)]

    fig, ax = plt.subplots(figsize=(7, 7))
    wedges, texts, autotexts = ax.pie(
        values,
        labels=labels,
        autopct="%1.1f%%",
        colors=colors,
        startangle=140,
        pctdistance=0.82,
    )
    for t in autotexts:
        t.set_fontsize(9)
    ax.set_title(
        f"📊 {datetime.datetime.now().strftime('%B %Y')} — Oylik xarajatlar",
        fontsize=13,
        pad=15,
    )
    total = sum(values)
    ax.text(
        0, -1.35,
        f"Jami: {total:,.0f} UZS",
        ha="center",
        fontsize=11,
        color="#333333",
    )

    buf = io.BytesIO()
    plt.savefig(buf, format="png", bbox_inches="tight", dpi=130)
    buf.seek(0)
    plt.close(fig)

    await update.message.reply_photo(
        photo=buf,
        caption=f"📊 <b>Oylik xarajatlar grafigi</b>\nJami: <b>{total:,.0f} UZS</b>",
        parse_mode="HTML",
        reply_markup=main_menu_keyboard(),
    )
    return MAIN_MENU

# ─────────────────────────────────────────────
# OYLIK LIMIT
# ─────────────────────────────────────────────

async def set_limit_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    cur = user_data[uid]["monthly_limit"]
    text = f"Joriy limit: <b>{cur:,.0f} UZS</b>\n" if cur else "Hozircha limit yo'q.\n"
    await update.message.reply_html(
        text + "Yangi oylik limitni kiriting (UZS):",
        reply_markup=ReplyKeyboardMarkup([["🔙 Orqaga"]], resize_keyboard=True),
    )
    return SET_LIMIT

async def set_limit_save(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    if text == "🔙 Orqaga":
        await update.message.reply_text("Asosiy menyu:", reply_markup=main_menu_keyboard())
        return MAIN_MENU
    try:
        limit = float(text.replace(",", "").replace(" ", ""))
        user_data[update.effective_user.id]["monthly_limit"] = limit
        await update.message.reply_html(
            f"✅ Limit o'rnatildi: <b>{limit:,.0f} UZS</b>",
            reply_markup=main_menu_keyboard(),
        )
    except ValueError:
        await update.message.reply_text("❌ Faqat raqam kiriting.")
        return SET_LIMIT
    return MAIN_MENU

# ─────────────────────────────────────────────
# OYLIK XULOSA
# ─────────────────────────────────────────────

async def monthly_summary(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    expenses = current_month_expenses(uid)
    if not expenses:
        await update.message.reply_text(
            "📭 Bu oy hali xarajat kiritilmagan.", reply_markup=main_menu_keyboard()
        )
        return MAIN_MENU

    totals: dict[str, float] = defaultdict(float)
    for e in expenses:
        totals[e["category"]] += convert_to_uzs(e["amount"], e["currency"])

    lines = [f"📋 <b>{datetime.datetime.now().strftime('%B %Y')} Xulosa</b>\n"]
    for cat, amt in sorted(totals.items(), key=lambda x: -x[1]):
        lines.append(f"  {cat}: <b>{amt:,.0f} UZS</b>")
    total = sum(totals.values())
    lines.append(f"\n💰 <b>Jami: {total:,.0f} UZS</b>")

    limit = user_data[uid]["monthly_limit"]
    if limit:
        remaining = limit - total
        sign = "✅" if remaining >= 0 else "❌"
        lines.append(f"{sign} Qolgan limit: <b>{remaining:,.0f} UZS</b>")

    await update.message.reply_html(
        "\n".join(lines), reply_markup=main_menu_keyboard()
    )
    return MAIN_MENU

# ─────────────────────────────────────────────
# QARZ DAFTARI
# ─────────────────────────────────────────────

async def debt_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    debts = user_data[uid]["debts"]

    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("➕ Qarz qo'shish", callback_data="debt_add")],
        [InlineKeyboardButton("🗑 Tozalash", callback_data="debt_clear")],
    ])

    if not debts:
        msg = "💳 <b>Qarz daftari</b>\n\nHozircha yozuv yo'q."
    else:
        lines = ["💳 <b>Qarz daftari</b>\n"]
        for d in debts:
            icon = "🔴" if d["type"] == "berish" else "🟢"
            lines.append(
                f"{icon} <b>{d['name']}</b> — {d['amount']:,.0f} {d['currency']} "
                f"({'beraman' if d['type']=='berish' else 'olaman'})"
            )
        msg = "\n".join(lines)

    await update.message.reply_html(msg, reply_markup=kb)
    return MAIN_MENU

async def debt_add_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    await query.message.reply_text(
        "Kim bilan bog'liq? (Ism kiriting):",
        reply_markup=ReplyKeyboardMarkup([["🔙 Orqaga"]], resize_keyboard=True),
    )
    return DEBT_NAME

async def debt_clear_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_data[update.effective_user.id]["debts"].clear()
    await query.message.reply_text("✅ Qarz daftari tozalandi.", reply_markup=main_menu_keyboard())
    return MAIN_MENU

async def debt_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message.text == "🔙 Orqaga":
        await update.message.reply_text("Asosiy menyu:", reply_markup=main_menu_keyboard())
        return MAIN_MENU
    context.user_data["debt_name"] = update.message.text
    await update.message.reply_text("Miqdorni kiriting:")
    return DEBT_AMOUNT

async def debt_amount(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        context.user_data["debt_amount"] = float(update.message.text.replace(",", ""))
    except ValueError:
        await update.message.reply_text("❌ Raqam kiriting.")
        return DEBT_AMOUNT
    kb = ReplyKeyboardMarkup([["UZS", "USD"]], resize_keyboard=True)
    await update.message.reply_text("Valyuta:", reply_markup=kb)
    return DEBT_CURRENCY

async def debt_currency(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message.text not in ("UZS", "USD"):
        await update.message.reply_text("UZS yoki USD tanlang.")
        return DEBT_CURRENCY
    context.user_data["debt_currency"] = update.message.text
    kb = ReplyKeyboardMarkup([["berish (men beraman)", "olish (men olaman)"]], resize_keyboard=True)
    await update.message.reply_text("Qarz turi:", reply_markup=kb)
    return DEBT_TYPE

async def debt_type(update: Update, context: ContextTypes.DEFAULT_TYPE):
    t = "berish" if "berish" in update.message.text else "olish"
    uid = update.effective_user.id
    user_data[uid]["debts"].append({
        "name": context.user_data["debt_name"],
        "amount": context.user_data["debt_amount"],
        "currency": context.user_data["debt_currency"],
        "type": t,
    })
    await update.message.reply_html(
        f"✅ Qarz saqlandi: <b>{context.user_data['debt_name']}</b> — "
        f"{context.user_data['debt_amount']:,.0f} {context.user_data['debt_currency']}",
        reply_markup=main_menu_keyboard(),
    )
    return MAIN_MENU

# ─────────────────────────────────────────────
# VALYUTA KURSI
# ─────────────────────────────────────────────

async def exchange_rate(update: Update, context: ContextTypes.DEFAULT_TYPE):
    rate = get_usd_to_uzs()
    await update.message.reply_html(
        f"💱 <b>Valyuta kursi (CBU)</b>\n\n"
        f"🇺🇸 1 USD = <b>{rate:,.2f} UZS</b>\n\n"
        f"<i>Manba: cbu.uz</i>",
        reply_markup=main_menu_keyboard(),
    )
    return MAIN_MENU

# ─────────────────────────────────────────────
# YORDAM
# ─────────────────────────────────────────────

async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        "ℹ️ <b>Finance Guru — Yordam</b>\n\n"
        "➕ <b>Xarajat qo'shish</b> — kategoriya, miqdor va valyuta kiritish\n"
        "📊 <b>Grafik hisobot</b> — pie-chart ko'rinishida oylik xarajat\n"
        "💸 <b>Oylik limit</b> — oshib ketsa STOP signali\n"
        "📋 <b>Oylik xulosa</b> — barcha xarajatlar ro'yxati\n"
        "💳 <b>Qarz daftari</b> — kim qancha berishi/olishi kerak\n"
        "💱 <b>Valyuta kursi</b> — CBU kursi (USD/UZS)\n"
    )
    await update.message.reply_html(text, reply_markup=main_menu_keyboard())
    return MAIN_MENU

# ─────────────────────────────────────────────
# NOTO'G'RI MATN
# ─────────────────────────────────────────────

async def unknown(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "❓ Tushunmadim. Pastdagi tugmalardan foydalaning.",
        reply_markup=main_menu_keyboard(),
    )
    return MAIN_MENU

# ─────────────────────────────────────────────
# ASOSIY
# ─────────────────────────────────────────────

def main():
    app = ApplicationBuilder().token(BOT_TOKEN).build()

    conv = ConversationHandler(
        entry_points=[CommandHandler("start", start)],
        states={
            MAIN_MENU: [
                MessageHandler(filters.Regex("^➕ Xarajat qo'shish$"), add_expense_start),
                MessageHandler(filters.Regex("^📊 Grafik hisobot$"), show_chart),
                MessageHandler(filters.Regex("^💸 Oylik limit$"), set_limit_start),
                MessageHandler(filters.Regex("^📋 Oylik xulosa$"), monthly_summary),
                MessageHandler(filters.Regex("^💳 Qarz daftari$"), debt_menu),
                MessageHandler(filters.Regex("^💱 Valyuta kursi$"), exchange_rate),
                MessageHandler(filters.Regex("^ℹ️ Yordam$"), help_cmd),
                CallbackQueryHandler(debt_add_callback, pattern="^debt_add$"),
                CallbackQueryHandler(debt_clear_callback, pattern="^debt_clear$"),
                MessageHandler(filters.TEXT & ~filters.COMMAND, unknown),
            ],
            ADD_CATEGORY: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_expense_category)],
            ADD_AMOUNT:   [MessageHandler(filters.TEXT & ~filters.COMMAND, add_expense_amount)],
            ADD_CURRENCY: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_expense_currency)],
            SET_LIMIT:    [MessageHandler(filters.TEXT & ~filters.COMMAND, set_limit_save)],
            DEBT_NAME:    [MessageHandler(filters.TEXT & ~filters.COMMAND, debt_name)],
            DEBT_AMOUNT:  [MessageHandler(filters.TEXT & ~filters.COMMAND, debt_amount)],
            DEBT_CURRENCY:[MessageHandler(filters.TEXT & ~filters.COMMAND, debt_currency)],
            DEBT_TYPE:    [MessageHandler(filters.TEXT & ~filters.COMMAND, debt_type)],
        },
        fallbacks=[CommandHandler("start", start)],
        allow_reentry=True,
    )

    app.add_handler(conv)

    print("✅ Finance Guru bot ishga tushdi...")
    app.run_polling()

if __name__ == "__main__":
    main()
