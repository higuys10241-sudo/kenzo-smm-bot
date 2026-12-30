import asyncio
import json
import logging
import math
import os
import re
import sqlite3
import time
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
ADMIN_ID = int(os.environ.get("ADMIN_ID", "8826469440"))
ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME", "@kenzo_youtuber").strip()
if not ADMIN_USERNAME.startswith("@"):
    ADMIN_USERNAME = f"@{ADMIN_USERNAME}"
PORT = int(os.environ.get("PORT", "10000"))

ADMIN_FLOOR_BALANCE = 1_000_000
UZB_FIXED_SMS_PRICE = 8_000
USD_TO_UZS = 12000.11
SMS_TG_MARKUP = 1.35
REF_BONUS_UZS = int(os.environ.get("REF_BONUS_UZS", "500"))
USERS_PAGE_SIZE = 25

# Majburiy obuna guruhi
REQUIRED_CHAT = os.environ.get("REQUIRED_CHAT", "@youtubekanalsavdo2").strip()
if REQUIRED_CHAT and not REQUIRED_CHAT.startswith("@") and not REQUIRED_CHAT.startswith("-100"):
    REQUIRED_CHAT = f"@{REQUIRED_CHAT}"
REQUIRED_CHAT_URL = f"https://t.me/{REQUIRED_CHAT.lstrip('@')}"

# Custom / Premium emoji ID'lari (xabar matnlarida <tg-emoji> sifatida ishlaydi)
CUSTOM_EMOJIS: dict[str, str] = {
    "sparkle": os.environ.get("EMOJI_SPARKLE", ""),
    "fire": os.environ.get("EMOJI_FIRE", ""),
    "phone": os.environ.get("EMOJI_PHONE", ""),
    "star": os.environ.get("EMOJI_STAR", ""),
    "gamepad": os.environ.get("EMOJI_GAMEPAD", ""),
    "money": os.environ.get("EMOJI_MONEY", ""),
    "card": os.environ.get("EMOJI_CARD", ""),
    "gift": os.environ.get("EMOJI_GIFT", ""),
    "box": os.environ.get("EMOJI_BOX", ""),
    "book": os.environ.get("EMOJI_BOOK", ""),
    "gear": os.environ.get("EMOJI_GEAR", ""),
    "crown": os.environ.get("EMOJI_CROWN", ""),
    "users": os.environ.get("EMOJI_USERS", ""),
    "palette": os.environ.get("EMOJI_PALETTE", ""),
    "warn": os.environ.get("EMOJI_WARN", ""),
    "ok": os.environ.get("EMOJI_OK", ""),
}


def tg_emoji(key: str, fallback: str) -> str:
    eid = CUSTOM_EMOJIS.get(key, "").strip()
    if eid.isdigit():
        return f'<tg-emoji emoji-id="{eid}">{fallback}</tg-emoji>'
    return fallback


# Bazaviy 16 ta foydalanuvchi (ID, username, first_name, balans)
SEED_USERS = [
    (8826469440, "@kenzo_youtuber", "kenzo_youtuber", 1_000_000),
    (5272925119, "@Halolchiaka", "Halolchiaka", 0),
    (8539558500, "@saitkulovs", "saitkulovs", 0),
    (9100420858, "@RN_Owner", "RN_Owner", 0),
    (8979807372, "@rstmff_11", "rstmff_11", 0),
    (8520619627, "@Robux_ega", "Robux_ega", 0),
    (7639503651, "@Foydali_adc", "Foydali_adc", 0),
    (8702034389, "@Imbossiblekid", "Imbossiblekid", 0),
    (851617182, "@Murodjon_Toshpulatov", "Murodjon_Toshpulatov", 0),
    (5003744070, "@Sarke_youtube", "Sarke_youtube", 0),
    (6711610560, "@KASSA_UZB", "KASSA_UZB", 0),
    (7235379807, "@Caidmuhammad", "Caidmuhammad", 0),
    (7655757061, "@$$$$$", "$$$$$", 0),
    (8324338302, "@cyphiq", "cyphiq", 0),
    (8724863381, "@p1rnazarovv", "p1rnazarovv", 0),
    (8825309233, "@kralbayev", "kralbayev", 0),
]

# Avvalgi ro'yxatdagi 17–43-foydalanuvchilar (saqlanib qoladi)
EXTRA_USERS = [
    (8375049554, "@saidceo", "saidceo", 0),
    (9003234843, "@Sotiladi", "Sotiladi", 0),
    (5309239748, "@nazarov_0721", "nazarov_0721", 0),
    (8904832646, "@tabletennis131", "tabletennis131", 0),
    (8764802718, "@menejerbu", "menejerbu", 0),
    (9212979393, "@sagdullayev_yt", "sagdullayev_yt", 0),
    (8629199952, "@choriyev_0071", "choriyev_0071", 0),
    (8388707931, "@SHOX_SKROMNIY", "SHOX_SKROMNIY", 0),
    (6949853462, "@Bellezza_brand_admin", "Bellezza_brand_admin", 0),
    (7934960888, "@xursandbek_008", "xursandbek_008", 0),
    (6222693249, "@MRJALOL1233", "MRJALOL1233", 0),
    (8723939034, "@rostchiuz", "rostchiuz", 0),
    (8983411943, "@xc_ikrom", "xc_ikrom", 0),
    (8627953446, "@Adisbek", "Adisbek", 0),
    (8713801780, "@akhmadjonov_7181", "akhmadjonov_7181", 3),
    (8888984794, "@Garant_uzbg", "Garant_uzbg", 0),
    (8231044589, "@Qoryogdiyev", "Qoryogdiyev", 0),
    (1091229546, "@Xayrullayevic_o1", "Xayrullayevic_o1", 0),
    (8383954927, "@Bekzod_Yutuber", "Bekzod_Yutuber", 0),
    (777000, "@Telegram", "Telegram", 0),
    (6606638731, "@Hallaym_Founder", "Hallaym_Founder", 0),
    (8366443289, "@Assqarbek", "Assqarbek", 0),
    (8916982012, "@auzbyt", "auzbyt", 0),
    (5879153045, "@NEKER_MC", "NEKER_MC", 0),
    (7669756542, "@23", "23", 0),
    (7984198271, "@Inq1lob", "Inq1lob", 0),
    (5200660607, "@Bahtish2222", "Bahtish2222", 0),
]

ALL_KNOWN_USERS = SEED_USERS + EXTRA_USERS
BASELINE_USER_IDS = [u[0] for u in ALL_KNOWN_USERS]


def clean_url(raw: str, default: str) -> str:
    val = (raw or "").strip()
    m = re.search(r"https?://[^\s\]\)\>\"']+", val)
    if m:
        val = m.group(0)
    return val.strip("[]()<>\"' ").rstrip("/") or default


# Nakrutka: TopSMM (+25% ustama)
SMM_API_URL = clean_url(os.environ.get("SMM_API_URL", ""), "https://topsmm.uz/api/v2")
SMM_API_KEY = os.environ.get("SMM_API_KEY", "").strip()
SMM_MARKUP_PCT = 25.0

# Stars / Gift / Premium kursi va ustamasi
RUB_TO_UZS = 147.17
SP_MARKUP = 1.25


def rub_to_uzs_final(rub: float) -> int:
    return math.ceil(rub * RUB_TO_UZS * SP_MARKUP)


def sp_item_price(item: dict) -> int:
    if item.get("uzs"):
        return int(item["uzs"])
    return rub_to_uzs_final(float(item["rub"]))


def usd_to_uzs_final(usd: float) -> int:
    return math.ceil(usd * USD_TO_UZS * SMS_TG_MARKUP)


# Virtual nomer API'lari
VAKSMS_API_URL = clean_url(os.environ.get("VAKSMS_API_URL", ""), "https://vak-sms.com/api")
VAKSMS_API_KEY = os.environ.get("VAKSMS_API_KEY", "").strip()
SMS_MARKUP_PCT = float(os.environ.get("SMS_MARKUP_PCT", "35"))
VAKSMS_TG_PRICE = int(os.environ.get("VAKSMS_TG_PRICE", "25000"))

HEROSMS_API_URL = clean_url(
    os.environ.get("HEROSMS_API_URL", ""),
    "https://hero-sms.com/stubs/handler_api.php",
)
HEROSMS_API_KEY = os.environ.get("HEROSMS_API_KEY", "").strip()
HEROSMS_COUNTRY_MAP = {
    "uz": "40", "ru": "0", "id": "6", "us": "187", "ph": "4",
    "de": "43", "kz": "2", "in": "22", "tr": "62",
}

SMSTC_API_URL = clean_url(
    os.environ.get("SMSTC_API_URL", ""),
    "https://sms.tc/stubs/handler_api.php",
)
SMSTC_API_KEY = os.environ.get("SMSTC_API_KEY", "").strip()
SMSTC_COUNTRY_MAP = HEROSMS_COUNTRY_MAP

# To'lov: Checkout.uz API v1
CHECKOUT_API_URL = clean_url(os.environ.get("CHECKOUT_API_URL", ""), "")
CHECKOUT_STATUS_URL = clean_url(
    os.environ.get("CHECKOUT_STATUS_URL", ""),
    "https://checkout.uz/api/v1/status_payment",
)
CHECKOUT_API_KEY = os.environ.get("CHECKOUT_API_KEY", "").strip()
CHECKOUT_SHOP_ID = os.environ.get("CHECKOUT_SHOP_ID", "").strip().lstrip("#")
CHECKOUT_PAY_URL = clean_url(os.environ.get("CHECKOUT_PAY_URL", ""), "")
CHECKOUT_PAY_TEMPLATE = os.environ.get("CHECKOUT_PAY_TEMPLATE", "").strip()
CHECKOUT_WEBHOOK_URL = clean_url(os.environ.get("CHECKOUT_WEBHOOK_URL", ""), "")
CHECKOUT_WEBHOOK_SECRET = os.environ.get("CHECKOUT_WEBHOOK_SECRET", "").strip()
CHECKOUT_MIN_AMOUNT = int(os.environ.get("CHECKOUT_MIN_AMOUNT", "1000"))

MAIN_MENU_BUTTONS = {
    "🔥 Nakrutka (SMM)", "📱 Virtual nomer", "⭐️ Stars va Premium", "🎮 PUBG UC",
    "💰 Balans", "💳 Balansni to‘ldirish", "🎁 Referal", "📦 Buyurtmalarim",
    "📘 Qo‘llanma", "⚙️ Sozlamalar / Yordam", "👑 Admin boshqaruvi",
    "👥 Foydalanuvchilar", "🎨 Dizayn",
}

SMS_COUNTRIES = [
    ("🇺🇿 O‘zbekiston", "uz"), ("🇷🇺 Rossiya", "ru"), ("🇮🇩 Indoneziya", "id"),
    ("🇺🇸 AQSH", "us"), ("🇵🇭 Filippin", "ph"), ("🇩🇪 Germaniya", "de"),
    ("🇰🇿 Qozog‘iston", "kz"), ("🇮🇳 Hindiston", "in"), ("🇹🇷 Turkiya", "tr"),
]
SMS_SERVICE_PRICES = {"go": 600, "wa": 12000, "tg": 7500}
SMS_FIXED_PRICES = {c: 7500 for _, c in SMS_COUNTRIES}
SMS_SERVICE_MAP = {"tg": "tg", "wa": "wa", "go": "go"}


