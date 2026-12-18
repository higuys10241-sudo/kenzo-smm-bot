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
        return {"error": "SMM_API_KEY sozlan
