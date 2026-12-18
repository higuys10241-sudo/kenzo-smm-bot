import asyncio
import logging
import os
import aiohttp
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

# SMM (Nakrutka) API
SMM_API_URL = os.environ.get("SMM_API_URL", "https://smm-provider.example/api/v2")
SMM_API_KEY = os.environ.get("SMM_API_KEY", "")

# Virtual nomer (SMS) API
SMS_API_URL = os.environ.get("SMS_API_URL", "https://sms-provider.example/stubs/handler_api.php")
SMS_API_KEY = os.environ.get("SMS_API_KEY", "")

# Checkout.uz to‘lov sozlamalari
CHECKOUT_SECRET_KEY = os.environ.get("CHECKOUT_SECRET_KEY", "")
CHECKOUT_PAYMENT_LINK = os.environ.get("CHECKOUT_PAYMENT_LINK", "https://checkout.uz/pay")
CHECKOUT_WEBHOOK_PATH = os.environ.get("CHECKOUT_WEBHOOK_PATH", "/webhook/checkout")

# Vaqtinchalik xotira (keyingi bosqichda tashqi bazaga ko‘chiriladi)
balances: dict[int, int] = {}
orders: dict[int, list[str]] = {}


def get_balance(user_id: int) -> int:
    return balances.get(user_id, 0)


def main_menu() -> ReplyKeyboardMarkup:
    keyboard = [
        [KeyboardButton("🔥 Nakrutka (SMM)"), KeyboardButton("📱 Virtual nomer")],
        [KeyboardButton("💰 Balans"), KeyboardButton("📦 Buyurtmalarim")],
        [KeyboardButton("📘 Qo‘llanma"), KeyboardButton("⚙️ Sozlamalar / Yordam")],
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
            InlineKeyboardButton("⬅️ Yopish", callback_data="close_menu"),
        ],
    ])


def balance_kb(user_id: int) -> InlineKeyboardMarkup:
    base_url = CHECKOUT_PAYMENT_LINK.rstrip("/")
    pay_url = f"{base_url}?ref={user_id}"
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("💳 Checkout.uz (Karta)", url=pay_url)],
        [InlineKeyboardButton("⭐️ Telegram Stars", callback_data="pay:stars")],
        [InlineKeyboardButton("⬅️ Yopish", callback_data="close_menu")],
    ])


def guide_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🔥 SMM qo‘llanma", callback_data="guide:smm"),
            InlineKeyboardButton("📱 Nomer qo‘llanma", callback_data="guide:sms"),
        ],
        [InlineKeyboardButton("💳 Checkout.uz to‘lov", callback_data="guide:pay")],
        [InlineKeyboardButton("⬅️ Yopish", callback_data="close_menu")],
    ])


async def smm_create_order(service_id: str, link: str, quantity: int) -> dict:
    if not SMM_API_KEY:
        return {"error": "SMM_API_KEY sozlanmagan"}
    payload = {
        "key": SMM_API_KEY,
        "action": "add",
        "service": service_id,
        "link": link,
        "quantity": quantity,
    }
    async with aiohttp.ClientSession() as session:
        async with session.post(SMM_API_URL, data=payload, timeout=20) as resp:
            return await resp.json()


async def sms_get_number(service_code: str, country: str = "0") -> str:
    if not SMS_API_KEY:
        return "ERROR:NO_API_KEY"
    params = {
        "api_key": SMS_API_KEY,
        "action": "getNumber",
        "service": service_code,
        "country": country,
    }
    async with aiohttp.ClientSession() as session:
        async with session.get(SMS_API_URL, params=params, timeout=20) as resp:
            return (await resp.text()).strip()


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    bal = get_balance(user.id)
    text = (
        "✨ <b>Kenzo Smm</b> — tezkor servis boti\n"
        f"👤 {user.first_name} | 🆔 <code>{user.id}</code>\n"
        f"💰 Balans: <b>{bal:,} so‘m</b>\n\n"
        "Kerakli bo‘limni tanlang:"
    )
    await update.message.reply_text(text, parse_mode="HTML", reply_markup=main_menu())