def chunk_10(items: list[dict], prefix: str) -> dict[str, tuple[str, list[dict]]]:
    sections: dict[str, tuple[str, list[dict]]] = {}
    for i in range(0, len(items), 10):
        idx = (i // 10) + 1
        sections[f"{prefix}{idx}"] = (f"{idx} - Bo‘lim", items[i : i + 10])
    return sections


# 1 - Servis (Vak-SMS)
VAK_TG_SERVICES = [
    {"code": "uz", "flag": "🇺🇿", "name": "O‘zbekiston", "usd": 0.66, "count": "zaxira"},
    {"code": "id", "flag": "🇮🇩", "name": "Indoneziya", "usd": 0.0525, "count": "87.75K"},
    {"code": "cl", "flag": "🇨🇱", "name": "Chili", "usd": 0.15, "count": "21.57K"},
    {"code": "co", "flag": "🇨🇴", "name": "Kolumbiya", "usd": 0.29, "count": "18.64K"},
    {"code": "ca", "flag": "🇨🇦", "name": "Kanada", "usd": 0.30, "count": "900.98K"},
    {"code": "us", "flag": "🇺🇸", "name": "AQSH", "usd": 0.3507, "count": "624.01K"},
    {"code": "gb", "flag": "🇬🇧", "name": "Buyuk Britaniya", "usd": 0.38, "count": "126.51K"},
    {"code": "br", "flag": "🇧🇷", "name": "Braziliya", "usd": 0.42, "count": "288.21K"},
    {"code": "ro", "flag": "🇷🇴", "name": "Ruminiya", "usd": 1.2585, "count": "5.9K"},
    {"code": "us_v", "flag": "🇺🇸", "name": "AQSH (Virtual)", "usd": 2.1004, "count": "2.98M"},
    {"code": "ch", "flag": "🇨🇭", "name": "Shveytsariya", "usd": 4.5639, "count": "19.07K"},
]
VAK_TG_SECTIONS = chunk_10(VAK_TG_SERVICES, "sec")

# 2 - Servis (SMS.TC)
SMSTC_TG_TOP10 = [
    {"code": "cm", "flag": "🇨🇲", "name": "Cameroon", "usd": 0.13, "count": "zaxira"},
    {"code": "id", "flag": "🇮🇩", "name": "Indonesia", "usd": 0.17, "count": "zaxira"},
    {"code": "co", "flag": "🇨🇴", "name": "Colombia", "usd": 0.21, "count": "zaxira"},
    {"code": "sn", "flag": "🇸🇳", "name": "Senegal", "usd": 0.24, "count": "zaxira"},
    {"code": "ps", "flag": "🇵🇸", "name": "Palestine", "usd": 0.26, "count": "zaxira"},
    {"code": "tl", "flag": "🇹🇱", "name": "East Timor", "usd": 0.29, "count": "zaxira"},
    {"code": "hn", "flag": "🇭🇳", "name": "Honduras", "usd": 0.31, "count": "zaxira"},
    {"code": "cn", "flag": "🇨🇳", "name": "China", "usd": 0.38, "count": "zaxira"},
    {"code": "ca", "flag": "🇨🇦", "name": "Canada", "usd": 0.40, "count": "zaxira"},
    {"code": "ph", "flag": "🇵🇭", "name": "Philippines", "usd": 0.40, "count": "zaxira"},
]
SMSTC_TG_ALL = [
    {"code": "ke", "flag": "🇰🇪", "name": "Kenya", "usd": 0.40, "count": "zaxira"},
    {"code": "eg", "flag": "🇪🇬", "name": "Egypt", "usd": 0.40, "count": "zaxira"},
    {"code": "ma", "flag": "🇲🇦", "name": "Morocco", "usd": 0.40, "count": "zaxira"},
    {"code": "ni", "flag": "🇳🇮", "name": "Nicaragua", "usd": 0.40, "count": "zaxira"},
    {"code": "gd", "flag": "🇬🇩", "name": "Grenada", "usd": 0.40, "count": "zaxira"},
    {"code": "et", "flag": "🇪🇹", "name": "Ethiopia", "usd": 0.41, "count": "zaxira"},
    {"code": "bj", "flag": "🇧🇯", "name": "Benin", "usd": 0.42, "count": "zaxira"},
    {"code": "aw", "flag": "🇦🇼", "name": "Aruba", "usd": 0.42, "count": "zaxira"},
    {"code": "fj", "flag": "🇫🇯", "name": "Fiji", "usd": 0.42, "count": "zaxira"},
    {"code": "ug", "flag": "🇺🇬", "name": "Uganda", "usd": 0.43, "count": "zaxira"},
    {"code": "bo", "flag": "🇧🇴", "name": "Bolivia", "usd": 0.44, "count": "zaxira"},
    {"code": "ao", "flag": "🇦🇴", "name": "Angola", "usd": 0.45, "count": "zaxira"},
    {"code": "pr", "flag": "🇵🇷", "name": "Puerto Rico", "usd": 0.46, "count": "zaxira"},
    {"code": "py", "flag": "🇵🇾", "name": "Paraguay", "usd": 0.47, "count": "zaxira"},
    {"code": "lk", "flag": "🇱🇰", "name": "Sri Lanka", "usd": 0.48, "count": "zaxira"},
    {"code": "ad", "flag": "🇦🇩", "name": "Andorra", "usd": 0.50, "count": "zaxira"},
    {"code": "tz", "flag": "🇹🇿", "name": "Tanzania", "usd": 0.50, "count": "zaxira"},
    {"code": "mz", "flag": "🇲🇿", "name": "Mozambique", "usd": 0.50, "count": "zaxira"},
    {"code": "jm", "flag": "🇯🇲", "name": "Jamaica", "usd": 0.50, "count": "zaxira"},
    {"code": "dm", "flag": "🇩🇲", "name": "Dominica", "usd": 0.50, "count": "zaxira"},
    {"code": "uz", "flag": "🇺🇿", "name": "Uzbekistan", "usd": 1.20, "count": "zaxira"},
    {"code": "us", "flag": "🇺🇸", "name": "USA", "usd": 0.60, "count": "zaxira"},
    {"code": "gb", "flag": "🇬🇧", "name": "United Kingdom", "usd": 0.70, "count": "zaxira"},
    {"code": "tr", "flag": "🇹🇷", "name": "Türkiye", "usd": 1.28, "count": "zaxira"},
    {"code": "de", "flag": "🇩🇪", "name": "Germany", "usd": 1.15, "count": "zaxira"},
    {"code": "fr", "flag": "🇫🇷", "name": "France", "usd": 1.12, "count": "zaxira"},
    {"code": "kz", "flag": "🇰🇿", "name": "Kazakhstan", "usd": 1.08, "count": "zaxira"},
    {"code": "jp", "flag": "🇯🇵", "name": "Japan", "usd": 1.11, "count": "zaxira"},
    {"code": "nl", "flag": "🇳🇱", "name": "Netherlands", "usd": 1.14, "count": "zaxira"},
    {"code": "at", "flag": "🇦🇹", "name": "Austria", "usd": 1.50, "count": "zaxira"},
]
SMSTC_TG_SECTIONS = {"top10": ("Top 10 arzon davlatlar", SMSTC_TG_TOP10), **chunk_10(SMSTC_TG_ALL, "sec")}

# 3 - Servis (HeroSMS)
HERO_TG_TOP10 = [
    {"code": "cm", "flag": "🇨🇲", "name": "Cameroon", "price": 0.0195, "count": "16,847"},
    {"code": "za", "flag": "🇿🇦", "name": "South Africa", "price": 0.03, "count": "19,180"},
    {"code": "id", "flag": "🇮🇩", "name": "Indonesia", "price": 0.0318, "count": "64,575"},
    {"code": "co", "flag": "🇨🇴", "name": "Colombia", "price": 0.0645, "count": "20,267"},
    {"code": "ke", "flag": "🇰🇪", "name": "Kenya", "price": 0.0645, "count": "512,448"},
    {"code": "il", "flag": "🇮🇱", "name": "Israel", "price": 0.09, "count": "52,300"},
    {"code": "ca", "flag": "🇨🇦", "name": "Canada", "price": 0.1125, "count": "1,576,025"},
    {"code": "cl", "flag": "🇨🇱", "name": "Chile", "price": 0.1355, "count": "60,874"},
    {"code": "ye", "flag": "🇾🇪", "name": "Yemen", "price": 0.15, "count": "17,043"},
    {"code": "ma", "flag": "🇲🇦", "name": "Morocco", "price": 0.1594, "count": "15,214"},
]
HERO_TG_ALL = [
    {"code": "uz", "flag": "🇺🇿", "name": "Uzbekistan", "price": 0.3918, "count": "2,064,025"},
    {"code": "ph", "flag": "🇵🇭", "name": "Philippines", "price": 0.1725, "count": "30,430"},
    {"code": "us", "flag": "🇺🇸", "name": "USA", "price": 0.3199, "count": "810,348"},
    {"code": "gb", "flag": "🇬🇧", "name": "United Kingdom", "price": 0.3471, "count": "127,425"},
    {"code": "br", "flag": "🇧🇷", "name": "Brazil", "price": 0.2525, "count": "1,159,775"},
    {"code": "de", "flag": "🇩🇪", "name": "Germany", "price": 1.0588, "count": "605,894"},
    {"code": "kz", "flag": "🇰🇿", "name": "Kazakhstan", "price": 1.103, "count": "12,593"},
    {"code": "tr", "flag": "🇹🇷", "name": "Turkey", "price": 2.25, "count": "9,636"},
    {"code": "in", "flag": "🇮🇳", "name": "India", "price": 0.65, "count": "10,779"},
    {"code": "jp", "flag": "🇯🇵", "name": "Japan", "price": 0.5296, "count": "104,200"},
    {"code": "fr", "flag": "🇫🇷", "name": "France", "price": 1.0937, "count": "23,145"},
    {"code": "es", "flag": "🇪🇸", "name": "Spain", "price": 1.1729, "count": "2,877"},
    {"code": "ua", "flag": "🇺🇦", "name": "Ukraine", "price": 1.231, "count": "102,716"},
    {"code": "sg", "flag": "🇸🇬", "name": "Singapore", "price": 4.0306, "count": "99,183"},
]
HERO_TG_SECTIONS = {"top10": ("Top 10 arzon davlatlar", HERO_TG_TOP10), **chunk_10(HERO_TG_ALL, "sec")}

PUBG_UC_PACKS = {
    "60": ("60 UC", 12_000),
    "325": ("325 UC", 60_000),
    "660": ("660 UC", 120_000),
    "1800": ("1800 UC", 300_000),
    "3850": ("3850 UC", 600_000),
    "8100": ("8100 UC", 1_200_000),
}

STARS_PREMIUM_CATALOG: dict[str, list[dict]] = {
    "gift": [
        {"id": "2072", "name": "💖 Gulli Yurakcha", "rub": 75.00, "uzs": 13_798, "unit": "each"},
        {"id": "1945", "name": "💝 Lentali yurak", "rub": 21.00, "uzs": 3_864, "unit": "each"},
        {"id": "2073", "name": "🤍 Oq Rangli Ayiqcha", "rub": 75.00, "unit": "each"},
        {"id": "2074", "name": "🌹 Atirgul", "rub": 75.00, "unit": "each"},
        {"id": "2075", "name": "🎂 Tort", "rub": 75.00, "unit": "each"},
        {"id": "2076", "name": "💐 Guldasta", "rub": 75.00, "unit": "each"},
        {"id": "2077", "name": "🚀 Raketa", "rub": 75.00, "unit": "each"},
        {"id": "2078", "name": "🍾 Sampan", "rub": 75.00, "unit": "each"},
        {"id": "2079", "name": "🏆 Kubok", "rub": 150.00, "unit": "each"},
        {"id": "2080", "name": "💍 Uzuk", "rub": 150.00, "unit": "each"},
        {"id": "2081", "name": "💎 Olmos", "rub": 150.00, "unit": "each"},
    ],
    "stars": [
        {"id": "1482", "name": "🌟 Yulduz (Post uchun)", "rub": 1759.8964, "unit": "1k"},
        {"id": "1423", "name": "🌟 Yulduz (Akkauntga)", "rub": 1749.0765, "unit": "1k"},
    ],
    "premium": [
        {"id": "1442", "name": "⭐️ 3 oylik Premium", "rub": 1383.763, "unit": "each"},
        {"id": "1443", "name": "⭐️ 6 oylik Premium", "rub": 1815.4971, "unit": "each"},
    ],
}

DEFAULT_SMM_PRESETS: dict[str, list[dict]] = {
    "telegram": [
        {"service": "1042", "name": "Obuna", "rate": 4717.36, "is_preset": True},
        {"service": "1365", "name": "Obuna (30 kun kafolat)", "rate": 5202.06, "is_preset": True},
        {"service": "2142", "name": "Premium Obunachilar", "rate": 23748.11, "is_preset": True},
        {"service": "917", "name": "Reaksiya", "rate": 1399.69, "is_preset": True},
    ],
    "youtube": [
        {"service": "353", "name": "Obuna", "rate": 63781.06, "is_preset": True},
        {"service": "375", "name": "Prosmotr", "rate": 8863.60, "is_preset": True},
    ],
    "instagram": [
        {"service": "2001", "name": "Obuna (kafolatli)", "rate": 12400.60, "is_preset": True},
        {"service": "923", "name": "Prosmotr", "rate": 611.88, "is_preset": True},
    ],
}

DB_PATH = os.environ.get("DB_PATH", "bot_data.db")


def init_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.execute("CREATE TABLE IF NOT EXISTS balances (user_id INTEGER PRIMARY KEY, balance INTEGER NOT NULL DEFAULT 0)")
    conn.execute("CREATE TABLE IF NOT EXISTS admins (user_id INTEGER PRIMARY KEY, added_by INTEGER NOT NULL DEFAULT 0, created_at INTEGER NOT NULL DEFAULT 0)")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT DEFAULT '',
            first_name TEXT DEFAULT '',
            referrer_id INTEGER DEFAULT 0,
            ref_bonus_paid INTEGER NOT NULL DEFAULT 0,
            last_seen INTEGER NOT NULL DEFAULT 0
        )
        """
    )
    conn.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS sms_orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            service TEXT NOT NULL,
            country TEXT NOT NULL,
            activation_id TEXT NOT NULL,
            phone TEXT NOT NULL,
            charged_cost INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'WAIT',
            code TEXT DEFAULT '',
            created_at INTEGER NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS smm_orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            external_order_id TEXT NOT NULL,
            service_name TEXT NOT NULL,
            quantity INTEGER NOT NULL,
            cost INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'PENDING',
            notified INTEGER NOT NULL DEFAULT 0,
            created_at INTEGER NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS pubg_orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            pack_key TEXT NOT NULL,
            pack_name TEXT NOT NULL,
            player_id TEXT NOT NULL,
            price INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'PENDING',
            created_at INTEGER NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS payments (
            invoice_id TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL,
            amount INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'PENDING',
            created_at INTEGER NOT NULL,
            paid_at INTEGER DEFAULT 0
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS paid_external_ids (
            ext_id TEXT PRIMARY KEY,
            invoice_id TEXT NOT NULL,
            paid_at INTEGER NOT NULL
        )
        """
    )
    conn.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('banner', 'Kenzo Smm — tezkor servis boti')")
    conn.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('theme_emoji', '✨')")
    conn.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('sms_provider', 'vaksms')")

    now = int(time.time())
    if ADMIN_ID:
        conn.execute("INSERT OR IGNORE INTO admins (user_id, added_by, created_at) VALUES (?, ?, ?)", (ADMIN_ID, ADMIN_ID, now))
    for uid, uname, fname, bal in ALL_KNOWN_USERS:
        conn.execute("INSERT OR IGNORE INTO users (user_id, username, first_name, last_seen) VALUES (?, ?, ?, ?)", (uid, uname, fname, now))
        conn.execute("INSERT OR IGNORE INTO balances (user_id, balance) VALUES (?, ?)", (uid, bal))
    conn.commit()
    return conn


