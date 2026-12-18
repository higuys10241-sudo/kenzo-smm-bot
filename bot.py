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

# TopSMM / SMM API
SMM_API_URL = os.environ.get("SMM_API_URL", "https://topsmm.uz/api/v2")
SMM_API_KEY = os.environ.get("SMM_API_KEY", "")
SMM_MARKUP_PCT = float(os.environ.get("SMM_MARKUP_PCT", "20"))
SMM_RATE_PER_1K = int(os.environ.get("SMM_RATE_PER_1K", "15000"))

# Virtual nomer (SMS) API
SMS_API_URL = os.environ.get(
    "SMS_API_URL", "https://sms-provider.example/stubs/handler_api.php"
)
SMS_API_KEY = os.environ.get("SMS_API_KEY", "")

# Checkout.uz
CHECKOUT_SECRET_KEY = os.environ.get("CHECKOUT_SECRET_KEY", "")
CHECKOUT_PAYMENT_LINK = os.environ.get("CHECKOUT_PAYMENT_LINK", "https://checkout.uz/pay")
CHECKOUT_WEBHOOK_PATH = os.environ.get("CHECKOUT_WEBHOOK_PATH", "/webhook/checkout")

# Vaqtinchalik xotira
balances: dict[int, int] = {}
orders: dict[int, list[str]] = {}
services_cache: list[dict] = []


def get_balance(user_id: int) -> int:
    return balances.get(user_id, 0)


def main_menu() -> ReplyKeyboardMarkup:
    keyboard = [
        [KeyboardButton("🔥 Nakrutka (SMM)"), KeyboardButton("
