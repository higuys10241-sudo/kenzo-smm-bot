import asyncio
import logging
import os
from aiohttp import web
from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    Update,
)
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

TOKEN = os.environ["BOT_TOKEN"]
ADMIN_ID = int(os.environ.get("ADMIN_ID", "0"))
PORT = int(os.environ.get("PORT", "10000"))


def main_menu() -> ReplyKeyboardMarkup:
    keyboard = [
        [KeyboardButton("🔥 Nakrutka (SMM)"), KeyboardButton("📱 Virtual nomer")],
        [KeyboardButton("💰 Balans"), KeyboardButton("📦 Buyurtmalarim")],
        [KeyboardButton("⚙️ Sozlamalar / Yordam")],
    ]
    return ReplyKeyboardMarkup(keyboard, resize_keyboard=True)


def smm_platforms_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("Telegram", callback_data="smm_plat:tg"),
            InlineKeyboardButton("Instagram", callback_data="smm_plat:ig"),
        ],
        [
            InlineKeyboardButton("YouTube", callback_data="smm_plat:yt"),
            InlineKeyboardButton("TikTok", callback_data="smm_plat:tt"),
        ],
        [InlineKeyboardButton("⬅️ Yopish", callback_data="close_menu")],
    ])


def sms_services_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("Telegram", callback_data="sms_srv:tg"),
            InlineKeyboardButton("WhatsApp", callback_data="sms_srv:wa"),
        ],
        [
            InlineKeyboardButton("Google", callback_data="sms_srv:gg"),
            InlineKeyboardButton("⬅️ Yopish", callback_data="close_menu")],
        ],
    ])


def balance_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("💳 Karta (chek yuborish)", callback_data="pay:card")],
        [
            InlineKeyboardButton("⭐️ Telegram Stars", callback_data="pay:stars"),
            InlineKeyboardButton("💎 TON", callback_data="pay:ton"),
        ],
    ])


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    text = (
        f"👋 Xush kelibsiz, {user.first_name}!\n"
        f"🆔 ID: <code>{user.id}</code> | 💰 Balans: <b>0 so‘m</b>\n\n"
        "Kerakli bo‘limni tanlang:"
    )
    await update.message.reply_text(text, parse_mode="HTML", reply_markup=main_menu())


async def admin_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if ADMIN_ID and update.effective_user.id != ADMIN_ID:
        return
    await update.message.reply_text(
        "👨‍💻 <b>Admin panel (@kenzosmmbot)</b>\n"
        "• Holat: Online (Render)\n"
        "• Keyingi bosqich: chek tasdiqlash va API ulash.",
        parse_mode="HTML",
    )


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.message.text
    if msg == "🔥 Nakrutka (SMM)":
        await update.message.reply_text("Platformani tanlang:", reply_markup=smm_platforms_kb())
    elif msg == "📱 Virtual nomer":
        await update.message.reply_text("Qaysi servis uchun nomer kerak?", reply_markup=sms_services_kb())
    elif msg == "💰 Balans":
        await update.message.reply_text(
            "💰 Joriy balans: <b>0 so‘m</b>\nTo‘ldirish usulini tanlang:",
            parse_mode="HTML",
            reply_markup=balance_kb(),
        )
    elif msg == "📦 Buyurtmalarim":
        await update.message.reply_text("📦 Hozircha faol buyurtmalar yo‘q.")
    elif msg == "⚙️ Sozlamalar / Yordam":
        await update.message.reply_text(
            "⚙️ Til: O‘zbekcha\n👨‍💻 Admin bilan bog‘lanish: @Akkaunt_savdo_kanal26"
        )


async def handle_callbacks(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    if query.data == "close_menu":
        await query.message.delete()
    else:
        await query.edit_message_text(f"Tanlandi: <code>{query.data}</code>", parse_mode="HTML")


async def health_handler(request: web.Request) -> web.Response:
    return web.Response(text="OK")


async def run_all() -> None:
    web_app = web.Application()
    web_app.router.add_get("/", health_handler)
    web_app.router.add_get("/health", health_handler)
    runner = web.AppRunner(web_app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", PORT)
    await site.start()
    logger.info("Health server started on port %s", PORT)

    tg_app = Application.builder().token(TOKEN).build()
    tg_app.add_handler(CommandHandler("start", start))
    tg_app.add_handler(CommandHandler("admin", admin_cmd))
    tg_app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    tg_app.add_handler(CallbackQueryHandler(handle_callbacks))

    await tg_app.initialize()
    await tg_app.start()
    await tg_app.updater.start_polling(drop_pending_updates=True)

    try:
        while True:
            await asyncio.sleep(3600)
    finally:
        await tg_app.updater.stop()
        await tg_app.stop()
        await tg_app.shutdown()
        await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(run_all())
    