db = init_db()
orders: dict[int, list[str]] = {}
services_cache: list[dict] = []


def is_owner(user_id: int) -> bool:
    return bool(ADMIN_ID and user_id == ADMIN_ID)


def is_admin(user_id: int) -> bool:
    if is_owner(user_id):
        return True
    return bool(db.execute("SELECT 1 FROM admins WHERE user_id = ?", (user_id,)).fetchone())


def add_admin_id(user_id: int, added_by: int) -> None:
    with db:
        db.execute(
            "INSERT INTO admins (user_id, added_by, created_at) VALUES (?, ?, ?) ON CONFLICT(user_id) DO NOTHING",
            (user_id, added_by, int(time.time())),
        )


def remove_admin_id(user_id: int) -> bool:
    if is_owner(user_id):
        return False
    with db:
        cur = db.execute("DELETE FROM admins WHERE user_id = ?", (user_id,))
        return cur.rowcount > 0


def get_setting(key: str, default: str = "") -> str:
    row = db.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return str(row[0]) if row else default


def set_setting(key: str, value: str) -> None:
    with db:
        db.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )


def get_active_sms_provider() -> str:
    val = get_setting("sms_provider", "vaksms").lower()
    return val if val in ("vaksms", "herosms", "smstc") else "vaksms"


def get_balance(user_id: int) -> int:
    row = db.execute("SELECT balance FROM balances WHERE user_id = ?", (user_id,)).fetchone()
    bal = int(row[0]) if row else 0
    if is_owner(user_id) and bal < ADMIN_FLOOR_BALANCE:
        set_balance(user_id, ADMIN_FLOOR_BALANCE)
        return ADMIN_FLOOR_BALANCE
    return bal


def set_balance(user_id: int, amount: int) -> None:
    amt = max(0, amount)
    if is_owner(user_id) and amt < ADMIN_FLOOR_BALANCE:
        amt = ADMIN_FLOOR_BALANCE
    with db:
        db.execute(
            "INSERT INTO balances (user_id, balance) VALUES (?, ?) ON CONFLICT(user_id) DO UPDATE SET balance = excluded.balance",
            (user_id, amt),
        )


def adjust_balance(user_id: int, delta: int) -> int:
    set_balance(user_id, get_balance(user_id) + delta)
    return get_balance(user_id)


def ensure_admin_balance(user_id: int) -> None:
    if is_owner(user_id) and get_balance(user_id) < ADMIN_FLOOR_BALANCE:
        set_balance(user_id, ADMIN_FLOOR_BALANCE)


def get_users_stats_since_baseline() -> tuple[int, int, int]:
    placeholders = ",".join("?" for _ in BASELINE_USER_IDS)
    total_db = int(db.execute("SELECT COUNT(*) FROM users").fetchone()[0])
    new_count = int(
        db.execute(
            f"SELECT COUNT(*) FROM users WHERE user_id NOT IN ({placeholders})",
            BASELINE_USER_IDS,
        ).fetchone()[0]
    )
    return len(SEED_USERS), new_count, total_db


def render_users_page(page: int = 0) -> tuple[str, InlineKeyboardMarkup | None]:
    placeholders = ",".join("?" for _ in BASELINE_USER_IDS)
    new_rows = db.execute(
        f"SELECT user_id, username, first_name FROM users WHERE user_id NOT IN ({placeholders}) ORDER BY last_seen DESC",
        BASELINE_USER_IDS,
    ).fetchall()

    combined = []
    for uid, uname, fname, _ in SEED_USERS:
        combined.append((uid, uname or f"@{fname}", get_balance(uid), True))
    for uid, uname, fname, _ in EXTRA_USERS:
        combined.append((uid, uname or f"@{fname}", get_balance(uid), False))
    for uid, uname, fname in new_rows:
        combined.append((int(uid), uname or f"@{fname}", get_balance(int(uid)), False))

    total = len(combined)
    total_pages = max(1, math.ceil(total / USERS_PAGE_SIZE))
    page = max(0, min(page, total_pages - 1))
    chunk = combined[page * USERS_PAGE_SIZE : (page + 1) * USERS_PAGE_SIZE]

    lines = [
        f"{tg_emoji('users', '👥')} <b>Foydalanuvchilar:</b> {total} (bazaviy: {len(SEED_USERS)}, saqlangan: {len(EXTRA_USERS)}, yangi: {len(new_rows)}) | {page + 1}/{total_pages}"
    ]
    for idx, (uid, handle, bal, is_base) in enumerate(chunk, start=page * USERS_PAGE_SIZE + 1):
        tag = " [baza]" if is_base else ""
        lines.append(f"{idx}. <code>{uid}</code> | {handle} — <b>{bal:,} so‘m</b>{tag}")

    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton("⬅️ Oldingi", callback_data=f"adm:users:{page - 1}"))
    if page + 1 < total_pages:
        nav.append(InlineKeyboardButton("Keyingi ➡️", callback_data=f"adm:users:{page + 1}"))
    return "\n".join(lines), InlineKeyboardMarkup([nav]) if nav else None


def get_sms_price_for_provider(provider: str, srv: str, country: str, base_price: float = 0.0) -> int:
    prov = (provider or "").lower()
    cnt = (country or "").lower()
    if prov in ("vaksms", "herosms") and cnt in ("uz", "40"):
        return UZB_FIXED_SMS_PRICE
    srv_l = (srv or "").lower()
    if srv_l in SMS_SERVICE_PRICES:
        return SMS_SERVICE_PRICES[srv_l]
    if cnt in SMS_FIXED_PRICES:
        return SMS_FIXED_PRICES[cnt]
    if base_price > 0:
        return max(1, int(round(base_price * (1.0 + SMS_MARKUP_PCT / 100.0))))
    return max(1, int(round(VAKSMS_TG_PRICE * (1.0 + SMS_MARKUP_PCT / 100.0))))


def apply_smm_markup(base_rate_1k: float) -> float:
    return float(math.ceil(float(base_rate_1k) * (1.0 + SMM_MARKUP_PCT / 100.0)))


def clear_user_steps(context: ContextTypes.DEFAULT_TYPE) -> None:
    for k in (
        "smm_step", "pay_step", "admin_step", "smm_link", "smm_svc_id",
        "smm_svc_name", "smm_rate_1k", "pubg_step", "pubg_pack",
        "sp_step", "sp_svc_id", "sp_svc_name", "sp_unit", "sp_price", "sp_link",
        "pending_order",
    ):
        context.user_data.pop(k, None)


def main_menu(user_id: int = 0) -> ReplyKeyboardMarkup:
    keyboard = [
        [KeyboardButton("🔥 Nakrutka (SMM)"), KeyboardButton("📱 Virtual nomer")],
        [KeyboardButton("⭐️ Stars va Premium"), KeyboardButton("🎮 PUBG UC")],
        [KeyboardButton("💰 Balans"), KeyboardButton("💳 Balansni to‘ldirish")],
        [KeyboardButton("🎁 Referal"), KeyboardButton("📦 Buyurtmalarim")],
        [KeyboardButton("📘 Qo‘llanma"), KeyboardButton("⚙️ Sozlamalar / Yordam")],
    ]
    if is_admin(user_id):
        keyboard.append([KeyboardButton("👑 Admin boshqaruvi"), KeyboardButton("👥 Foydalanuvchilar")])
        keyboard.append([KeyboardButton("🎨 Dizayn")])
    return ReplyKeyboardMarkup(keyboard, resize_keyboard=True)


def admin_menu_kb() -> InlineKeyboardMarkup:
    prov = get_active_sms_provider()
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("➕ Balans qo‘shish", callback_data="adm:addbal"),
            InlineKeyboardButton("➖ Balans kamaytirish", callback_data="adm:subbal"),
        ],
        [
            InlineKeyboardButton("👤 Admin qo‘shish", callback_data="adm:add_admin"),
            InlineKeyboardButton("🗑 Admin olish", callback_data="adm:del_admin"),
        ],
        [
            InlineKeyboardButton("📋 Adminlar ro‘yxati", callback_data="adm:admins"),
            InlineKeyboardButton("♻️ Admin 1M tiklash", callback_data="adm:reset1m"),
        ],
        [
            InlineKeyboardButton("📢 Broadcast xabar", callback_data="adm:broadcast"),
            InlineKeyboardButton("📊 Statistika", callback_data="adm:stats"),
        ],
        [InlineKeyboardButton("💼 Sayt balanslari", callback_data="adm:balances")],
        [
            InlineKeyboardButton(f"{'✅ ' if prov == 'vaksms' else ''}1 - Servis", callback_data="adm:sms:vaksms"),
            InlineKeyboardButton(f"{'✅ ' if prov == 'smstc' else ''}2 - Servis", callback_data="adm:sms:smstc"),
            InlineKeyboardButton(f"{'✅ ' if prov == 'herosms' else ''}3 - Servis", callback_data="adm:sms:herosms"),
        ],
        [InlineKeyboardButton("⬅️ Yopish", callback_data="close_menu")],
    ])