async def admin_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if ADMIN_ID and update.effective_user.id != ADMIN_ID:
        return
    await update.message.reply_text(
        "👨‍💻 <b>Admin panel (@kenzosmmbot)</b>\n"
        f"• Foydalanuvchilar: <b>{len(balances)}</b>\n"
        f"• SMM API: <b>{'OK' if SMM_API_KEY else 'YO‘Q'}</b>\n"
        f"• SMS API: <b>{'OK' if SMS_API_KEY else 'YO‘Q'}</b>\n"
        f"• Checkout.uz: <b>{'OK' if CHECKOUT_SECRET_KEY else 'YO‘Q'}</b>",
        parse_mode="HTML",
    )


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    msg = update.message.text

    if context.user_data.get("awaiting_smm_link"):
        context.user_data["awaiting_smm_link"] = False
        platform = context.user_data.get("smm_platform", "tg")
        service_map = {"tg": "1", "ig": "2", "yt": "3", "tt": "4"}
        res = await smm_create_order(service_map.get(platform, "1"), msg.strip(), 100)
        order_id = res.get("order", "demo")
        orders.setdefault(user.id, []).append(f"SMM #{order_id} ({platform}): {msg.strip()}")
        await update.message.reply_text(
            f"✅ Buyurtma qabul qilindi!\n🆔 Buyurtma: <code>{order_id}</code>\n🔗 Havola: {msg.strip()}",
            parse_mode="HTML",
        )
        return

    if msg == "🔥 Nakrutka (SMM)":
        await update.message.reply_text(
            "🔥 <b>Nakrutka (SMM)</b>\nPlatformani tanlang:",
            parse_mode="HTML",
            reply_markup=smm_platforms_kb(),
        )
    elif msg == "📱 Virtual nomer":
        await update.message.reply_text(
            "📱 <b>Virtual nomer</b>\nQaysi servis uchun nomer kerak?",
            parse_mode="HTML",
            reply_markup=sms_services_kb(),
        )
    elif msg == "💰 Balans":
        bal = get_balance(user.id)
        await update.message.reply_text(
            f"💰 Joriy balans: <b>{bal:,} so‘m</b>\nTo‘lov usulini tanlang:",
            parse_mode="HTML",
            reply_markup=balance_kb(user.id),
        )
    elif msg == "📦 Buyurtmalarim":
        user_orders = orders.get(user.id, [])
        if not user_orders:
            await update.message.reply_text("📦 Hozircha buyurtmalar tarixi bo‘sh.")
        else:
            lines = "\n".join(f"• {item}" for item in user_orders[-10:])
            await update.message.reply_text(f"📦 <b>Oxirgi buyurtmalar:</b>\n{lines}", parse_mode="HTML")
    elif msg == "📘 Qo‘llanma":
        await update.message.reply_text(
            "📘 <b>Qo‘llanma markazi</b>\nKerakli yo‘riqnomani tanlang:",
            parse_mode="HTML",
            reply_markup=guide_kb(),
        )
    elif msg == "⚙️ Sozlamalar / Yordam":
        await update.message.reply_text(
            "⚙️ Til: O‘zbekcha\n👨‍💻 Admin: @Akkaunt_savdo_kanal26",
        )


async def handle_callbacks(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    data = query.data

    if data == "close_menu":
        await query.message.delete()
    elif data.startswith("smm_plat:"):
        plat = data.split(":", 1)[1]
        context.user_data["smm_platform"] = plat
        context.user_data["awaiting_smm_link"] = True
        await query.edit_message_text(
            f"🔥 Platforma: <b>{plat.upper()}</b>\nEndi havola (link)ni yuboring:",
            parse_mode="HTML",
        )
    elif data.startswith("sms_srv:"):
        srv = data.split(":", 1)[1]
        raw = await sms_get_number(srv)
        orders.setdefault(query.from_user.id, []).append(f"SMS ({srv}): {raw}")
        await query.edit_message_text(
            f"📱 Servis: <b>{srv.upper()}</b>\nJavob: <code>{raw}</code>",
            parse_mode="HTML",
        )
    elif data == "pay:stars":
        await query.edit_message_text(
            "⭐️ <b>Telegram Stars</b> orqali to‘lov hozircha test rejimida. Checkout.uz tugmasidan foydalaning.",
            parse_mode="HTML",
        )
    elif data == "guide:smm":
        await query.edit_message_text(
            "📘 <b>Nakrutka qo‘llanmasi:</b>\n1. Platformani tanlang.\n2. Ochiq havola yuboring.\n3. Holatni «Buyurtmalarim» da kuzating.",
            parse_mode="HTML",
        )
    elif data == "guide:sms":
        await query.edit_message_text(
            "📘 <b>Virtual nomer qo‘llanmasi:</b>\n1. Servisni tanlang.\n2. Berilgan nomerga SMS kod kuting.\n3. Kod kelmasa bekor qiling.",
            parse_mode="HTML",
        )
    elif data == "guide:pay":
        await query.edit_message_text(
            "📘 <b>Checkout.uz to‘lov qo‘llanmasi:</b>\n1. «Balans» → «Checkout.uz (Karta)» ni bosing.\n2. To‘lov yakunlangach webhook balansni avtomatik yangilaydi.",
            parse_mode="HTML",
        )
    else:
        await query.edit_message_text(f"Tanlandi: <code>{data}</code>", parse_mode="HTML")


async def health_handler(request: web.Request) -> web.Response:
    return web.Response(text="OK")


def make_checkout_webhook(tg_app: Application):
    async def checkout_webhook(request: web.Request) -> web.Response:
        try:
            payload = await request.json()
        except Exception:
            return web.Response(status=400, text="Invalid JSON")

        event_type = payload.get("type", "")
        data = payload.get("data", {})
        metadata = data.get("metadata", {})
        user_id = int(metadata.get("user_id", 0) or 0)
        amount = int(metadata.get("amount_uzs", 0) or 0)

        if event_type in ("payment_approved", "payment_captured") and user_id and amount > 0:
            balances[user_id] = get_balance(user_id) + amount
            await tg_app.bot.send_message(
                chat_id=user_id,
                text=f"✅ Checkout.uz to‘lovi tasdiqlandi! Balans: <b>+{amount:,} so‘m</b>",
                parse_mode="HTML",
            )
        return web.Response(status=200, text="OK")

    return checkout_webhook


async def run_all() -> None:
    tg_app = Application.builder().token(TOKEN).build()
    tg_app.add_handler(CommandHandler("start", start))
    tg_app.add_handler(CommandHandler("admin", admin_cmd))
    tg_app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    tg_app.add_handler(CallbackQueryHandler(handle_callbacks))

    web_app = web.Application()
    web_app.router.add_get("/", health_handler)
    web_app.router.add_get("/health", health_handler)
    web_app.router.add_post(CHECKOUT_WEBHOOK_PATH, make_checkout_webhook(tg_app))

    runner = web.AppRunner(web_app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", PORT)
    await site.start()
    logger.info("HTTP server started on port %s", PORT)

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
        
