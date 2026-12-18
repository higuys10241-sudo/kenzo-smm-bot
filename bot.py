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

# SMM (Nakrutka) API sozlamalari
SMM_API_URL = os.environ.get("SMM_API_URL", "https://smm-provider.example/api/v2")
SMM_API_KEY = os.environ.get("SMM_API_KEY", "")

# Virtual nomer (SMS) API sozlamalari
SMS_API_URL = os.environ.get("SMS_API_URL", "