def order_confirm_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("✅ Tasdiqlash", callback_data="ord_confirm"),
            InlineKeyboardButton("❌ Bekor qilish", callback_data="ord_cancel"),
        ]
    ])


def build_pending_order_text(order: dict) -> str:
    return (
        f"{tg_emoji('warn', '⚠️')} <b>Buyurtmani tasdiqlang</b>\n"
        f"• Xizmat: <b>{order['name']}</b>\n"
        f"• Havola / ID: <code>{order['target']}</code>\n"
        f"• Miqdori: <b>{order['qty']}</b>\n"
        f"• Summa: <b>{order['cost']:,} so‘m</b>"
    )


def design_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("✏️ Banner matnini o‘zgartirish", callback_data="des:banner")],
        [
            InlineKeyboardButton("✨ Emoji", callback_data="des:emoji:✨"),
            InlineKeyboardButton("⚡ Emoji", callback_data="des:emoji:⚡"),
            InlineKeyboardButton("💎 Emoji", callback_data="des:emoji:💎"),
        ],
        [InlineKeyboardButton("⬅️ Yopish", callback_data="close_menu")],
    ])


def topup_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("💳 Checkout.uz orqali to‘ldirish", callback_data="pay:start")],
        [InlineKeyboardButton("⬅️ Yopish", callback_data="close_menu")],
    ])


def smm_platforms_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("Telegram", callback_data="smm_plat:telegram"),
            InlineKeyboardButton("Instagram", callback_data="smm_plat:instagram"),
        ],
        [InlineKeyboardButton("YouTube", callback_data="smm_plat:youtube")],
        [InlineKeyboardButton("⬅️ Yopish", callback_data="close_menu")],
    ])


def sms_services_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("Telegram", callback_data="sms_srv:tg"),
            InlineKeyboardButton("WhatsApp", callback_data="sms_srv:wa"),
        ],
        [InlineKeyboardButton("Google", callback_data="sms_srv:go")],
        [InlineKeyboardButton("⬅️ Yopish", callback_data="close_menu")],
    ])


def sms_tg_servers_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("1 - Servis", callback_data="sms_tg_srv:1")],
        [InlineKeyboardButton("2 - Servis", callback_data="sms_tg_srv:2")],
        [InlineKeyboardButton("3 - Servis", callback_data="sms_tg_srv:3")],
        [InlineKeyboardButton("⬅️ Orqaga", callback_data="sms_back")],
    ])


def sms_tg_vak_kb() -> InlineKeyboardMarkup:
    rows = []
    for it in VAK_TG_SERVICES:
        price = UZB_FIXED_SMS_PRICE if it["code"] == "uz" else usd_to_uzs_final(it["usd"])
        rows.append([
            InlineKeyboardButton(
                f"{it['flag']} {it['name']} — {price:,} so‘m -|- {it['count']} dona",
                callback_data=f"sms_tg1_buy:{it['code']}",
            )
        ])
    rows.append([InlineKeyboardButton("⬅️ Orqaga", callback_data="sms_srv:tg")])
    return InlineKeyboardMarkup(rows)


def sms_sections_kb(sections: dict[str, tuple[str, list[dict]]], cb_prefix: str, back_cb: str) -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(title, callback_data=f"{cb_prefix}:{key}")] for key, (title, _) in sections.items()]
    rows.append([InlineKeyboardButton("⬅️ Orqaga", callback_data=back_cb)])
    return InlineKeyboardMarkup(rows)


def sms_section_items_kb(
    sections: dict[str, tuple[str, list[dict]]],
    sec_key: str,
    buy_prefix: str,
    back_cb: str,
    provider: str,
) -> InlineKeyboardMarkup:
    _, items = sections.get(sec_key, ("", []))
    rows = []
    for idx, it in enumerate(items):
        if provider == "smstc":
            price = usd_to_uzs_final(it["usd"])
        else:
            price = UZB_FIXED_SMS_PRICE if it["code"] == "uz" else usd_to_uzs_final(it["price"])
        rows.append([
            InlineKeyboardButton(
                f"{it['flag']} {it['name']} — {price:,} so‘m -|- {it['count']} dona",
                callback_data=f"{buy_prefix}:{sec_key}:{idx}",
            )
        ])
    rows.append([InlineKeyboardButton("⬅️ Bo‘limlar", callback_data=back_cb)])
    return InlineKeyboardMarkup(rows)


def sms_countries_kb(srv: str) -> InlineKeyboardMarkup:
    prov = get_active_sms_provider()
    rows = [
        [
            InlineKeyboardButton(
                f"{label} — {get_sms_price_for_provider(prov, srv, code):,} so‘m",
                callback_data=f"sms_buy:{srv}:{code}",
            )
        ]
        for label, code in SMS_COUNTRIES
    ]
    rows.append([InlineKeyboardButton("⬅️ Orqaga", callback_data="sms_back")])
    return InlineKeyboardMarkup(rows)


def sms_active_kb(activation_id: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🔄 SMS kodni tekshirish", callback_data=f"sms_chk:{activation_id}"),
            InlineKeyboardButton("❌ Bekor qilish", callback_data=f"sms_cancel:{activation_id}"),
        ],
        [InlineKeyboardButton("⬅️ Yopish", callback_data="close_menu")],
    ])


def pubg_packs_kb() -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(f"{name} — {price:,} so‘m", callback_data=f"pubg_buy:{key}")]
        for key, (name, price) in PUBG_UC_PACKS.items()
    ]
    rows.append([InlineKeyboardButton("⬅️ Yopish", callback_data="close_menu")])
    return InlineKeyboardMarkup(rows)


def sp_main_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🎁 Gift olish", callback_data="sp_cat:gift")],
        [InlineKeyboardButton("🌟 Stars olish", callback_data="sp_cat:stars")],
        [InlineKeyboardButton("⭐️ Premium olish", callback_data="sp_cat:premium")],
        [InlineKeyboardButton("⬅️ Yopish", callback_data="close_menu")],
    ])


def sp_items_kb(cat: str) -> InlineKeyboardMarkup:
    rows = []
    for item in STARS_PREMIUM_CATALOG.get(cat, []):
        price = sp_item_price(item)
        suffix = "/1k" if item["unit"] == "1k" else ""
        rows.append([
            InlineKeyboardButton(
                f"{item['name']} — {price:,} so‘m{suffix}",
                callback_data=f"sp_buy:{cat}:{item['id']}",
            )
        ])
    rows.append([InlineKeyboardButton("⬅️ Orqaga", callback_data="sp_back")])
    return InlineKeyboardMarkup(rows)


def guide_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🔥 SMM qo‘llanma", callback_data="guide:smm"),
            InlineKeyboardButton("📱 Virtual nomer", callback_data="guide:sms"),
        ],
        [InlineKeyboardButton("⬅️ Yopish", callback_data="close_menu")],
    ])


def sub_required_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📢 Guruhga obuna bo‘lish", url=REQUIRED_CHAT_URL)],
        [InlineKeyboardButton("✅ Tekshirish", callback_data="check_sub")],
    ])


async def is_subscribed(bot, user_id: int) -> bool:
    if is_admin(user_id) or not REQUIRED_CHAT:
        return True
    try:
        member = await bot.get_chat_member(REQUIRED_CHAT, user_id)
        return member.status in ("member", "administrator", "creator")
    except Exception as exc:
        logger.warning("Obuna tekshirish xatosi (%s): %s", REQUIRED_CHAT, exc)
        return False


async def send_sub_prompt(update: Update) -> None:
    text = (
        f"{tg_emoji('warn', '❗️')} Botdan foydalanish uchun avval {REQUIRED_CHAT} guruhiga a’zo bo‘ling.\n\n"
        "Guruhga qo‘shilgach, <b>«✅ Tekshirish»</b> tugmasini bosing:"
    )
    if update.callback_query:
        try:
            await update.callback_query.edit_message_text(text, parse_mode="HTML", reply_markup=sub_required_kb())
        except Exception:
            await update.callback_query.message.reply_text(text, parse_mode="HTML", reply_markup=sub_required_kb())
    elif update.message:
        await update.message.reply_text(text, parse_mode="HTML", reply_markup=sub_required_kb())


def track_user(user, referrer_id: int = 0) -> None:
    if not user:
        return
    uname = f"@{user.username}" if user.username else ""
    now = int(time.time())
    with db:
        existing = db.execute("SELECT referrer_id FROM users WHERE user_id = ?", (user.id,)).fetchone()
        valid_ref = (
            referrer_id
            if (referrer_id and referrer_id != user.id and not existing)
            else (int(existing[0]) if existing else 0)
        )
        db.execute(
            """
            INSERT INTO users (user_id, username, first_name, referrer_id, ref_bonus_paid, last_seen)
            VALUES (?, ?, ?, ?, 0, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                username = excluded.username,
                first_name = excluded.first_name,
                last_seen = excluded.last_seen
            """,
            (user.id, uname, user.first_name or "", valid_ref, now),
        )
        db.execute("INSERT OR IGNORE INTO balances (user_id, balance) VALUES (?, 0)", (user.id,))


async def claim_referral_bonus_if_eligible(bot, user_id: int) -> None:
    if REF_BONUS_UZS <= 0:
        return
    row = db.execute("SELECT referrer_id, ref_bonus_paid FROM users WHERE user_id = ?", (user_id,)).fetchone()
    if not row:
        return
    ref_id, paid = int(row[0] or 0), int(row[1] or 0)
    if not ref_id or ref_id == user_id or paid:
        return
    with db:
        cur = db.execute(
            "UPDATE users SET ref_bonus_paid = 1 WHERE user_id = ? AND ref_bonus_paid = 0",
            (user_id,),
        )
        if cur.rowcount == 0:
            return
        db.execute(
            """
            INSERT INTO balances (user_id, balance) VALUES (?, ?)
            ON CONFLICT(user_id) DO UPDATE SET balance = balance + excluded.balance
            """,
            (ref_id, REF_BONUS_UZS),
        )
    try:
        await bot.send_message(
            ref_id,
            f"{tg_emoji('gift', '🎁')} Yangi referal tasdiqlandi! Balansingizga <b>+{REF_BONUS_UZS:,} so‘m</b> bonus qo‘shildi.",
            parse_mode="HTML",
        )
    except Exception:
        pass


def get_referral_stats(user_id: int) -> tuple[int, int]:
    cnt_row = db.execute("SELECT COUNT(*) FROM users WHERE referrer_id = ?", (user_id,)).fetchone()
    paid_row = db.execute(
        "SELECT COUNT(*) FROM users WHERE referrer_id = ? AND ref_bonus_paid = 1",
        (user_id,),
    ).fetchone()
    invited = int(cnt_row[0]) if cnt_row else 0
    earned = (int(paid_row[0]) if paid_row else 0) * REF_BONUS_UZS
    return invited, earned


def build_checkout_url(user_id: int, amount: int, invoice_id: str) -> str | None:
    if CHECKOUT_PAY_TEMPLATE:
        url = CHECKOUT_PAY_TEMPLATE
        for k, v in {
            "{shop_id}": CHECKOUT_SHOP_ID,
            "{amount}": str(amount),
            "{order_id}": invoice_id,
            "{invoice_id}": invoice_id,
            "{user_id}": str(user_id),
        }.items():
            url = url.replace(k, v)
        if url.startswith(("http://", "https://")):
            return url
    if CHECKOUT_PAY_URL:
        sep = "&" if "?" in CHECKOUT_PAY_URL else "?"
        return f"{CHECKOUT_PAY_URL}{sep}user_id={user_id}&amount={amount}&order_id={invoice_id}"
    return None


def _is_paid_payload(data: dict) -> tuple[bool, int, str]:
    data_obj = data.get("data") if isinstance(data.get("data"), dict) else {}
    payment = data.get("payment") if isinstance(data.get("payment"), dict) else {}
    tx_status = str(data_obj.get("status") or payment.get("_status") or payment.get("status") or "").lower()
    paid_at_val = data_obj.get("paid_at") if "paid_at" in data_obj else payment.get("paid_at")
    has_paid_at = paid_at_val not in (None, "", 0, "0", "null")
    raw_amt = data_obj.get("amount") or payment.get("_amount") or payment.get("amount") or data.get("amount") or 0
    try:
        amt = int(float(raw_amt))
    except Exception:
        amt = 0
    if tx_status in ("pending", "waiting", "created", "new", "cancel", "cancelled", "failed", "expired"):
        return False, amt, tx_status
    if tx_status in ("paid", "completed", "done", "confirmed") and has_paid_at:
        return True, amt, tx_status
    return False, amt, tx_status or "pending"


