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

# Har 1000 dona uchun standart narx (so‘m) — Render Env orqali o‘zgartirish mumkin
SMM_RATE_PER_1K = int(os.environ.get("SMM_RATE_PER_1K", "15000"))

# Service ID lar (panel API dagi ID larga moslang)
SMM_SERVICES = {
    ("tg", "sub"): os.environ.get("SMM_SVC_TG_SUB", "101"),
    ("tg", "view"): os.environ.get("SMM_SVC_TG_VIEW", "102"),
    ("ig", "sub"): os.environ.get("SMM_SVC_IG_SUB", "201"),
    ("ig", "view"): os.environ.get("SMM_SVC_IG_VIEW", "202"),
    ("yt", "sub"): os.environ.get("SMM_SVC_YT_SUB", "301"),
    ("yt", "view"): os.environ.get("SMM_SVC_YT_VIEW", "302"),
}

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
        [InlineKeyboardButton("YouTube", callback_data="smm_plat:yt")],
        [InlineKeyboardButton("⬅️ Yopish", callback_data="close_menu")],
    ])


def smm_types_kb(plat: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("👥 Obunachi", callback_data=f"smm_type:{plat}:sub"),
            InlineKeyboardButton("👁 Ko‘rish", callback_data=f"smm_type:{plat}:view"),
        ],
        [
            InlineKeyboardButton("⬅️ Platformalar", callback_data="smm_back"),
            InlineKeyboardButton("❌ Yopish", callback_data="close_menu"),
        ],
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
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(SMM_API_URL, data=payload, timeout=20) as resp:
                data = await resp.json(content_type=None)
                return data if isinstance(data, dict) else {"error": "Noto‘g‘ri API javobi"}
    except Exception as exc:
        logger.exception("SMM API xatosi")
        return {"error": str(exc)}


async def sms_get_number(service_code: str, country: str = "0") -> str:
    if not SMS_API_KEY:
        return "ERROR:NO_API_KEY"
    params = {
        "api_key": SMS_API_KEY,
        "action": "getNumber",
        "service": service_code,
        "country": country,
    }
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(SMS_API_URL, params=params, timeout=20) as resp:
                return (await resp.text()).strip()
    except Exception as exc:
        logger.exception("SMS API xatosi")
        return f"ERROR:{exc}"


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
    msg = (update.message.text or "").strip()

    # 1-bosqich: SMM havolasini olish
    if context.user_data.get("smm_step") == "link":
        if not (msg.startswith("http://") or msg.startswith("