async def checkout_create_invoice(user_id: int, amount: int) -> tuple[str | None, str | None, str, dict[str, str]]:
    order_id = f"kenzo_{user_id}_{int(time.time())}"
    if CHECKOUT_API_URL and CHECKOUT_API_KEY:
        payload = {"amount": amount, "description": f"order_id:{order_id} | user_id:{user_id}"}
        if CHECKOUT_WEBHOOK_URL:
            payload["webhook_url"] = CHECKOUT_WEBHOOK_URL
        headers = {"Authorization": f"Bearer {CHECKOUT_API_KEY}", "Content-Type": "application/json"}
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(CHECKOUT_API_URL, json=payload, headers=headers, timeout=25) as resp:
                    text = (await resp.text()).strip()
                    if not text:
                        return None, None, f"HTTP {resp.status}", {}
                    data = json.loads(text)
                    if isinstance(data, dict):
                        data_obj = data.get("data") if isinstance(data.get("data"), dict) else {}
                        payment = data.get("payment") if isinstance(data.get("payment"), dict) else {}
                        inv_id = str(
                            payment.get("_id") or data_obj.get("id") or payment.get("id")
                            or data.get("invoice_id") or order_id
                        )
                        pay_url = (
                            payment.get("_url") or data_obj.get("url") or data_obj.get("pay_url")
                            or data.get("pay_url") or data.get("url")
                        )
                        return inv_id, str(pay_url) if pay_url else None, "OK", {}
        except Exception as exc:
            logger.exception("Checkout create xatosi")
            return None, None, str(exc), {}
    pay_url = build_checkout_url(user_id, amount, order_id)
    if pay_url:
        return order_id, pay_url, "OK", {}
    if CHECKOUT_API_KEY or CHECKOUT_SHOP_ID:
        return order_id, None, "WEBHOOK_ONLY", {}
    return None, None, "Checkout sozlanmagan", {}


async def checkout_check_status(invoice_id: str) -> tuple[bool, int, str]:
    if not CHECKOUT_API_KEY:
        return False, 0, "CHECKOUT_API_KEY yo‘q"
    headers = {"Authorization": f"Bearer {CHECKOUT_API_KEY}", "Content-Type": "application/json"}
    clean_id = str(invoice_id).strip()
    payload = {"id": int(clean_id)} if clean_id.isdigit() else {"uuid": clean_id, "invoice_id": clean_id}
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(CHECKOUT_STATUS_URL, json=payload, headers=headers, timeout=20) as resp:
                text = (await resp.text()).strip()
                data = json.loads(text) if text else {}
    except Exception as exc:
        return False, 0, str(exc)
    if not isinstance(data, dict):
        return False, 0, "Noto‘g‘ri javob"
    return _is_paid_payload(data)


def mark_payment_paid(invoice_id: str, ext_id: str | None = None) -> tuple[bool, int, int]:
    invoice_id = (invoice_id or "").strip()
    ext_id = (ext_id or "").strip()
    with db:
        if ext_id and db.execute("SELECT 1 FROM paid_external_ids WHERE ext_id = ?", (ext_id,)).fetchone():
            return False, 0, 0
        row = db.execute("SELECT user_id, amount, status FROM payments WHERE invoice_id = ?", (invoice_id,)).fetchone()
        if not row:
            return False, 0, 0
        uid, amt, status = int(row[0]), int(row[1]), str(row[2])
        if status == "PAID" or amt <= 0:
            return False, uid, amt
        cur = db.execute(
            "UPDATE payments SET status = 'PAID', paid_at = ? WHERE invoice_id = ? AND status = 'PENDING'",
            (int(time.time()), invoice_id),
        )
        if cur.rowcount == 0:
            return False, uid, amt
        if ext_id:
            db.execute(
                "INSERT OR IGNORE INTO paid_external_ids (ext_id, invoice_id, paid_at) VALUES (?, ?, ?)",
                (ext_id, invoice_id, int(time.time())),
            )
        db.execute(
            """
            INSERT INTO balances (user_id, balance) VALUES (?, ?)
            ON CONFLICT(user_id) DO UPDATE SET balance = balance + excluded.balance
            """,
            (uid, amt),
        )
        return True, uid, amt


async def vak_get(endpoint: str, params: dict) -> dict:
    if not VAKSMS_API_KEY:
        return {"error": "VAKSMS_API_KEY sozlanmagan"}
    url = f"{VAKSMS_API_URL.rstrip('/')}/{endpoint.lstrip('/')}/"
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, params={"apiKey": VAKSMS_API_KEY, **params}, timeout=25) as resp:
                text = await resp.text()
                parsed = await resp.json(content_type=None)
                return parsed if isinstance(parsed, dict) else {"raw": text}
    except Exception as exc:
        logger.exception("VakSMS xatosi")
        return {"error": str(exc)}


async def vak_get_number(srv: str, country: str) -> tuple[str | None, str | None, int, str]:
    res = await vak_get("getNumber", {"service": SMS_SERVICE_MAP.get(srv, srv), "country": country})
    if "error" in res:
        return None, None, 0, str(res["error"])
    act_id = res.get("idNum") or res.get("id")
    phone = res.get("tel") or res.get("phone")
    try:
        base_price = float(res.get("price") or 0.0)
    except Exception:
        base_price = 0.0
    charged = get_sms_price_for_provider("vaksms", srv, country, base_price)
    return (str(act_id), str(phone), charged, "OK") if (act_id and phone) else (None, None, charged, str(res))


async def vak_get_sms(activation_id: str) -> str | None:
    res = await vak_get("getSmsCode", {"idNum": activation_id})
    code = res.get("smsCode") or res.get("code")
    return str(code).strip() if code else None


async def vak_set_status(activation_id: str, status: str) -> dict:
    return await vak_get("setStatus", {"idNum": activation_id, "status": status})


async def hero_request(params: dict) -> str:
    if not HEROSMS_API_KEY:
        return "ERROR:HEROSMS_API_KEY sozlanmagan"
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(HEROSMS_API_URL, params={"api_key": HEROSMS_API_KEY, **params}, timeout=25) as resp:
                return (await resp.text()).strip()
    except Exception as exc:
        return f"ERROR:{exc}"


async def hero_get_number(srv: str, country: str) -> tuple[str | None, str | None, int, str]:
    charged = get_sms_price_for_provider("herosms", srv, country, 0.0)
    cid = HEROSMS_COUNTRY_MAP.get(country, country)
    res = await hero_request({"action": "getNumber", "service": srv, "country": cid})
    if res.startswith("ACCESS_NUMBER:"):
        parts = res.split(":")
        if len(parts) >= 3:
            return f"hero_{parts[1]}", parts[2], charged, "OK"
    return None, None, charged, res


async def hero_get_sms(activation_id: str) -> str | None:
    res = await hero_request({"action": "getStatus", "id": activation_id.replace("hero_", "", 1)})
    return res.split(":", 1)[1].strip() if res.startswith("STATUS_OK:") else None


async def hero_cancel(activation_id: str) -> str:
    return await hero_request({"action": "setStatus", "id": activation_id.replace("hero_", "", 1), "status": "8"})


async def smstc_request(params: dict) -> str:
    if not SMSTC_API_KEY:
        return "ERROR:SMSTC_API_KEY sozlanmagan"
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(SMSTC_API_URL, params={"api_key": SMSTC_API_KEY, **params}, timeout=25) as resp:
                return (await resp.text()).strip()
    except Exception as exc:
        return f"ERROR:{exc}"


async def smstc_get_number(srv: str, country: str) -> tuple[str | None, str | None, int, str]:
    charged = get_sms_price_for_provider("smstc", srv, country, 0.0)
    cid = SMSTC_COUNTRY_MAP.get(country, country)
    res = await smstc_request({"action": "getNumber", "service": srv, "country": cid})
    if res.startswith("ACCESS_NUMBER:"):
        parts = res.split(":")
        if len(parts) >= 3:
            return f"smstc_{parts[1]}", parts[2], charged, "OK"
    return None, None, charged, res


async def smstc_get_sms(activation_id: str) -> str | None:
    res = await smstc_request({"action": "getStatus", "id": activation_id.replace("smstc_", "", 1)})
    return res.split(":", 1)[1].strip() if res.startswith("STATUS_OK:") else None


async def smstc_cancel(activation_id: str) -> str:
    return await smstc_request({"action": "setStatus", "id": activation_id.replace("smstc_", "", 1), "status": "8"})


async def dispatch_get_number(srv: str, country: str) -> tuple[str | None, str | None, int, str]:
    prov = get_active_sms_provider()
    if prov == "herosms":
        return await hero_get_number(srv, country)
    if prov == "smstc":
        return await smstc_get_number(srv, country)
    return await vak_get_number(srv, country)


async def dispatch_get_sms(activation_id: str) -> str | None:
    if activation_id.startswith("hero_"):
        return await hero_get_sms(activation_id)
    if activation_id.startswith("smstc_"):
        return await smstc_get_sms(activation_id)
    return await vak_get_sms(activation_id)


async def dispatch_cancel(activation_id: str) -> None:
    if activation_id.startswith("hero_"):
        await hero_cancel(activation_id)
    elif activation_id.startswith("smstc_"):
        await smstc_cancel(activation_id)
    else:
        await vak_set_status(activation_id, "end")


async def fetch_provider_balances() -> list[str]:
    lines = []

    if SMM_API_KEY:
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(SMM_API_URL, data={"key": SMM_API_KEY, "action": "balance"}, timeout=15) as resp:
                    data = json.loads((await resp.text()).strip() or "{}")
                    curr = str(data.get("currency") or "RUB").strip()
                    lines.append(f"• TopSMM: <b>{data.get('balance')} {curr}</b>".strip())
        except Exception as exc:
            lines.append(f"• TopSMM: <code>{exc}</code>")
    else:
        lines.append("• TopSMM: <i>kalit yo‘q</i>")

    if VAKSMS_API_KEY:
        res = await vak_get("getBalance", {})
        if "error" in res:
            lines.append(f"• Vak-SMS: <code>{res['error']}</code>")
        else:
            bal = res.get("balance", res.get("bal", "N/A"))
            lines.append(f"• Vak-SMS: <b>{bal}</b>")
    else:
        lines.append("• Vak-SMS: <i>kalit yo‘q</i>")

    if SMSTC_API_KEY:
        res = (await smstc_request({"action": "getBalance"})).strip()
        if res.startswith("ACCESS_BALANCE:"):
            lines.append(f"• SMS.TC: <b>{res.split(':', 1)[1].strip()}</b>")
        else:
            lines.append(f"• SMS.TC: <code>{res}</code>")
    else:
        lines.append("• SMS.TC: <i>kalit yo‘q</i>")

    if HEROSMS_API_KEY:
        res = (await hero_request({"action": "getBalance"})).strip()
        if res.startswith("ACCESS_BALANCE:"):
            lines.append(f"• HeroSMS: <b>{res.split(':', 1)[1].strip()}</b>")
        else:
            lines.append(f"• HeroSMS: <code>{res}</code>")
    else:
        lines.append("• HeroSMS: <i>kalit yo‘q</i>")

    return lines


async def smm_get_services() -> list[dict]:
    global services_cache
    if not SMM_API_KEY:
        return []
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(SMM_API_URL, data={"key": SMM_API_KEY, "action": "services"}, timeout=25) as resp:
                data = await resp.json(content_type=None)
                if isinstance(data, list):
                    services_cache = data
                    return data
    except Exception:
        pass
    return services_cache


def select_balanced_services(all_services: list[dict], plat: str) -> list[dict]:
    return DEFAULT_SMM_PRESETS.get(plat.lower(), [])


def calc_rate_1k(svc: dict) -> float | None:
    try:
        raw_rate = float(svc.get("rate", 0))
        if raw_rate > 0:
            return apply_smm_markup(raw_rate)
    except Exception:
        pass
    return None


async def smm_create_order(service_id: str, link: str, quantity: int) -> dict:
    if not SMM_API_KEY:
        return {"error": "SMM_API_KEY sozlanmagan"}
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(
                SMM_API_URL,
                data={"key": SMM_API_KEY, "action": "add", "service": service_id, "link": link, "quantity": quantity},
                timeout=25,
            ) as resp:
                data = await resp.json(content_type=None)
                return data if isinstance(data, dict) else {"error": "Noto‘g‘ri javob"}
    except Exception as exc:
        return {"error": str(exc)}


async def smm_order_status(order_id: str) -> dict:
    if not SMM_API_KEY:
        return {}
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(
                SMM_API_URL,
                data={"key": SMM_API_KEY, "action": "status", "order": order_id},
                timeout=20,
            ) as resp:
                data = await resp.json(content_type=None)
                return data if isinstance(data, dict) else {}
    except Exception:
        return {}


async def poll_smm_orders_loop(bot) -> None:
    while True:
        try:
            rows = db.execute(
                "SELECT id, user_id, external_order_id, service_name, quantity, cost FROM smm_orders WHERE notified = 0"
            ).fetchall()
            for row_id, uid, ext_oid, svc_name, qty, cost in rows:
                info = await smm_order_status(str(ext_oid))
                status = str(info.get("status", "")).strip().lower()
                if status in ("completed", "done", "finished", "partial"):
                    with db:
                        db.execute("UPDATE smm_orders SET status = ?, notified = 1 WHERE id = ?", (status.upper(), row_id))
                    try:
                        await bot.send_message(
                            int(uid),
                            f"{tg_emoji('ok', '✅')} <b>Buyurtma bajarildi</b>\n"
                            f"• Buyurtma raqami: <code>#{ext_oid}</code>\n"
                            f"• Xizmat: <b>{svc_name}</b>\n"
                            f"• Miqdor: <b>{qty}</b>\n"
                            f"• Summa: <b>{int(cost):,} so‘m</b>",
                            parse_mode="HTML",
                        )
                    except Exception:
                        pass
        except Exception as exc:
            logger.warning("SMM status poll xatosi: %s", exc)
        await asyncio.sleep(45)


def format_smm_order_receipt(oid: str, svc_name: str, qty: int, cost: int) -> str:
    return (
        f"{tg_emoji('ok', '✅')} <b>Buyurtma yuborildi!</b>\n"
        f"• Buyurtma raqami: <code>#{oid}</code>\n"
        f"• Miqdori: <b>{qty}</b>\n"
        f"• Nomi: <b>{svc_name}</b>\n"
        f"• Yechilgan summa: <b>{cost:,} so‘m</b>"
    )


async def send_welcome(target_msg, user) -> None:
    ensure_admin_balance(user.id)
    bal = get_balance(user.id)
    banner = get_setting("banner", "Kenzo Smm — tezkor servis boti")
    await target_msg.reply_text(
        f"{tg_emoji('sparkle', '✨')} <b>{banner}</b>\n"
        f"👤 {user.first_name} | 🆔 <code>{user.id}</code>\n"
        f"{tg_emoji('money', '💰')} Balans: <b>{bal:,} so‘m</b>\n\nKerakli bo‘limni tanlang:",
        parse_mode="HTML",
        reply_markup=main_menu(user.id),
    )


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    clear_user_steps(context)
    user = update.effective_user
    ref_id = 0
    if context.args and context.args[0].startswith("ref_") and context.args[0][4:].isdigit():
        ref_id = int(context.args[0][4:])
    track_user(user, referrer_id=ref_id)
    if not await is_subscribed(context.bot, user.id):
        await send_sub_prompt(update)
        return
    await claim_referral_bonus_if_eligible(context.bot, user.id)
    await send_welcome(update.message, user)


async def admin_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    uid = update.effective_user.id
    if not is_admin(uid):
        return
    ensure_admin_balance(uid)
    base_cnt, new_users, total_db = get_users_stats_since_baseline()
    await update.message.reply_text(
        f"{tg_emoji('crown', '👨‍💻')} <b>Admin panel (@kenzosmmbot)</b>\n"
        f"• Bosh admin: <b>{ADMIN_USERNAME}</b>\n"
        f"• Faol SMS server: <b>{get_active_sms_provider().upper()}</b>\n"
        f"• Bazaviy: <b>{base_cnt}</b> | Saqlangan: <b>{len(EXTRA_USERS)}</b> | Yangi: <b>{new_users}</b> | Jami: <b>{total_db}</b>",
        parse_mode="HTML",
        reply_markup=admin_menu_kb(),
    )


async def addbal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id) or len(context.args) != 2:
        return
    new_bal = adjust_balance(int(context.args[0]), int(context.args[1]))
    await update.message.reply_text(f"{tg_emoji('ok', '✅')} Yangi balans: <b>{new_bal:,} so‘m</b>", parse_mode="HTML")


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    track_user(user)
    if not await is_subscribed(context.bot, user.id):
        await send_sub_prompt(update)
        return
    await claim_referral_bonus_if_eligible(context.bot, user.id)
    ensure_admin_balance(user.id)
    msg = (update.message.text or "").strip()

    if msg in MAIN_MENU_BUTTONS:
        clear_user_steps(context)

    admin_step = context.user_data.get("admin_step")
    if is_admin(user.id) and admin_step in ("addbal", "subbal"):
        context.user_data.pop("admin_step", None)
        parts = msg.split()
        if len(parts) != 2 or not parts[0].isdigit() or not parts[1].lstrip("-").isdigit():
            await update.message.reply_text(f"{tg_emoji('warn', '⚠️')} Format: <code>user_id summa</code>", parse_mode="HTML")
            return
        uid, amt = int(parts[0]), int(parts[1])
        delta = abs(amt) if admin_step == "addbal" else -abs(amt)
        new_bal = adjust_balance(uid, delta)
        await update.message.reply_text(f"{tg_emoji('ok', '✅')} <code>{uid}</code> -> <b>{new_bal:,} so‘m</b>", parse_mode="HTML")
        return

    if is_admin(user.id) and admin_step == "add_admin":
        context.user_data.pop("admin_step", None)
        if not msg.isdigit():
            await update.message.reply_text(f"{tg_emoji('warn', '⚠️')} Raqamli ID yuboring.", parse_mode="HTML")
            return
        add_admin_id(int(msg), user.id)
        await update.message.reply_text(f"{tg_emoji('ok', '✅')} Admin qo‘shildi: <code>{msg}</code>", parse_mode="HTML")
        return

    if is_admin(user.id) and admin_step == "del_admin":
        context.user_data.pop("admin_step", None)
        if not msg.isdigit():
            await update.message.reply_text(f"{tg_emoji('warn', '⚠️')} Raqamli ID yuboring.", parse_mode="HTML")
            return
        ok = remove_admin_id(int(msg))
        await update.message.reply_text("🗑 Admin olib tashlandi." if ok else "⚠️ Bosh adminni olib bo‘lmaydi.")
        return

    if is_admin(user.id) and admin_step == "banner":
        context.user_data.pop("admin_step", None)
        set_setting("banner", msg)
        await update.message.reply_text(f"{tg_emoji('ok', '✅')} Banner saqlandi.", parse_mode="HTML")
        return

    if is_admin(user.id) and admin_step == "broadcast":
        context.user_data.pop("admin_step", None)
        rows = db.execute("SELECT user_id FROM users").fetchall()
        sent = 0
        for (uid,) in rows:
            try:
                await context.bot.send_message(uid, msg, parse_mode="HTML")
                sent += 1
            except Exception:
                pass
        await update.message.reply_text(f"📢 Yuborildi: <b>{sent}</b> ta user.", parse_mode="HTML")
        return

    if context.user_data.get("pay_step") == "amount":
        if not msg.isdigit() or int(msg) < CHECKOUT_MIN_AMOUNT:
            await update.message.reply_text(f"{tg_emoji('warn', '⚠️')} Kamida <b>{CHECKOUT_MIN_AMOUNT:,} so‘m</b>.", parse_mode="HTML")
            return
        amount = int(msg)
        context.user_data.pop("pay_step", None)
        inv_id, pay_url, info, _ = await checkout_create_invoice(user.id, amount)
        if not inv_id and info != "WEBHOOK_ONLY":
            await update.message.reply_text(f"{tg_emoji('warn', '⚠️')} Xato: <code>{info}</code>", parse_mode="HTML")
            return
        with db:
            db.execute(
                "INSERT OR IGNORE INTO payments (invoice_id, user_id, amount, status, created_at) VALUES (?, ?, ?, 'PENDING', ?)",
                (inv_id, user.id, amount, int(time.time())),
            )
        kb_rows = []
        if pay_url:
            kb_rows.append([InlineKeyboardButton("🌐 To‘lov sahifasi", url=pay_url)])
        if inv_id and CHECKOUT_API_KEY:
            kb_rows.append([InlineKeyboardButton("🔄 Tekshirish", callback_data=f"pay_chk:{inv_id}")])
        kb_rows.append([InlineKeyboardButton("⬅️ Yopish", callback_data="close_menu")])
        await update.message.reply_text(
            f"{tg_emoji('card', '💳')} ID: <code>{inv_id}</code> | <b>{amount:,} so‘m</b>",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(kb_rows),
        )
        return

    if context.user_data.get("pubg_step") == "player_id":
        pack_key = context.user_data.pop("pubg_pack", "")
        context.user_data.pop("pubg_step", None)
        if not msg.isdigit() or len(msg) < 6:
            await update.message.reply_text(f"{tg_emoji('warn', '⚠️')} To‘g‘ri Player ID yuboring.", parse_mode="HTML")
            return
        pack_name, price = PUBG_UC_PACKS[pack_key]
        order = {
            "kind": "pubg",
            "pack_key": pack_key,
            "name": pack_name,
            "target": msg,
            "qty": 1,
            "cost": price,
        }
        context.user_data["pending_order"] = order
        await update.message.reply_text(build_pending_order_text(order), parse_mode="HTML", reply_markup=order_confirm_kb())
        return

    if context.user_data.get("sp_step") == "link":
        context.user_data["sp_link"] = msg
        context.user_data["sp_step"] = "qty_each" if context.user_data.get("sp_unit") == "each" else "qty_1k"
        await update.message.reply_text("🔢 Miqdorni kiriting:")
        return

    if context.user_data.get("sp_step") in ("qty_each", "qty_1k"):
        if not msg.isdigit() or int(msg) < 1:
            await update.message.reply_text(f"{tg_emoji('warn', '⚠️')} Musbat son kiriting.", parse_mode="HTML")
            return
        qty = int(msg)
        step = context.user_data.pop("sp_step", "")
        svc_id = str(context.user_data.get("sp_svc_id", ""))
        svc_name = str(context.user_data.get("sp_svc_name", ""))
        base_price = int(context.user_data.get("sp_price", 0))
        link = str(context.user_data.get("sp_link", ""))
        cost = base_price * qty if step == "qty_each" else max(1, math.ceil((base_price * qty) / 1000.0))
        order = {
            "kind": "sp",
            "svc_id": svc_id,
            "name": svc_name,
            "target": link,
            "qty": qty,
            "cost": cost,
        }
        context.user_data["pending_order"] = order
        await update.message.reply_text(build_pending_order_text(order), parse_mode="HTML", reply_markup=order_confirm_kb())
        return

    if context.user_data.get("smm_step") == "link":
        context.user_data["smm_link"] = msg
        context.user_data["smm_step"] = "qty"
        await update.message.reply_text("🔢 Miqdorni kiriting (kamida 10):")
        return

    if context.user_data.get("smm_step") == "qty":
        if not msg.isdigit() or int(msg) < 10:
            await update.message.reply_text(f"{tg_emoji('warn', '⚠️')} Kamida 10 kiriting.", parse_mode="HTML")
            return
        qty = int(msg)
        svc_id = str(context.user_data.get("smm_svc_id", ""))
        svc_name = str(context.user_data.get("smm_svc_name", ""))
        rate_1k = float(context.user_data.get("smm_rate_1k", 0))
        link = str(context.user_data.get("smm_link", ""))
        context.user_data.pop("smm_step", None)
        cost = max(1, math.ceil((qty * rate_1k) / 1000.0))
        order = {
            "kind": "smm",
            "svc_id": svc_id,
            "name": svc_name,
            "target": link,
            "qty": qty,
            "cost": cost,
        }
        context.user_data["pending_order"] = order
        await update.message.reply_text(build_pending_order_text(order), parse_mode="HTML", reply_markup=order_confirm_kb())
        return

    if msg == "👑 Admin boshqaruvi" and is_admin(user.id):
        await update.message.reply_text(f"{tg_emoji('crown', '👑')} <b>Admin boshqaruvi</b>", parse_mode="HTML", reply_markup=admin_menu_kb())
    elif msg == "👥 Foydalanuvchilar" and is_admin(user.id):
        text, kb = render_users_page(0)
        await update.message.reply_text(text, parse_mode="HTML", reply_markup=kb)
    elif msg == "🎨 Dizayn" and is_admin(user.id):
        await update.message.reply_text(f"{tg_emoji('palette', '🎨')} Banner: {get_setting('banner', '')}", parse_mode="HTML", reply_markup=design_menu_kb())
    elif msg == "🔥 Nakrutka (SMM)":
        await update.message.reply_text(f"{tg_emoji('fire', '🔥')} Platformani tanlang:", parse_mode="HTML", reply_markup=smm_platforms_kb())
    elif msg == "📱 Virtual nomer":
        await update.message.reply_text(f"{tg_emoji('phone', '📱')} Servisni tanlang:", parse_mode="HTML", reply_markup=sms_services_kb())
    elif msg == "⭐️ Stars va Premium":
        await update.message.reply_text(f"{tg_emoji('star', '⭐️')} Bo‘limni tanlang:", parse_mode="HTML", reply_markup=sp_main_kb())
    elif msg == "🎮 PUBG UC":
        await update.message.reply_text(f"{tg_emoji('gamepad', '🎮')} Paketni tanlang:", parse_mode="HTML", reply_markup=pubg_packs_kb())
    elif msg == "💰 Balans":
        await update.message.reply_text(f"{tg_emoji('money', '💰')} Balans: <b>{get_balance(user.id):,} so‘m</b>", parse_mode="HTML")
    elif msg == "💳 Balansni to‘ldirish":
        await update.message.reply_text(f"{tg_emoji('card', '💳')} Admin: {ADMIN_USERNAME}", parse_mode="HTML", reply_markup=topup_kb())
    elif msg == "🎁 Referal":
        bot_username = (await context.bot.get_me()).username or ""
        invited, earned = get_referral_stats(user.id)
        await update.message.reply_text(
            f"{tg_emoji('gift', '🎁')} Taklif: <b>{invited}</b> | Topilgan: <b>{earned:,} so‘m</b>\n<code>https://t.me/{bot_username}?start=ref_{user.id}</code>",
            parse_mode="HTML",
        )
    elif msg == "📦 Buyurtmalarim":
        sms_rows = db.execute(
            "SELECT service, phone, charged_cost, status FROM sms_orders WHERE user_id = ? ORDER BY id DESC LIMIT 5",
            (user.id,),
        ).fetchall()
        lines = [f"• {tg_emoji('phone', '📱')} {s.upper()} <code>{p}</code> ({c:,} so‘m, {st})" for s, p, c, st in sms_rows]
        lines.extend(f"• {x}" for x in orders.get(user.id, [])[-5:])
        await update.message.reply_text(f"{tg_emoji('box', '📦')} Bo‘sh." if not lines else "\n".join(lines), parse_mode="HTML")
    elif msg == "📘 Qo‘llanma":
        await update.message.reply_text(f"{tg_emoji('book', '📘')} Qo‘llanma", parse_mode="HTML", reply_markup=guide_kb())
    elif msg == "⚙️ Sozlamalar / Yordam":
        await update.message.reply_text(f"{tg_emoji('gear', '⚙️')} Admin: {ADMIN_USERNAME}", parse_mode="HTML")


async def handle_callbacks(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    data = query.data
    user = query.from_user
    user_id = user.id

    if data == "check_sub":
        if await is_subscribed(context.bot, user_id):
            track_user(user)
            await claim_referral_bonus_if_eligible(context.bot, user_id)
            await query.answer("✅ Obuna tasdiqlandi!")
            try:
                await query.message.delete()
            except Exception:
                pass
            await send_welcome(query.message, user)
        else:
            await query.answer(f"❗️ {REQUIRED_CHAT} ga a’zo bo‘ling!", show_alert=True)
        return

    await query.answer()
    if not await is_subscribed(context.bot, user_id):
        await send_sub_prompt(update)
        return

    if data == "close_menu":
        clear_user_steps(context)
        await query.message.delete()
    elif data == "ord_cancel":
        context.user_data.pop("pending_order", None)
        await query.edit_message_text("❌ Buyurtma bekor qilindi.")
    elif data == "ord_confirm":
        order = context.user_data.pop("pending_order", None)
        if not order:
            await query.edit_message_text("⚠️ Tasdiqlanadigan buyurtma topilmadi.")
            return
        cost = int(order["cost"])
        bal = get_balance(user_id)
        if bal < cost:
            await query.edit_message_text(f"❌ Balans yetarli emas! Kerak: <b>{cost:,} so‘m</b>", parse_mode="HTML")
            return

        if order["kind"] == "pubg":
            set_balance(user_id, bal - cost)
            with db:
                cur = db.execute(
                    "INSERT INTO pubg_orders (user_id, pack_key, pack_name, player_id, price, status, created_at) VALUES (?, ?, ?, ?, ?, 'PENDING', ?)",
                    (user_id, order["pack_key"], order["name"], order["target"], cost, int(time.time())),
                )
                oid = str(cur.lastrowid)
            await query.edit_message_text(format_smm_order_receipt(oid, order["name"], 1, cost), parse_mode="HTML")
            return

        res = await smm_create_order(order["svc_id"], order["target"], int(order["qty"]))
        if "error" in res:
            await query.edit_message_text(f"{tg_emoji('warn', '⚠️')} Xato: <code>{res['error']}</code>", parse_mode="HTML")
            return
        set_balance(user_id, bal - cost)
        oid = str(res.get("order", "N/A"))
        orders.setdefault(user_id, []).append(f"#{oid} | {order['name']} | {order['qty']} | -{cost:,}")
        with db:
            db.execute(
                "INSERT INTO smm_orders (user_id, external_order_id, service_name, quantity, cost, status, notified, created_at) VALUES (?, ?, ?, ?, ?, 'PENDING', 0, ?)",
                (user_id, oid, order["name"], int(order["qty"]), cost, int(time.time())),
            )
        await query.edit_message_text(format_smm_order_receipt(oid, order["name"], int(order["qty"]), cost), parse_mode="HTML")
    elif data.startswith(("adm:", "des:")):
        if not is_admin(user_id):
            return
        if data == "adm:addbal":
            context.user_data["admin_step"] = "addbal"
            await query.edit_message_text("➕ <code>user_id summa</code> yuboring:", parse_mode="HTML")
        elif data == "adm:subbal":
            context.user_data["admin_step"] = "subbal"
            await query.edit_message_text("➖ <code>user_id summa</code> yuboring:", parse_mode="HTML")
        elif data == "adm:add_admin":
            context.user_data["admin_step"] = "add_admin"
            await query.edit_message_text("👤 Yangi admin ID yuboring:", parse_mode="HTML")
        elif data == "adm:del_admin":
            context.user_data["admin_step"] = "del_admin"
            await query.edit_message_text("🗑 Olib tashlanadigan admin ID yuboring:", parse_mode="HTML")
        elif data == "adm:admins":
            rows = db.execute("SELECT user_id FROM admins ORDER BY user_id ASC").fetchall()
            lines = ["📋 <b>Adminlar:</b>"] + [f"• <code>{aid}</code>{' (Bosh)' if is_owner(int(aid)) else ''}" for (aid,) in rows]
            await query.edit_message_text("\n".join(lines), parse_mode="HTML", reply_markup=admin_menu_kb())
        elif data.startswith("adm:users:"):
            text, kb = render_users_page(int(data.split(":", 2)[2]))
            await query.edit_message_text(text, parse_mode="HTML", reply_markup=kb)
        elif data == "adm:reset1m":
            set_balance(user_id, ADMIN_FLOOR_BALANCE)
            await query.edit_message_text("♻️ 1,000,000 so‘m tiklandi.")
        elif data == "adm:broadcast":
            context.user_data["admin_step"] = "broadcast"
            await query.edit_message_text("📢 Xabar matnini yuboring:")
        elif data == "adm:stats":
            base_cnt, new_users, total_db = get_users_stats_since_baseline()
            paid_cnt = db.execute("SELECT COUNT(*) FROM payments WHERE status = 'PAID'").fetchone()[0]
            sms_cnt = db.execute("SELECT COUNT(*) FROM sms_orders").fetchone()[0]
            await query.edit_message_text(
                f"📊 Bazaviy: <b>{base_cnt}</b> | Saqlangan: <b>{len(EXTRA_USERS)}</b> | Yangi: <b>{new_users}</b> | Jami: <b>{total_db}</b>\nTo‘lovlar: <b>{paid_cnt}</b> | SMS: <b>{sms_cnt}</b>",
                parse_mode="HTML",
            )
        elif data == "adm:balances":
            lines = await fetch_provider_balances()
            await query.edit_message_text("💼 <b>Sayt balanslari</b>\n" + "\n".join(lines), parse_mode="HTML", reply_markup=admin_menu_kb())
        elif data.startswith("adm:sms:"):
            prov = data.split(":", 2)[2]
            set_setting("sms_provider", prov)
            await query.edit_message_text(f"✅ SMS server: <b>{prov.upper()}</b>", parse_mode="HTML", reply_markup=admin_menu_kb())
        elif data == "des:banner":
            context.user_data["admin_step"] = "banner"
            await query.edit_message_text("✏️ Yangi banner:")
        elif data.startswith("des:emoji:"):
            set_setting("theme_emoji", data.split(":", 2)[2])
            await query.edit_message_text("✅ Emoji yangilandi.")
    elif data == "pay:start":
        context.user_data["pay_step"] = "amount"
        await query.edit_message_text(f"💳 Kamida <b>{CHECKOUT_MIN_AMOUNT:,} so‘m</b>:", parse_mode="HTML")
    elif data.startswith("pay_chk:"):
        inv_id = data.split(":", 1)[1]
        paid, api_amt, api_status = await checkout_check_status(inv_id)
        if paid:
            credited, _, amt = mark_payment_paid(inv_id, ext_id=inv_id)
            await query.edit_message_text(f"✅ Tasdiqlandi! +<b>{api_amt or amt:,} so‘m</b>" if credited else "✅ Tasdiqlangan.", parse_mode="HTML")
        else:
            await query.edit_message_text(f"⏳ Holat: <code>{api_status}</code>", parse_mode="HTML")
    elif data.startswith("pubg_buy:"):
        key = data.split(":", 1)[1]
        name, price = PUBG_UC_PACKS[key]
        context.user_data["pubg_pack"] = key
        context.user_data["pubg_step"] = "player_id"
        await query.edit_message_text(f"🎮 <b>{name}</b> — <b>{price:,} so‘m</b>\nPlayer ID yuboring:", parse_mode="HTML")
    elif data == "sp_back":
        await query.edit_message_text("⭐️ Bo‘limni tanlang:", reply_markup=sp_main_kb())
    elif data.startswith("sp_cat:"):
        cat = data.split(":", 1)[1]
        await query.edit_message_text(f"<b>{cat.upper()}</b>", parse_mode="HTML", reply_markup=sp_items_kb(cat))
    elif data.startswith("sp_buy:"):
        _, cat, sid = data.split(":", 2)
        item = next(x for x in STARS_PREMIUM_CATALOG[cat] if x["id"] == sid)
        context.user_data.update({
            "sp_svc_id": item["id"],
            "sp_svc_name": item["name"],
            "sp_unit": item["unit"],
            "sp_price": sp_item_price(item),
            "sp_step": "link",
        })
        await query.edit_message_text(f"{item['name']}\n<code>@username</code> yoki havola yuboring:", parse_mode="HTML")
    elif data == "sms_back":
        await query.edit_message_text(f"{tg_emoji('phone', '📱')} Servisni tanlang:", parse_mode="HTML", reply_markup=sms_services_kb())
    elif data == "sms_srv:tg":
        await query.edit_message_text(f"{tg_emoji('phone', '📱')} <b>Telegram</b>\nServisni tanlang:", parse_mode="HTML", reply_markup=sms_tg_servers_kb())
    elif data == "sms_tg_srv:1":
        await query.edit_message_text(f"{tg_emoji('phone', '📱')} <b>1 - Servis</b>", parse_mode="HTML", reply_markup=sms_tg_vak_kb())
    elif data == "sms_tg_srv:2":
        await query.edit_message_text(
            f"{tg_emoji('phone', '📱')} <b>2 - Servis</b>",
            parse_mode="HTML",
            reply_markup=sms_sections_kb(SMSTC_TG_SECTIONS, "sms_tg2_sec", "sms_srv:tg"),
        )
    elif data == "sms_tg_srv:3":
        await query.edit_message_text(
            f"{tg_emoji('phone', '📱')} <b>3 - Servis</b>",
            parse_mode="HTML",
            reply_markup=sms_sections_kb(HERO_TG_SECTIONS, "sms_tg3_sec", "sms_srv:tg"),
        )
    elif data.startswith("sms_tg2_sec:"):
        sec_key = data.split(":", 1)[1]
        title, _ = SMSTC_TG_SECTIONS[sec_key]
        await query.edit_message_text(
            f"<b>2 - Servis — {title}</b>",
            parse_mode="HTML",
            reply_markup=sms_section_items_kb(SMSTC_TG_SECTIONS, sec_key, "sms_tg2_buy", "sms_tg_srv:2", "smstc"),
        )
    elif data.startswith("sms_tg3_sec:"):
        sec_key = data.split(":", 1)[1]
        title, _ = HERO_TG_SECTIONS[sec_key]
        await query.edit_message_text(
            f"<b>3 - Servis — {title}</b>",
            parse_mode="HTML",
            reply_markup=sms_section_items_kb(HERO_TG_SECTIONS, sec_key, "sms_tg3_buy", "sms_tg_srv:3", "hero"),
        )
    elif data.startswith("sms_tg1_buy:"):
        code = data.split(":", 1)[1]
        item = next(x for x in VAK_TG_SERVICES if x["code"] == code)
        price = UZB_FIXED_SMS_PRICE if code == "uz" else usd_to_uzs_final(item["usd"])
        bal = get_balance(user_id)
        if bal < price:
            await query.edit_message_text(f"❌ Balans yetarli emas! Kerak: <b>{price:,} so‘m</b>", parse_mode="HTML")
            return
        act_id, phone, _, info = await vak_get_number("tg", "us" if code == "us_v" else code)
        if not act_id or not phone:
            await query.edit_message_text(f"⚠️ Nomer olinmadi: <code>{info}</code>", parse_mode="HTML", reply_markup=sms_tg_vak_kb())
            return
        set_balance(user_id, bal - price)
        await query.edit_message_text(
            f"{tg_emoji('ok', '✅')} <b>Nomer olindi!</b> <code>{phone}</code> (<b>{price:,} so‘m</b>)\n"
            f"{tg_emoji('warn', '⚠️')} <b>Eslatma:</b> Sizga kod yuborilgandan keyin nomerni bekor qilib bo‘lmaydi.",
            parse_mode="HTML",
            reply_markup=sms_active_kb(act_id),
        )
    elif data.startswith("sms_tg2_buy:"):
        _, sec_key, idx_s = data.split(":", 2)
        item = SMSTC_TG_SECTIONS[sec_key][1][int(idx_s)]
        price = usd_to_uzs_final(item["usd"])
        bal = get_balance(user_id)
        if bal < price:
            await query.edit_message_text(f"❌ Balans yetarli emas! Kerak: <b>{price:,} so‘m</b>", parse_mode="HTML")
            return
        act_id, phone, _, info = await smstc_get_number("tg", item["code"])
        if not act_id or not phone:
            await query.edit_message_text(f"⚠️ Nomer olinmadi: <code>{info}</code>", parse_mode="HTML")
            return
        set_balance(user_id, bal - price)
        await query.edit_message_text(
            f"{tg_emoji('ok', '✅')} <b>Nomer olindi!</b> <code>{phone}</code> (<b>{price:,} so‘m</b>)\n"
            f"{tg_emoji('warn', '⚠️')} <b>Eslatma:</b> Sizga kod yuborilgandan keyin nomerni bekor qilib bo‘lmaydi.",
            parse_mode="HTML",
            reply_markup=sms_active_kb(act_id),
        )
    elif data.startswith("sms_tg3_buy:"):
        _, sec_key, idx_s = data.split(":", 2)
        item = HERO_TG_SECTIONS[sec_key][1][int(idx_s)]
        price = UZB_FIXED_SMS_PRICE if item["code"] == "uz" else usd_to_uzs_final(item["price"])
        bal = get_balance(user_id)
        if bal < price:
            await query.edit_message_text(f"❌ Balans yetarli emas! Kerak: <b>{price:,} so‘m</b>", parse_mode="HTML")
            return
        act_id, phone, _, info = await hero_get_number("tg", item["code"])
        if not act_id or not phone:
            await query.edit_message_text(f"⚠️ Nomer olinmadi: <code>{info}</code>", parse_mode="HTML")
            return
        set_balance(user_id, bal - price)
        await query.edit_message_text(
            f"{tg_emoji('ok', '✅')} <b>Nomer olindi!</b> <code>{phone}</code> (<b>{price:,} so‘m</b>)\n"
            f"{tg_emoji('warn', '⚠️')} <b>Eslatma:</b> Sizga kod yuborilgandan keyin nomerni bekor qilib bo‘lmaydi.",
            parse_mode="HTML",
            reply_markup=sms_active_kb(act_id),
        )
    elif data.startswith("sms_srv:"):
        srv = data.split(":", 1)[1]
        await query.edit_message_text(f"📱 <b>{srv.upper()}</b> davlatni tanlang:", parse_mode="HTML", reply_markup=sms_countries_kb(srv))
    elif data.startswith("sms_buy:"):
        _, srv, country = data.split(":", 2)
        act_id, phone, charged, info = await dispatch_get_number(srv, country)
        if not act_id or not phone:
            await query.edit_message_text(f"⚠️ Xato: <code>{info}</code>", parse_mode="HTML", reply_markup=sms_countries_kb(srv))
            return
        bal = get_balance(user_id)
        if bal < charged:
            await dispatch_cancel(act_id)
            await query.edit_message_text(f"❌ Balans yetarli emas! Kerak: <b>{charged:,} so‘m</b>", parse_mode="HTML")
            return
        set_balance(user_id, bal - charged)
        await query.edit_message_text(
            f"{tg_emoji('ok', '✅')} <b>Nomer olindi!</b> <code>{phone}</code> (<b>{charged:,} so‘m</b>)\n"
            f"{tg_emoji('warn', '⚠️')} <b>Eslatma:</b> Sizga kod yuborilgandan keyin nomerni bekor qilib bo‘lmaydi.",
            parse_mode="HTML",
            reply_markup=sms_active_kb(act_id),
        )
    elif data.startswith("sms_chk:"):
        act_id = data.split(":", 1)[1]
        code = await dispatch_get_sms(act_id)
        if code:
            await query.edit_message_text(f"📩 Kod: <code>{code}</code>", parse_mode="HTML")
        else:
            await query.edit_message_text("⏳ Kod hali kelmadi.", reply_markup=sms_active_kb(act_id))
    elif data.startswith("sms_cancel:"):
        act_id = data.split(":", 1)[1]
        await dispatch_cancel(act_id)
        await query.edit_message_text("❌ Nomer bekor qilindi.")
    elif data.startswith("smm_plat:"):
        plat = data.split(":", 1)[1]
        await smm_get_services()
        rows = [
            [InlineKeyboardButton(f"{svc['name']} ({calc_rate_1k(svc):,.0f}/1k)", callback_data=f"smm_svc:{svc['service']}")]
            for svc in select_balanced_services([], plat)
        ]
        rows.append([InlineKeyboardButton("⬅️ Yopish", callback_data="close_menu")])
        await query.edit_message_text(f"🔥 <b>{plat.upper()}</b>", parse_mode="HTML", reply_markup=InlineKeyboardMarkup(rows))
    elif data.startswith("smm_svc:"):
        sid = data.split(":", 1)[1]
        svc = next(s for lst in DEFAULT_SMM_PRESETS.values() for s in lst if str(s["service"]) == sid)
        context.user_data.update({
            "smm_svc_id": sid,
            "smm_svc_name": svc["name"],
            "smm_rate_1k": calc_rate_1k(svc),
            "smm_step": "link",
        })
        await query.edit_message_text(f"🔥 <b>{svc['name']}</b>\nHavola yuboring:", parse_mode="HTML")
    elif data == "guide:smm":
        await query.edit_message_text("📘 Platforma → xizmat → havola va miqdor.")
    elif data == "guide:sms":
        await query.edit_message_text("📘 Servis → bo‘lim → davlat → nomer.")


async def checkout_webhook(request: web.Request) -> web.Response:
    raw_body = await request.text()
    if CHECKOUT_WEBHOOK_SECRET:
        provided = (
            request.headers.get("X-Webhook-Secret")
            or request.headers.get("X-Checkout-Secret")
            or request.headers.get("Authorization", "").replace("Bearer ", "")
        ).strip()
        if provided != CHECKOUT_WEBHOOK_SECRET:
            return web.json_response({"ok": False, "error": "unauthorized"}, status=401)
    payload = json.loads(raw_body) if raw_body.strip() else {}
    is_paid, _, status = _is_paid_payload(payload if isinstance(payload, dict) else {})
    if not is_paid:
        return web.json_response({"ok": True, "credited": False, "status": status})
    data_obj = payload.get("data") if isinstance(payload.get("data"), dict) else {}
    payment = payload.get("payment") if isinstance(payload.get("payment"), dict) else {}
    inv_ids = [
        str(c).strip()
        for c in (
            payment.get("_id"), data_obj.get("id"), payment.get("id"),
            data_obj.get("uuid"), data_obj.get("invoice_id"),
            payload.get("invoice_id"), payload.get("order_id"),
        )
        if c is not None and str(c).strip()
    ]
    primary_ext = inv_ids[0] if inv_ids else None
    for inv_id in inv_ids:
        credited, _, _ = mark_payment_paid(inv_id, ext_id=primary_ext)
        if credited:
            return web.json_response({"ok": True, "credited": True, "invoice_id": inv_id})
    return web.json_response({"ok": True, "credited": False})


async def health_handler(request: web.Request) -> web.Response:
    return web.Response(text="OK")


async def run_all() -> None:
    tg_app = Application.builder().token(TOKEN).build()
    tg_app.add_handler(CommandHandler("start", start))
    tg_app.add_handler(CommandHandler("admin", admin_cmd))
    tg_app.add_handler(CommandHandler("addbal", addbal_cmd))
    tg_app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    tg_app.add_handler(CallbackQueryHandler(handle_callbacks))

    web_app = web.Application()
    web_app.router.add_get("/", health_handler)
    web_app.router.add_get("/health", health_handler)
    web_app.router.add_post("/webhook/checkout", checkout_webhook)

    runner = web.AppRunner(web_app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", PORT).start()

    await tg_app.initialize()
    await tg_app.start()
    poll_task = asyncio.create_task(poll_smm_orders_loop(tg_app.bot))
    await tg_app.updater.start_polling(drop_pending_updates=True)
    try:
        while True:
            await asyncio.sleep(3600)
    finally:
        poll_task.cancel()
        await tg_app.updater.stop()
        await tg_app.stop()
        await tg_app.shutdown()
        await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(run_all())
