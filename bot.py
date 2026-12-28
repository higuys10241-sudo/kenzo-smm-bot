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
REF_BONUS_UZS = int(os.environ.get("REF_BONUS_UZS", "500"))
USERS_PAGE_SIZE = 25

# Majburiy obuna guruhi
REQUIRED_CHAT = os.environ.get("REQUIRED_CHAT", "@youtubekanalsavdo2").strip()
if REQUIRED_CHAT and not REQUIRED_CHAT.startswith("@") and not REQUIRED_CHAT.startswith("-100"):
    REQUIRED_CHAT = f"@{REQUIRED_CHAT}"
REQUIRED_CHAT_URL = f"https://t.me/{REQUIRED_CHAT.lstrip('@')}"

# Skrinshtotdan saqlab qolingan foydalanuvchilar
SEED_USERS = [
    (8826469440, "@kenzo_youtuber", "kenzo_youtuber", 1_007_000),
    (7655757061, "", "$$$$", 0),
    (5003744070, "@Sarke_youtube", "Sarke_youtube", 0),
    (7235379807, "@Caidmuhammad", "Caidmuhammad", 0),
    (8825309233, "@kralbayev", "kralbayev", 0),
    (8702034389, "@Imbossiblekid", "Imbossiblekid", 0),
    (8724863381, "@p1rnazarovv", "p1rnazarovv", 0),
    (8324338302, "@cyphiq", "cyphiq", 0),
    (851617182, "@Murodjon_Toshpulatov", "Murodjon_Toshpulatov", 0),
    (6711610560, "@KASSA_UZB", "KASSA_UZB", 0),
]


def clean_url(raw: str, default: str) -> str:
    val = (raw or "").strip()
    url_match = re.search(r"https?://[^\s\]\)\>\"']+", val)
    if url_match:
        val = url_match.group(0)
    val = val.strip("[]()<>\"' ").rstrip("/")
    return val or default


# Nakrutka: TopSMM (+25% ustama rate asosida hisoblanadi)
SMM_API_URL = clean_url(os.environ.get("SMM_API_URL", ""), "https://topsmm.uz/api/v2")
SMM_API_KEY = os.environ.get("SMM_API_KEY", "").strip()
SMM_MARKUP_PCT = 25.0

# Stars / Gift / Premium kursi va ustamasi (verguldan keyin 0, butun songa +1)
RUB_TO_UZS = 147.17
SP_MARKUP = 1.25


def rub_to_uzs_final(rub: float) -> int:
    return math.ceil(rub * RUB_TO_UZS * SP_MARKUP)


# Virtual nomer: Vak-SMS API
VAKSMS_API_URL = clean_url(os.environ.get("VAKSMS_API_URL", ""), "https://vak-sms.com/api")
VAKSMS_API_KEY = os.environ.get("VAKSMS_API_KEY", "").strip()
SMS_MARKUP_PCT = float(os.environ.get("SMS_MARKUP_PCT", "40"))
VAKSMS_TG_PRICE = int(os.environ.get("VAKSMS_TG_PRICE", "25000"))

# HeroSMS API
HEROSMS_API_URL = clean_url(
    os.environ.get("HEROSMS_API_URL", ""),
    "https://hero-sms.com/stubs/handler_api.php",
)
HEROSMS_API_KEY = os.environ.get("HEROSMS_API_KEY", "").strip()
HEROSMS_COUNTRY_MAP = {
    "uz": "40",
    "ru": "0",
    "id": "6",
    "us": "187",
    "ph": "4",
    "de": "43",
    "kz": "2",
    "in": "22",
    "tr": "62",
}

# SMS.TC API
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
    "🔥 Nakrutka (SMM)",
    "📱 Virtual nomer",
    "⭐️ Stars va Premium",
    "🎮 PUBG UC",
    "💰 Balans",
    "💳 Balansni to‘ldirish",
    "🎁 Referal",
    "📦 Buyurtmalarim",
    "📘 Qo‘llanma",
    "⚙️ Sozlamalar / Yordam",
    "👑 Admin boshqaruvi",
    "👥 Foydalanuvchilar",
    "🎨 Dizayn",
}

SMS_COUNTRIES = [
    ("🇺🇿 O‘zbekiston", "uz"),
    ("🇷🇺 Rossiya", "ru"),
    ("🇮🇩 Indoneziya", "id"),
    ("🇺🇸 AQSH", "us"),
    ("🇵🇭 Filippin", "ph"),
    ("🇩🇪 Germaniya", "de"),
    ("🇰🇿 Qozog‘iston", "kz"),
    ("🇮🇳 Hindiston", "in"),
    ("🇹🇷 Turkiya", "tr"),
]

# Servis bo'yicha belgilangan narxlar (so'm)
SMS_SERVICE_PRICES = {
    "go": 600,
    "wa": 12000,
    "tg": 7500,
}

# Davlatlar bo'yicha zaxira narx (so'm)
SMS_FIXED_PRICES = {
    "uz": 7500,
    "ru": 7500,
    "id": 7500,
    "us": 7500,
    "ph": 7500,
    "de": 7500,
    "kz": 7500,
    "in": 7500,
    "tr": 7500,
}

SMS_SERVICE_MAP = {
    "tg": "tg",
    "wa": "wa",
    "go": "go",
}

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
        {"id": "2072", "name": "💖 Gulli Yurakcha", "rub": 75.00, "unit": "each"},
        {"id": "2073", "name": "🤍 Oq Rangli Ayiqcha", "rub": 75.00, "unit": "each"},
        {"id": "2074", "name": "🧸 Qalpoqli Ayiqcha", "rub": 75.00, "unit": "each"},
        {"id": "2075", "name": "🩷 Pushtirang Ayiqcha", "rub": 75.00, "unit": "each"},
        {"id": "2076", "name": "🐻 Usta Ayiqcha", "rub": 75.00, "unit": "each"},
        {"id": "2077", "name": "🍯 Asalchi Ayiqcha", "rub": 75.00, "unit": "each"},
        {"id": "2078", "name": "🐰 Quyon Kiyimdagi Ayiqcha", "rub": 75.00, "unit": "each"},
        {"id": "2079", "name": "🤡 Masqaraboz Ayiqcha", "rub": 75.00, "unit": "each"},
        {"id": "2080", "name": "🎄 Yangi Yil Archasi", "rub": 75.00, "unit": "each"},
        {"id": "1945", "name": "💝 Lentali yurak", "rub": 21.00, "unit": "each"},
        {"id": "1946", "name": "🧸 Ayiqcha", "rub": 21.00, "unit": "each"},
        {"id": "1947", "name": "🎁 Sovg‘a", "rub": 34.00, "unit": "each"},
        {"id": "1948", "name": "🌹 Atirgul", "rub": 34.00, "unit": "each"},
        {"id": "1949", "name": "🎂 Tort", "rub": 67.00, "unit": "each"},
        {"id": "1950", "name": "💐 Guldasta", "rub": 67.00, "unit": "each"},
        {"id": "1951", "name": "🚀 Raketa", "rub": 68.00, "unit": "each"},
        {"id": "1952", "name": "🏆 Kubok", "rub": 132.00, "unit": "each"},
        {"id": "1953", "name": "💍 Uzuk", "rub": 132.00, "unit": "each"},
        {"id": "1954", "name": "💎 Olmos", "rub": 132.00, "unit": "each"},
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
        {"service": "2142", "name": "Obuna (kafolat)", "rate": 23748.11, "is_preset": True},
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
    conn.execute(
        "CREATE TABLE IF NOT EXISTS balances (user_id INTEGER PRIMARY KEY, balance INTEGER NOT NULL DEFAULT 0)"
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS admins (
            user_id INTEGER PRIMARY KEY,
            added_by INTEGER NOT NULL DEFAULT 0,
            created_at INTEGER NOT NULL DEFAULT 0
        )
        """
    )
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
    cols = [r[1] for r in conn.execute("PRAGMA table_info(users)").fetchall()]
    if "referrer_id" not in cols:
        conn.execute("ALTER TABLE users ADD COLUMN referrer_id INTEGER DEFAULT 0")
    if "ref_bonus_paid" not in cols:
        conn.execute("ALTER TABLE users ADD COLUMN ref_bonus_paid INTEGER NOT NULL DEFAULT 0")

    conn.execute(
        "CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)"
    )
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
    conn.execute(
        "INSERT OR IGNORE INTO settings (key, value) VALUES ('banner', '✨ <b>Kenzo Smm</b> — tezkor servis boti')"
    )
    conn.execute(
        "INSERT OR IGNORE INTO settings (key, value) VALUES ('theme_emoji', '✨')"
    )
    conn.execute(
        "INSERT OR IGNORE INTO settings (key, value) VALUES ('sms_provider', 'vaksms')"
    )

    now = int(time.time())
    if ADMIN_ID:
        conn.execute(
            "INSERT OR IGNORE INTO admins (user_id, added_by, created_at) VALUES (?, ?, ?)",
            (ADMIN_ID, ADMIN_ID, now),
        )
    for uid, uname, fname, bal in SEED_USERS:
        conn.execute(
            "INSERT OR IGNORE INTO users (user_id, username, first_name, last_seen) VALUES (?, ?, ?, ?)",
            (uid, uname, fname, now),
        )
        conn.execute(
            "INSERT OR IGNORE INTO balances (user_id, balance) VALUES (?, ?)",
            (uid, bal),
        )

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
    row = db.execute("SELECT 1 FROM admins WHERE user_id = ?", (user_id,)).fetchone()
    return bool(row)


def add_admin_id(user_id: int, added_by: int) -> None:
    with db:
        db.execute(
            """
            INSERT INTO admins (user_id, added_by, created_at) VALUES (?, ?, ?)
            ON CONFLICT(user_id) DO NOTHING
            """,
            (user_id, added_by, int(time.time())),
        )


def remove_admin_id(user_id: int) -> bool:
    if is_owner(user_id):
        return False
    with db:
        cur = db.execute("DELETE FROM admins WHERE user_id = ?", (user_id,))
        return cur.rowcount > 0


def get_active_sms_provider() -> str:
    val = get_setting("sms_provider", "vaksms").lower()
    return val if val in ("vaksms", "herosms", "smstc") else "vaksms"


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
        f"❗️ Botdan foydalanish uchun avval {REQUIRED_CHAT} guruhiga a’zo bo‘ling.\n\n"
        "Guruhga qo‘shilgach, <b>«✅ Tekshirish»</b> tugmasini bosing:"
    )
    if update.callback_query:
        try:
            await update.callback_query.edit_message_text(
                text, parse_mode="HTML", reply_markup=sub_required_kb()
            )
        except Exception:
            await update.callback_query.message.reply_text(
                text, parse_mode="HTML", reply_markup=sub_required_kb()
            )
    elif update.message:
        await update.message.reply_text(
            text, parse_mode="HTML", reply_markup=sub_required_kb()
        )


def get_setting(key: str, default: str = "") -> str:
    row = db.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return str(row[0]) if row else default


def set_setting(key: str, value: str) -> None:
    with db:
        db.execute(
            """
            INSERT INTO settings (key, value) VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
            """,
            (key, value),
        )


def track_user(user, referrer_id: int = 0) -> None:
    if not user:
        return
    uname = f"@{user.username}" if user.username else ""
    now = int(time.time())
    with db:
        existing = db.execute(
            "SELECT referrer_id FROM users WHERE user_id = ?", (user.id,)
        ).fetchone()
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
        db.execute(
            "INSERT OR IGNORE INTO balances (user_id, balance) VALUES (?, 0)",
            (user.id,),
        )


async def claim_referral_bonus_if_eligible(bot, user_id: int) -> None:
    if REF_BONUS_UZS <= 0:
        return
    row = db.execute(
        "SELECT referrer_id, ref_bonus_paid FROM users WHERE user_id = ?", (user_id,)
    ).fetchone()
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
            f"🎁 Yangi referal tasdiqlandi! Balansingizga <b>+{REF_BONUS_UZS:,} so‘m</b> bonus qo‘shildi.",
            parse_mode="HTML",
        )
    except Exception:
        pass


def get_referral_stats(user_id: int) -> tuple[int, int]:
    cnt_row = db.execute(
        "SELECT COUNT(*) FROM users WHERE referrer_id = ?", (user_id,)
    ).fetchone()
    paid_row = db.execute(
        "SELECT COUNT(*) FROM users WHERE referrer_id = ? AND ref_bonus_paid = 1",
        (user_id,),
    ).fetchone()
    invited = int(cnt_row[0]) if cnt_row else 0
    earned = (int(paid_row[0]) if paid_row else 0) * REF_BONUS_UZS
    return invited, earned


def ensure_admin_balance(user_id: int) -> None:
    if is_owner(user_id):
        current = get_balance(user_id)
        if current < ADMIN_FLOOR_BALANCE:
            set_balance(user_id, ADMIN_FLOOR_BALANCE)


def get_balance(user_id: int) -> int:
    row = db.execute(
        "SELECT balance FROM balances WHERE user_id = ?", (user_id,)
    ).fetchone()
    bal = int(row[0]) if row else 0
    if is_owner(user_id) and bal < ADMIN_FLOOR_BALANCE:
        set_balance(user_id, ADMIN_FLOOR_BALANCE)
        return ADMIN_FLOOR_BALANCE
    return bal


def set_balance(user_id: int, amount: int) -> None:
    final_amount = max(0, amount)
    if is_owner(user_id) and final_amount < ADMIN_FLOOR_BALANCE:
        final_amount = ADMIN_FLOOR_BALANCE
    with db:
        db.execute(
            """
            INSERT INTO balances (user_id, balance) VALUES (?, ?)
            ON CONFLICT(user_id) DO UPDATE SET balance = excluded.balance
            """,
            (user_id, final_amount),
        )


def adjust_balance(user_id: int, delta: int) -> int:
    new_bal = get_balance(user_id) + delta
    set_balance(user_id, new_bal)
    return get_balance(user_id)


def render_users_page(page: int = 0) -> tuple[str, InlineKeyboardMarkup | None]:
    total = int(db.execute("SELECT COUNT(*) FROM users").fetchone()[0])
    total_pages = max(1, (total + USERS_PAGE_SIZE - 1) // USERS_PAGE_SIZE)
    page = max(0, min(page, total_pages - 1))
    offset = page * USERS_PAGE_SIZE

    rows = db.execute(
        "SELECT user_id, username, first_name FROM users ORDER BY last_seen DESC LIMIT ? OFFSET ?",
        (USERS_PAGE_SIZE, offset),
    ).fetchall()

    lines = [f"👥 <b>Foydalanuvchilar:</b> {total} (sahifa {page + 1}/{total_pages})"]
    for uid, uname, fname in rows:
        bal = get_balance(int(uid))
        handle = uname or (f"@{fname}" if fname else "yo‘q")
        lines.append(f"• <code>{uid}</code> | {handle} — <b>{bal:,} so‘m</b>")

    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton("⬅️ Oldingi", callback_data=f"adm:users:{page - 1}"))
    if page + 1 < total_pages:
        nav.append(InlineKeyboardButton("Keyingi ➡️", callback_data=f"adm:users:{page + 1}"))

    kb = InlineKeyboardMarkup([nav]) if nav else None
    return "\n".join(lines), kb


def apply_smm_markup(base_rate_1k: float) -> float:
    return float(math.ceil(float(base_rate_1k) * (1.0 + SMM_MARKUP_PCT / 100.0)))


def get_sms_price(srv: str, country: str, base_price: float = 0.0) -> int:
    srv_l = (srv or "").lower()
    if srv_l in SMS_SERVICE_PRICES:
        return SMS_SERVICE_PRICES[srv_l]
    if country in SMS_FIXED_PRICES:
        return SMS_FIXED_PRICES[country]
    return apply_sms_markup(base_price)


def clear_user_steps(context: ContextTypes.DEFAULT_TYPE) -> None:
    for k in (
        "smm_step",
        "pay_step",
        "admin_step",
        "smm_link",
        "smm_svc_id",
        "smm_svc_name",
        "smm_rate_1k",
        "pubg_step",
        "pubg_pack",
        "sp_step",
        "sp_svc_id",
        "sp_svc_name",
        "sp_unit",
        "sp_price",
        "sp_link",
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
        keyboard.append([
            KeyboardButton("👑 Admin boshqaruvi"),
            KeyboardButton("👥 Foydalanuvchilar"),
        ])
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
            InlineKeyboardButton(
                f"{'✅ ' if prov == 'vaksms' else ''}Vak-SMS",
                callback_data="adm:sms:vaksms",
            ),
            InlineKeyboardButton(
                f"{'✅ ' if prov == 'herosms' else ''}HeroSMS",
                callback_data="adm:sms:herosms",
            ),
            InlineKeyboardButton(
                f"{'✅ ' if prov == 'smstc' else ''}SMS.TC",
                callback_data="adm:sms:smstc",
            ),
        ],
        [InlineKeyboardButton("⬅️ Yopish", callback_data="close_menu")],
    ])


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


def sms_countries_kb(srv: str) -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(
                f"{label} — {get_sms_price(srv, code):,} so‘m",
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
        [
            InlineKeyboardButton(
                f"{name} — {price:,} so‘m",
                callback_data=f"pubg_buy:{key}",
            )
        ]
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
        price = rub_to_uzs_final(item["rub"])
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


def build_checkout_url(user_id: int, amount: int, invoice_id: str) -> str | None:
    if CHECKOUT_PAY_TEMPLATE:
        url = CHECKOUT_PAY_TEMPLATE
        replacements = {
            "{shop_id}": CHECKOUT_SHOP_ID,
            "{amount}": str(amount),
            "{order_id}": invoice_id,
            "{invoice_id}": invoice_id,
            "{user_id}": str(user_id),
        }
        for k, v in replacements.items():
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

    tx_status = str(
        data_obj.get("status")
        or payment.get("_status")
        or payment.get("status")
        or ""
    ).lower()

    paid_at_val = data_obj.get("paid_at") if "paid_at" in data_obj else payment.get("paid_at")
    has_paid_at = paid_at_val not in (None, "", 0, "0", "null")

    raw_amt = (
        data_obj.get("amount")
        or payment.get("_amount")
        or payment.get("amount")
        or data.get("amount")
        or 0
    )
    try:
        amt = int(float(raw_amt))
    except Exception:
        amt = 0

    if tx_status in (
        "pending",
        "waiting",
        "created",
        "new",
        "cancel",
        "cancelled",
        "failed",
        "expired",
    ):
        return False, amt, tx_status

    if tx_status in ("paid", "completed", "done", "confirmed") and has_paid_at:
        return True, amt, tx_status

    return False, amt, tx_status or "pending"


async def checkout_create_invoice(
    user_id: int, amount: int
) -> tuple[str | None, str | None, str, dict[str, str]]:
    order_id = f"kenzo_{user_id}_{int(time.time())}"
    if CHECKOUT_API_URL and CHECKOUT_API_KEY:
        payload = {
            "amount": amount,
            "description": f"order_id:{order_id} | user_id:{user_id}",
        }
        if CHECKOUT_WEBHOOK_URL:
            payload["webhook_url"] = CHECKOUT_WEBHOOK_URL
        headers = {
            "Authorization": f"Bearer {CHECKOUT_API_KEY}",
            "Content-Type": "application/json",
        }
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    CHECKOUT_API_URL, json=payload, headers=headers, timeout=25
                ) as resp:
                    text = (await resp.text()).strip()
                    if not text:
                        return None, None, f"HTTP {resp.status} (bo‘sh javob)", {}
                    try:
                        data = json.loads(text)
                    except Exception:
                        return None, None, f"HTTP {resp.status}: JSON emas ({text[:120]})", {}

                    if isinstance(data, dict):
                        data_obj = data.get("data") if isinstance(data.get("data"), dict) else {}
                        payment = data.get("payment") if isinstance(data.get("payment"), dict) else {}

                        inv_id = str(
                            payment.get("_id")
                            or data_obj.get("id")
                            or payment.get("id")
                            or payment.get("_uuid")
                            or data_obj.get("uuid")
                            or payment.get("uuid")
                            or data.get("invoice_id")
                            or data.get("payment_id")
                            or data.get("id")
                            or order_id
                        )
                        pay_url = (
                            payment.get("_url")
                            or data_obj.get("url")
                            or data_obj.get("pay_url")
                            or data_obj.get("payment_url")
                            or data_obj.get("checkout_url")
                            or payment.get("url")
                            or payment.get("pay_url")
                            or payment.get("payment_url")
                            or data.get("pay_url")
                            or data.get("payment_url")
                            or data.get("url")
                            or data.get("checkout_url")
                        )

                        raw_via = (
                            payment.get("_pay_via")
                            or data_obj.get("pay_via")
                            or payment.get("pay_via")
                            or {}
                        )
                        pay_via: dict[str, str] = {}
                        if isinstance(raw_via, dict):
                            for key in ("click", "payme", "paynet", "via_card"):
                                val = raw_via.get(key)
                                if isinstance(val, str) and val.startswith(("http://", "https://")):
                                    pay_via[key] = val

                        if inv_id:
                            return inv_id, str(pay_url) if pay_url else None, "OK", pay_via
                        return None, None, str(data.get("error") or data.get("message") or data), {}
        except Exception as exc:
            logger.exception("Checkout create xatosi")
            return None, None, str(exc), {}

    pay_url = build_checkout_url(user_id, amount, order_id)
    if pay_url:
        return order_id, pay_url, "OK", {}
    if CHECKOUT_API_KEY or CHECKOUT_SHOP_ID:
        return order_id, None, "WEBHOOK_ONLY", {}
    return None, None, "CHECKOUT_API_KEY yoki CHECKOUT_SHOP_ID sozlanmagan", {}


async def checkout_check_status(invoice_id: str) -> tuple[bool, int, str]:
    if not CHECKOUT_API_KEY:
        return False, 0, "CHECKOUT_API_KEY yo‘q"
    headers = {
        "Authorization": f"Bearer {CHECKOUT_API_KEY}",
        "Content-Type": "application/json",
    }
    clean_id = str(invoice_id).strip()
    payload = {"id": int(clean_id)} if clean_id.isdigit() else {"uuid": clean_id, "invoice_id": clean_id}
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(
                CHECKOUT_STATUS_URL, json=payload, headers=headers, timeout=20
            ) as resp:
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
    if not invoice_id and not ext_id:
        return False, 0, 0

    with db:
        if ext_id:
            seen = db.execute(
                "SELECT invoice_id FROM paid_external_ids WHERE ext_id = ?",
                (ext_id,),
            ).fetchone()
            if seen:
                return False, 0, 0

        row = db.execute(
            "SELECT user_id, amount, status FROM payments WHERE invoice_id = ?",
            (invoice_id,),
        ).fetchone()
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
    query = {"apiKey": VAKSMS_API_KEY, **params}
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, params=query, timeout=25) as resp:
                text = await resp.text()
                parsed = await resp.json(content_type=None)
                return parsed if isinstance(parsed, dict) else {"raw": text}
    except Exception as exc:
        logger.exception("VakSMS xatosi")
        return {"error": str(exc)}


def apply_sms_markup(base_price: float) -> int:
    if base_price <= 0:
        return max(1, int(round(VAKSMS_TG_PRICE * (1.0 + SMS_MARKUP_PCT / 100.0))))
    return max(1, int(round(base_price * (1.0 + SMS_MARKUP_PCT / 100.0))))


async def vak_get_number(srv: str, country: str) -> tuple[str | None, str | None, int, str]:
    service_code = SMS_SERVICE_MAP.get(srv, srv)
    res = await vak_get("getNumber", {"service": service_code, "country": country})
    if "error" in res:
        return None, None, 0, str(res["error"])
    act_id = res.get("idNum") or res.get("id")
    phone = res.get("tel") or res.get("phone")
    raw_price = res.get("price")
    try:
        base_price = float(raw_price) if raw_price is not None else 0.0
    except Exception:
        base_price = 0.0
    charged = get_sms_price(srv, country, base_price)
    if act_id and phone:
        return str(act_id), str(phone), charged, "OK"
    return None, None, charged, str(res)


async def vak_get_sms(activation_id: str) -> str | None:
    res = await vak_get("getSmsCode", {"idNum": activation_id})
    code = res.get("smsCode") or res.get("code")
    return str(code).strip() if code else None


async def vak_set_status(activation_id: str, status: str) -> dict:
    return await vak_get("setStatus", {"idNum": activation_id, "status": status})


async def hero_request(params: dict) -> str:
    if not HEROSMS_API_KEY:
        return "ERROR:HEROSMS_API_KEY sozlanmagan"
    query = {"api_key": HEROSMS_API_KEY, **params}
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(HEROSMS_API_URL, params=query, timeout=25) as resp:
                text = (await resp.text()).strip()
                return text or f"ERROR:HTTP_{resp.status}_EMPTY"
    except Exception as exc:
        logger.exception("HeroSMS xatosi")
        return f"ERROR:{type(exc).__name__}:{exc}"


async def hero_get_number(srv: str, country: str) -> tuple[str | None, str | None, int, str]:
    charged = get_sms_price(srv, country, 0.0)
    country_id = HEROSMS_COUNTRY_MAP.get(country, country)
    res = await hero_request({"action": "getNumber", "service": srv, "country": country_id})
    if res.startswith("ACCESS_NUMBER:"):
        parts = res.split(":")
        if len(parts) >= 3:
            return f"hero_{parts[1]}", parts[2], charged, "OK"
    return None, None, charged, res


async def hero_get_sms(activation_id: str) -> str | None:
    raw_id = activation_id.replace("hero_", "", 1)
    res = await hero_request({"action": "getStatus", "id": raw_id})
    if res.startswith("STATUS_OK:"):
        return res.split(":", 1)[1].strip()
    return None


async def hero_cancel(activation_id: str) -> str:
    raw_id = activation_id.replace("hero_", "", 1)
    return await hero_request({"action": "setStatus", "id": raw_id, "status": "8"})


async def smstc_request(params: dict) -> str:
    if not SMSTC_API_KEY:
        return "ERROR:SMSTC_API_KEY sozlanmagan"
    query = {"api_key": SMSTC_API_KEY, **params}
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(SMSTC_API_URL, params=query, timeout=25) as resp:
                text = (await resp.text()).strip()
                return text or f"ERROR:HTTP_{resp.status}_EMPTY"
    except Exception as exc:
        logger.exception("SMSTC xatosi")
        return f"ERROR:{type(exc).__name__}:{exc}"


async def smstc_get_number(srv: str, country: str) -> tuple[str | None, str | None, int, str]:
    charged = get_sms_price(srv, country, 0.0)
    country_id = SMSTC_COUNTRY_MAP.get(country, country)
    res = await smstc_request({"action": "getNumber", "service": srv, "country": country_id})
    if res.startswith("ACCESS_NUMBER:"):
        parts = res.split(":")
        if len(parts) >= 3:
            return f"smstc_{parts[1]}", parts[2], charged, "OK"
    return None, None, charged, res


async def smstc_get_sms(activation_id: str) -> str | None:
    raw_id = activation_id.replace("smstc_", "", 1)
    res = await smstc_request({"action": "getStatus", "id": raw_id})
    if res.startswith("STATUS_OK:"):
        return res.split(":", 1)[1].strip()
    return None


async def smstc_cancel(activation_id: str) -> str:
    raw_id = activation_id.replace("smstc_", "", 1)
    return await smstc_request({"action": "setStatus", "id": raw_id, "status": "8"})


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
    lines: list[str] = []

    if SMM_API_KEY:
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    SMM_API_URL, data={"key": SMM_API_KEY, "action": "balance"}, timeout=15
                ) as resp:
                    raw = (await resp.text()).strip()
                    data = json.loads(raw) if raw else {}
                    bal = data.get("balance") if isinstance(data, dict) else raw
                    curr = data.get("currency", "") if isinstance(data, dict) else ""
                    lines.append(f"• TopSMM: <b>{bal} {curr}</b>".strip())
        except Exception as exc:
            lines.append(f"• TopSMM: <code>xato ({exc})</code>")
    else:
        lines.append("• TopSMM: <i>kalit yo‘q</i>")

    if VAKSMS_API_KEY:
        res = await vak_get("getBalance", {})
        if "balance" in res:
            lines.append(f"• Vak-SMS: <b>{res['balance']}</b>")
        else:
            lines.append(f"• Vak-SMS: <code>{res.get('error') or res}</code>")
    else:
        lines.append("• Vak-SMS: <i>kalit yo‘q</i>")

    if HEROSMS_API_KEY:
        res = await hero_request({"action": "getBalance"})
        if res.startswith("ACCESS_BALANCE:"):
            lines.append(f"• HeroSMS: <b>{res.split(':', 1)[1]}</b>")
        else:
            lines.append(f"• HeroSMS: <code>{res}</code>")
    else:
        lines.append("• HeroSMS: <i>kalit yo‘q</i>")

    if SMSTC_API_KEY:
        res = await smstc_request({"action": "getBalance"})
        if res.startswith("ACCESS_BALANCE:"):
            lines.append(f"• SMS.TC: <b>{res.split(':', 1)[1]}</b>")
        else:
            lines.append(f"• SMS.TC: <code>{res}</code>")
    else:
        lines.append("• SMS.TC: <i>kalit yo‘q</i>")

    return lines


async def smm_get_services() -> list[dict]:
    global services_cache
    if not SMM_API_KEY:
        return []
    payload = {"key": SMM_API_KEY, "action": "services"}
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(SMM_API_URL, data=payload, timeout=25) as resp:
                data = await resp.json(content_type=None)
                if isinstance(data, list):
                    services_cache = data
                    return data
    except Exception:
        logger.exception("TopSMM services xatosi")
    return services_cache


def is_premium_service(svc: dict) -> bool:
    text = f"{svc.get('name', '')} {svc.get('category', '')}".lower()
    return any(k in text for k in ("premium", "vip", "pro", "hq", "real"))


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
    payload = {
        "key": SMM_API_KEY,
        "action": "add",
        "service": service_id,
        "link": link,
        "quantity": quantity,
    }
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(SMM_API_URL, data=payload, timeout=25) as resp:
                data = await resp.json(content_type=None)
                return data if isinstance(data, dict) else {"error": "Noto‘g‘ri API javobi"}
    except Exception as exc:
        logger.exception("TopSMM add xatosi")
        return {"error": str(exc)}


async def send_welcome(target_msg, user) -> None:
    ensure_admin_balance(user.id)
    bal = get_balance(user.id)
    banner = get_setting("banner", "✨ <b>Kenzo Smm</b> — tezkor servis boti")
    await target_msg.reply_text(
        f"{banner}\n"
        f"👤 {user.first_name} | 🆔 <code>{user.id}</code>\n"
        f"💰 Balans: <b>{bal:,} so‘m</b>\n\n"
        "Kerakli bo‘limni tanlang:",
        parse_mode="HTML",
        reply_markup=main_menu(user.id),
    )


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    clear_user_steps(context)
    user = update.effective_user
    ref_id = 0
    if context.args:
        arg = context.args[0].strip()
        if arg.startswith("ref_") and arg[4:].isdigit():
            ref_id = int(arg[4:])
    track_user(user, referrer_id=ref_id)
    if not await is_subscribed(context.bot, user.id):
        await send_sub_prompt(update)
        return
    await claim_referral_bonus_if_eligible(context.bot, user.id)
    await send_welcome(update.message, user)


async def admin_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    uid = update.effective_user.id
    if not ADMIN_ID:
        await update.message.reply_text(
            f"⚠️ <code>ADMIN_ID</code> sozlanmagan. Sizning ID: <code>{uid}</code>",
            parse_mode="HTML",
        )
        return
    if not is_admin(uid):
        return
    ensure_admin_balance(uid)
    checkout_ok = bool(CHECKOUT_API_KEY or CHECKOUT_SHOP_ID or CHECKOUT_PAY_URL)
    prov = get_active_sms_provider().upper()
    await update.message.reply_text(
        "👨‍💻 <b>Admin panel (@kenzosmmbot)</b>\n"
        f"• Bosh admin: <b>{ADMIN_USERNAME}</b>\n"
        f"• Faol SMS server: <b>{prov}</b>\n"
        f"• Majburiy obuna: <b>{REQUIRED_CHAT}</b>\n"
        f"• TopSMM API: <b>{'OK' if SMM_API_KEY else 'YO‘Q'}</b>\n"
        f"• Vak-SMS API: <b>{'OK' if VAKSMS_API_KEY else 'YO‘Q'}</b>\n"
        f"• HeroSMS API: <b>{'OK' if HEROSMS_API_KEY else 'YO‘Q'}</b>\n"
        f"• SMS.TC API: <b>{'OK' if SMSTC_API_KEY else 'YO‘Q'}</b>\n"
        f"• Checkout.uz: <b>{'OK' if checkout_ok else 'YO‘Q'}</b> (Shop ID: <code>{CHECKOUT_SHOP_ID or '-'}</code>)\n"
        "• Buyruq: <code>/addbal id summa</code>",
        parse_mode="HTML",
        reply_markup=admin_menu_kb(),
    )


async def addbal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id):
        return
    if len(context.args) != 2:
        await update.message.reply_text(
            "Ishlatish: <code>/addbal user_id summa</code>", parse_mode="HTML"
        )
        return
    uid = int(context.args[0])
    amt = int(context.args[1])
    new_bal = adjust_balance(uid, amt)
    await update.message.reply_text(
        f"✅ <code>{uid}</code> balansi: <b>{new_bal:,} so‘m</b>", parse_mode="HTML"
    )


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

    if is_admin(user.id) and context.user_data.get("admin_step") in ("addbal", "subbal"):
        step = context.user_data.pop("admin_step", None)
        parts = msg.split()
        if len(parts) != 2 or not parts[0].isdigit() or not parts[1].lstrip("-").isdigit():
            await update.message.reply_text(
                "⚠️ Format: <code>user_id summa</code> (masalan: <code>8826469440 50000</code>)",
                parse_mode="HTML",
            )
            return
        uid, amt = int(parts[0]), int(parts[1])
        delta = abs(amt) if step == "addbal" else -abs(amt)
        new_bal = adjust_balance(uid, delta)
        sign = "+" if delta >= 0 else "-"
        await update.message.reply_text(
            f"✅ <code>{uid}</code> ({sign}{abs(delta):,} so‘m) -> <b>{new_bal:,} so‘m</b>",
            parse_mode="HTML",
        )
        return

    if is_admin(user.id) and context.user_data.get("admin_step") == "add_admin":
        context.user_data.pop("admin_step", None)
        if not msg.isdigit():
            await update.message.reply_text("⚠️ Faqat raqamli Telegram ID yuboring.")
            return
        new_admin_id = int(msg)
        add_admin_id(new_admin_id, user.id)
        await update.message.reply_text(
            f"✅ Admin qo‘shildi: <code>{new_admin_id}</code>", parse_mode="HTML"
        )
        return

    if is_admin(user.id) and context.user_data.get("admin_step") == "del_admin":
        context.user_data.pop("admin_step", None)
        if not msg.isdigit():
            await update.message.reply_text("⚠️ Faqat raqamli Telegram ID yuboring.")
            return
        target_id = int(msg)
        if remove_admin_id(target_id):
            await update.message.reply_text(
                f"🗑 Admin olib tashlandi: <code>{target_id}</code>", parse_mode="HTML"
            )
        else:
            await update.message.reply_text(
                "⚠️ Bosh adminni olib tashlab bo‘lmaydi yoki bunday admin topilmadi."
            )
        return

    if is_admin(user.id) and context.user_data.get("admin_step") == "banner":
        context.user_data.pop("admin_step", None)
        set_setting("banner", msg)
        await update.message.reply_text("✅ Yangi banner saqlandi.", parse_mode="HTML")
        return

    if is_admin(user.id) and context.user_data.get("admin_step") == "broadcast":
        context.user_data.pop("admin_step", None)
        rows = db.execute("SELECT user_id FROM users").fetchall()
        sent = 0
        for (uid,) in rows:
            try:
                await context.bot.send_message(uid, msg, parse_mode="HTML")
                sent += 1
            except Exception:
                pass
        await update.message.reply_text(f"📢 Xabar <b>{sent}</b> ta foydalanuvchiga yuborildi.", parse_mode="HTML")
        return

    if context.user_data.get("pay_step") == "amount":
        if not msg.isdigit() or int(msg) < CHECKOUT_MIN_AMOUNT:
            await update.message.reply_text(
                f"⚠️ Summa kamida <b>{CHECKOUT_MIN_AMOUNT:,} so‘m</b> bo‘lsin.",
                parse_mode="HTML",
            )
            return
        amount = int(msg)
        context.user_data.pop("pay_step", None)
        inv_id, pay_url, info, pay_via = await checkout_create_invoice(user.id, amount)
        if not inv_id and info != "WEBHOOK_ONLY":
            await update.message.reply_text(
                f"⚠️ Checkout.uz hisob yaratmadi: <code>{info}</code>", parse_mode="HTML"
            )
            return
        with db:
            db.execute(
                "INSERT OR IGNORE INTO payments (invoice_id, user_id, amount, status, created_at) VALUES (?, ?, ?, 'PENDING', ?)",
                (inv_id, user.id, amount, int(time.time())),
            )
        kb_rows = []
        if pay_url:
            kb_rows.append([InlineKeyboardButton("🌐 Umumiy to‘lov sahifasi", url=pay_url)])
        method_row = []
        if pay_via.get("click"):
            method_row.append(InlineKeyboardButton("Click", url=pay_via["click"]))
        if pay_via.get("payme"):
            method_row.append(InlineKeyboardButton("Payme", url=pay_via["payme"]))
        if method_row:
            kb_rows.append(method_row)
        method_row_2 = []
        if pay_via.get("paynet"):
            method_row_2.append(InlineKeyboardButton("Paynet", url=pay_via["paynet"]))
        if pay_via.get("via_card"):
            method_row_2.append(InlineKeyboardButton("Humo / Uzcard", url=pay_via["via_card"]))
        if method_row_2:
            kb_rows.append(method_row_2)
        if inv_id and CHECKOUT_API_KEY:
            kb_rows.append([InlineKeyboardButton("🔄 To‘lovni tekshirish", callback_data=f"pay_chk:{inv_id}")])
        kb_rows.append([InlineKeyboardButton("⬅️ Yopish", callback_data="close_menu")])
        await update.message.reply_text(
            f"💳 <b>Hisob yaratildi</b>\n• ID: <code>{inv_id}</code>\n• Summa: <b>{amount:,} so‘m</b>",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(kb_rows),
        )
        return

    if context.user_data.get("pubg_step") == "player_id":
        player_id = msg.strip()
        pack_key = context.user_data.pop("pubg_pack", "")
        context.user_data.pop("pubg_step", None)
        if not player_id.isdigit() or len(player_id) < 6:
            await update.message.reply_text("⚠️ To‘g‘ri PUBG Player ID yuboring (kamida 6 ta raqam).")
            return
        pack_info = PUBG_UC_PACKS.get(pack_key)
        if not pack_info:
            await update.message.reply_text("⚠️ Paket topilmadi.")
            return
        pack_name, price = pack_info
        bal = get_balance(user.id)
        if bal < price:
            await update.message.reply_text(
                f"❌ Balans yetarli emas!\n💵 Kerak: <b>{price:,} so‘m</b> | 💰 Sizda: <b>{bal:,} so‘m</b>",
                parse_mode="HTML",
            )
            return
        set_balance(user.id, bal - price)
        ensure_admin_balance(user.id)
        with db:
            cur = db.execute(
                "INSERT INTO pubg_orders (user_id, pack_key, pack_name, player_id, price, status, created_at) VALUES (?, ?, ?, ?, ?, 'PENDING', ?)",
                (user.id, pack_key, pack_name, player_id, price, int(time.time())),
            )
            order_id = cur.lastrowid
        await update.message.reply_text(
            f"✅ <b>PUBG UC buyurtma #{order_id} qabul qilindi!</b>\n• Paket: <b>{pack_name}</b>\n• ID: <code>{player_id}</code>",
            parse_mode="HTML",
        )
        if ADMIN_ID:
            try:
                await context.bot.send_message(
                    ADMIN_ID,
                    f"🎮 <b>PUBG UC #{order_id}</b>\n• User: <code>{user.id}</code>\n• Paket: <b>{pack_name}</b> ({price:,} so‘m)\n• Player ID: <code>{player_id}</code>",
                    parse_mode="HTML",
                    reply_markup=InlineKeyboardMarkup([
                        [
                            InlineKeyboardButton("✅ Tushirildi", callback_data=f"pubg_done:{order_id}"),
                            InlineKeyboardButton("❌ Bekor qilish", callback_data=f"pubg_cancel:{order_id}"),
                        ]
                    ]),
                )
            except Exception:
                pass
        return

    if context.user_data.get("sp_step") == "link":
        if not (msg.startswith("http://") or msg.startswith("https://") or msg.startswith("@")):
            await update.message.reply_text("⚠️ To‘g‘ri havola yoki <code>@username</code> yuboring.", parse_mode="HTML")
            return
        context.user_data["sp_link"] = msg
        unit = context.user_data.get("sp_unit", "each")
        if unit == "each":
            context.user_data["sp_step"] = "qty_each"
            await update.message.reply_text("🔢 Nechta kerak? (masalan: <code>1</code>, <code>2</code>, <code>5</code>)", parse_mode="HTML")
        else:
            context.user_data["sp_step"] = "qty_1k"
            await update.message.reply_text("🔢 Nechta yulduz kerak? (masalan: <code>50</code>, <code>100</code>, <code>500</code>)", parse_mode="HTML")
        return

    if context.user_data.get("sp_step") in ("qty_each", "qty_1k"):
        if not msg.isdigit() or int(msg) < 1:
            await update.message.reply_text("⚠️ Musbat butun son kiriting.")
            return
        qty = int(msg)
        step = context.user_data.pop("sp_step", "")
        svc_id = str(context.user_data.get("sp_svc_id", ""))
        svc_name = str(context.user_data.get("sp_svc_name", ""))
        base_price = int(context.user_data.get("sp_price", 0))
        link = str(context.user_data.get("sp_link", ""))

        cost = base_price * qty if step == "qty_each" else max(1, math.ceil((base_price * qty) / 1000.0))
        bal = get_balance(user.id)
        if bal < cost:
            await update.message.reply_text(
                f"❌ Balans yetarli emas!\n💵 Kerak: <b>{cost:,} so‘m</b> | 💰 Sizda: <b>{bal:,} so‘m</b>",
                parse_mode="HTML",
            )
            return
        res = await smm_create_order(svc_id, link, qty)
        if "error" in res:
            await update.message.reply_text(f"⚠️ TopSMM xatosi: <code>{res['error']}</code>", parse_mode="HTML")
            return
        set_balance(user.id, bal - cost)
        ensure_admin_balance(user.id)
        order_id = res.get("order", "N/A")
        orders.setdefault(user.id, []).append(f"#{order_id} | {svc_name} | {qty} | -{cost:,}")
        await update.message.reply_text(
            f"✅ <b>Buyurtma yuborildi!</b>\n🆔 ID: <code>{order_id}</code>\n💵 Yechildi: <b>{cost:,} so‘m</b>\n💰 Qolgan balans: <b>{get_balance(user.id):,} so‘m</b>",
            parse_mode="HTML",
        )
        return

    if context.user_data.get("smm_step") == "link":
        if not (msg.startswith("http://") or msg.startswith("https://") or msg.startswith("@")):
            await update.message.reply_text("⚠️ To‘g‘ri havola yoki <code>@username</code> yuboring.", parse_mode="HTML")
            return
        context.user_data["smm_link"] = msg
        context.user_data["smm_step"] = "qty"
        rate_1k = context.user_data.get("smm_rate_1k")
        rate_text = f"<b>{rate_1k:,.0f} / 1000</b>" if rate_1k is not None else "TopSMM"
        await update.message.reply_text(f"🔢 Miqdorni kiriting (masalan: <code>100</code>, <code>1000</code>)\n💵 Narx: {rate_text}", parse_mode="HTML")
        return

    if context.user_data.get("smm_step") == "qty":
        if not msg.isdigit() or int(msg) < 10:
            await update.message.reply_text("⚠️ Miqdor kamida <code>10</code> bo‘lsin.", parse_mode="HTML")
            return
        qty = int(msg)
        svc_id = str(context.user_data.get("smm_svc_id", ""))
        svc_name = str(context.user_data.get("smm_svc_name", "TopSMM xizmati"))
        rate_1k = context.user_data.get("smm_rate_1k")
        link = context.user_data.get("smm_link", "")
        context.user_data.pop("smm_step", None)
        if rate_1k is None:
            await update.message.reply_text("⚠️ Xizmat narxi topilmadi.")
            return
        cost = max(1, math.ceil((qty * float(rate_1k)) / 1000.0))
        bal = get_balance(user.id)
        if bal < cost:
            await update.message.reply_text(
                f"❌ Balans yetarli emas!\n💵 Kerak: <b>{cost:,} so‘m</b> | 💰 Sizda: <b>{bal:,} so‘m</b>",
                parse_mode="HTML",
            )
            return
        res = await smm_create_order(svc_id, link, qty)
        if "error" in res:
            await update.message.reply_text(f"⚠️ TopSMM xatosi: <code>{res['error']}</code>", parse_mode="HTML")
            return
        set_balance(user.id, bal - cost)
        ensure_admin_balance(user.id)
        order_id = res.get("order", "N/A")
        orders.setdefault(user.id, []).append(f"#{order_id} | {svc_name[:28]} | {qty} | -{cost:,}")
        await update.message.reply_text(
            f"✅ <b>Buyurtma yuborildi!</b>\n🆔 ID: <code>{order_id}</code>\n💵 Yechildi: <b>{cost:,} so‘m</b>\n💰 Qolgan balans: <b>{get_balance(user.id):,} so‘m</b>",
            parse_mode="HTML",
        )
        return

    if msg == "👑 Admin boshqaruvi":
        if not is_admin(user.id):
            return
        prov = get_active_sms_provider().upper()
        await update.message.reply_text(
            f"👑 <b>Admin boshqaruvi</b>\nFaol SMS server: <b>{prov}</b>",
            parse_mode="HTML",
            reply_markup=admin_menu_kb(),
        )
    elif msg == "👥 Foydalanuvchilar":
        if not is_admin(user.id):
            return
        text, kb = render_users_page(0)
        await update.message.reply_text(text, parse_mode="HTML", reply_markup=kb)
    elif msg == "🎨 Dizayn":
        if not is_admin(user.id):
            return
        banner = get_setting("banner", "")
        emoji = get_setting("theme_emoji", "✨")
        await update.message.reply_text(
            f"🎨 <b>Dizayn sozlamalari</b>\n• Emoji: {emoji}\n• Banner: {banner}",
            parse_mode="HTML",
            reply_markup=design_menu_kb(),
        )
    elif msg == "🔥 Nakrutka (SMM)":
        await update.message.reply_text("🔥 <b>Nakrutka (SMM)</b>\nPlatformani tanlang:", parse_mode="HTML", reply_markup=smm_platforms_kb())
    elif msg == "📱 Virtual nomer":
        await update.message.reply_text("📱 <b>Virtual nomer</b>\nServisni tanlang:", parse_mode="HTML", reply_markup=sms_services_kb())
    elif msg == "⭐️ Stars va Premium":
        await update.message.reply_text("⭐️ <b>Stars va Premium</b>\nKerakli bo‘limni tanlang:", parse_mode="HTML", reply_markup=sp_main_kb())
    elif msg == "🎮 PUBG UC":
        await update.message.reply_text("🎮 <b>PUBG Mobile UC</b>\nPaketni tanlang:", parse_mode="HTML", reply_markup=pubg_packs_kb())
    elif msg == "💰 Balans":
        await update.message.reply_text(f"💰 Joriy balans: <b>{get_balance(user.id):,} so‘m</b>", parse_mode="HTML")
    elif msg == "💳 Balansni to‘ldirish":
        await update.message.reply_text(
            f"💳 <b>Balansni to‘ldirish</b>\nCheckout.uz orqali to‘ldiring yoki {ADMIN_USERNAME} ga yozing.",
            parse_mode="HTML",
            reply_markup=topup_kb(),
        )
    elif msg == "🎁 Referal":
        bot_username = (await context.bot.get_me()).username or ""
        ref_link = f"https://t.me/{bot_username}?start=ref_{user.id}"
        invited, earned = get_referral_stats(user.id)
        await update.message.reply_text(
            f"🎁 <b>Referal dasturi</b>\n• Taklif qilinganlar: <b>{invited}</b> ta\n• Bonus: <b>{REF_BONUS_UZS:,} so‘m</b>\n• Topilgan: <b>{earned:,} so‘m</b>\n\n<code>{ref_link}</code>",
            parse_mode="HTML",
        )
    elif msg == "📦 Buyurtmalarim":
        sms_rows = db.execute(
            "SELECT service, phone, charged_cost, status, code FROM sms_orders WHERE user_id = ? ORDER BY id DESC LIMIT 5",
            (user.id,),
        ).fetchall()
        lines = [f"• 📱 {s.upper()} <code>{p}</code> ({cost:,} so‘m, {st})" for s, p, cost, st, _ in sms_rows]
        for x in orders.get(user.id, [])[-5:]:
            lines.append(f"• {x}")
        await update.message.reply_text("📦 Hozircha bo‘sh." if not lines else "📦 <b>Buyurtmalar:</b>\n" + "\n".join(lines), parse_mode="HTML")
    elif msg == "📘 Qo‘llanma":
        await update.message.reply_text("📘 <b>Qo‘llanma markazi</b>", parse_mode="HTML", reply_markup=guide_kb())
    elif msg == "⚙️ Sozlamalar / Yordam":
        await update.message.reply_text(f"⚙️ Til: O‘zbekcha\n👨‍💻 Admin: {ADMIN_USERNAME}")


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
            await query.answer(f"❗️ Hali {REQUIRED_CHAT} guruhiga a’zo bo‘lmadingiz!", show_alert=True)
        return

    await query.answer()
    if not await is_subscribed(context.bot, user_id):
        await send_sub_prompt(update)
        return

    if data == "close_menu":
        clear_user_steps(context)
        await query.message.delete()
    elif data.startswith(("adm:", "des:")):
        if not is_admin(user_id):
            return
        if data == "adm:addbal":
            context.user_data["admin_step"] = "addbal"
            await query.edit_message_text("➕ <code>user_id summa</code> yuboring:", parse_mode="HTML")
        elif data == "adm:subbal":
            context.user_data["admin_step"] = "subbal"
            await query.edit_message_text("➖ Ayiriladigan <code>user_id summa</code> yuboring:", parse_mode="HTML")
        elif data == "adm:add_admin":
            context.user_data["admin_step"] = "add_admin"
            await query.edit_message_text("👤 Yangi adminning Telegram ID raqamini yuboring:", parse_mode="HTML")
        elif data == "adm:del_admin":
            context.user_data["admin_step"] = "del_admin"
            await query.edit_message_text("🗑 Olib tashlanadigan admin ID raqamini yuboring:", parse_mode="HTML")
        elif data == "adm:admins":
            rows = db.execute("SELECT user_id FROM admins ORDER BY user_id ASC").fetchall()
            lines = ["📋 <b>Adminlar ro‘yxati:</b>"]
            for (aid,) in rows:
                tag = " (Bosh admin)" if is_owner(int(aid)) else ""
                lines.append(f"• <code>{aid}</code>{tag}")
            await query.edit_message_text("\n".join(lines), parse_mode="HTML", reply_markup=admin_menu_kb())
        elif data.startswith("adm:users:"):
            page = int(data.split(":", 2)[2])
            text, kb = render_users_page(page)
            await query.edit_message_text(text, parse_mode="HTML", reply_markup=kb)
        elif data == "adm:reset1m":
            set_balance(user_id, ADMIN_FLOOR_BALANCE)
            await query.edit_message_text(f"♻️ Admin balansi <b>{ADMIN_FLOOR_BALANCE:,} so‘m</b> ga tiklandi.", parse_mode="HTML")
        elif data == "adm:broadcast":
            context.user_data["admin_step"] = "broadcast"
            await query.edit_message_text("📢 Xabar matnini yuboring:", parse_mode="HTML")
        elif data == "adm:stats":
            users_cnt = db.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            paid_cnt = db.execute("SELECT COUNT(*) FROM payments WHERE status = 'PAID'").fetchone()[0]
            sms_cnt = db.execute("SELECT COUNT(*) FROM sms_orders").fetchone()[0]
            await query.edit_message_text(
                f"📊 <b>Statistika</b>\n• Foydalanuvchilar: <b>{users_cnt}</b>\n• To‘lovlar: <b>{paid_cnt}</b>\n• SMS: <b>{sms_cnt}</b>",
                parse_mode="HTML",
            )
        elif data == "adm:balances":
            bal_lines = await fetch_provider_balances()
            await query.edit_message_text(
                "💼 <b>Sayt balanslari</b>\n" + "\n".join(bal_lines),
                parse_mode="HTML",
                reply_markup=admin_menu_kb(),
            )
        elif data.startswith("adm:sms:"):
            new_prov = data.split(":", 2)[2]
            if new_prov in ("vaksms", "herosms", "smstc"):
                set_setting("sms_provider", new_prov)
                await query.edit_message_text(
                    f"✅ SMS server: <b>{new_prov.upper()}</b>",
                    parse_mode="HTML",
                    reply_markup=admin_menu_kb(),
                )
        elif data == "des:banner":
            context.user_data["admin_step"] = "banner"
            await query.edit_message_text("✏️ Yangi banner matnini yuboring:", parse_mode="HTML")
        elif data.startswith("des:emoji:"):
            em = data.split(":", 2)[2]
            set_setting("theme_emoji", em)
            await query.edit_message_text(f"✅ Emoji <b>{em}</b> ga o‘zgartirildi.", parse_mode="HTML")
    elif data == "pay:start":
        context.user_data["pay_step"] = "amount"
        await query.edit_message_text(f"💳 Summani kiriting (kamida <b>{CHECKOUT_MIN_AMOUNT:,} so‘m</b>):", parse_mode="HTML")
    elif data.startswith("pay_chk:"):
        inv_id = data.split(":", 1)[1]
        row = db.execute("SELECT user_id, amount, status FROM payments WHERE invoice_id = ? AND user_id = ?", (inv_id, user_id)).fetchone()
        if not row:
            await query.edit_message_text("⚠️ Hisob topilmadi.")
            return
        if row[2] == "PAID":
            await query.edit_message_text(f"✅ Tasdiqlangan (<b>{int(row[1]):,} so‘m</b>).", parse_mode="HTML")
            return
        paid, api_amt, api_status = await checkout_check_status(inv_id)
        if paid:
            credited, _, _ = mark_payment_paid(inv_id, ext_id=inv_id)
            amt = api_amt if api_amt > 0 else int(row[1])
            await query.edit_message_text(f"✅ To‘lov tasdiqlandi! +<b>{amt:,} so‘m</b>", parse_mode="HTML") if credited else await query.edit_message_text("✅ Tasdiqlangan.")
        else:
            await query.edit_message_text(f"⏳ Holat: <code>{api_status}</code>", parse_mode="HTML")
    elif data.startswith("pubg_buy:"):
        pack_key = data.split(":", 1)[1]
        pack_info = PUBG_UC_PACKS.get(pack_key)
        if not pack_info:
            await query.edit_message_text("⚠️ Paket topilmadi.")
            return
        context.user_data["pubg_pack"] = pack_key
        context.user_data["pubg_step"] = "player_id"
        await query.edit_message_text(f"🎮 <b>{pack_info[0]}</b> — <b>{pack_info[1]:,} so‘m</b>\nPlayer ID yuboring:", parse_mode="HTML")
    elif data.startswith("pubg_done:") and is_admin(user_id):
        oid = int(data.split(":", 1)[1])
        row = db.execute("SELECT user_id, pack_name, player_id, status FROM pubg_orders WHERE id = ?", (oid,)).fetchone()
        if row and row[3] == "PENDING":
            with db:
                db.execute("UPDATE pubg_orders SET status = 'DONE' WHERE id = ?", (oid,))
            await query.edit_message_text(f"✅ PUBG #{oid} bajarildi.")
            try:
                await context.bot.send_message(row[0], f"✅ <b>PUBG UC #{oid} bajarildi!</b> ({row[1]}, ID: <code>{row[2]}</code>)", parse_mode="HTML")
            except Exception:
                pass
    elif data.startswith("pubg_cancel:") and is_admin(user_id):
        oid = int(data.split(":", 1)[1])
        row = db.execute("SELECT user_id, price, status FROM pubg_orders WHERE id = ?", (oid,)).fetchone()
        if row and row[2] == "PENDING":
            set_balance(row[0], get_balance(row[0]) + int(row[1]))
            with db:
                db.execute("UPDATE pubg_orders SET status = 'CANCELLED' WHERE id = ?", (oid,))
            await query.edit_message_text(f"❌ PUBG #{oid} bekor qilindi.")
            try:
                await context.bot.send_message(row[0], f"❌ <b>PUBG UC #{oid} bekor qilindi.</b> Balansga <b>{int(row[1]):,} so‘m</b> qaytarildi.", parse_mode="HTML")
            except Exception:
                pass
    elif data == "sp_back":
        await query.edit_message_text("⭐️ <b>Stars va Premium</b>\nKerakli bo‘limni tanlang:", parse_mode="HTML", reply_markup=sp_main_kb())
    elif data.startswith("sp_cat:"):
        cat = data.split(":", 1)[1]
        titles = {"gift": "🎁 Gift olish", "stars": "🌟 Stars olish", "premium": "⭐️ Premium olish"}
        await query.edit_message_text(f"<b>{titles.get(cat, 'Xizmatlar')}</b>\nTanlang:", parse_mode="HTML", reply_markup=sp_items_kb(cat))
    elif data.startswith("sp_buy:"):
        _, cat, sid = data.split(":", 2)
        item = next((x for x in STARS_PREMIUM_CATALOG.get(cat, []) if x["id"] == sid), None)
        if not item:
            await query.edit_message_text("⚠️ Xizmat topilmadi.")
            return
        price = rub_to_uzs_final(item["rub"])
        context.user_data["sp_svc_id"] = item["id"]
        context.user_data["sp_svc_name"] = item["name"]
        context.user_data["sp_unit"] = item["unit"]
        context.user_data["sp_price"] = price
        context.user_data["sp_step"] = "link"
        unit_label = "1000 ta uchun" if item["unit"] == "1k" else "1 dona uchun"
        await query.edit_message_text(
            f"{item['name']}\n💵 Narx: <b>{price:,} so‘m</b> ({unit_label})\n\n<code>@username</code> yoki havola yuboring:",
            parse_mode="HTML",
        )
    elif data == "sms_back":
        await query.edit_message_text("📱 <b>Virtual nomer</b>\nServisni tanlang:", parse_mode="HTML", reply_markup=sms_services_kb())
    elif data.startswith("sms_srv:"):
        srv = data.split(":", 1)[1]
        await query.edit_message_text(f"📱 <b>{srv.upper()}</b> uchun davlatni tanlang:", parse_mode="HTML", reply_markup=sms_countries_kb(srv))
    elif data.startswith("sms_buy:"):
        _, srv, country = data.split(":", 2)
        act_id, phone, charged, info = await dispatch_get_number(srv, country)
        if not act_id or not phone:
            await query.edit_message_text(f"⚠️ Nomer olinmadi: <code>{info}</code>", parse_mode="HTML", reply_markup=sms_countries_kb(srv))
            return
        bal = get_balance(user_id)
        if bal < charged:
            await dispatch_cancel(act_id)
            await query.edit_message_text(f"❌ Balans yetarli emas! Kerak: <b>{charged:,} so‘m</b>", parse_mode="HTML")
            return
        set_balance(user_id, bal - charged)
        ensure_admin_balance(user_id)
        with db:
            db.execute(
                "INSERT INTO sms_orders (user_id, service, country, activation_id, phone, charged_cost, status, created_at) VALUES (?, ?, ?, ?, ?, ?, 'WAIT', ?)",
                (user_id, srv, country, act_id, phone, charged, int(time.time())),
            )
        await query.edit_message_text(
            f"✅ <b>Nomer olindi!</b>\n• Nomer: <code>{phone}</code>\n• Narx: <b>{charged:,} so‘m</b>",
            parse_mode="HTML",
            reply_markup=sms_active_kb(act_id),
        )
    elif data.startswith("sms_chk:"):
        act_id = data.split(":", 1)[1]
        code = await dispatch_get_sms(act_id)
        if code:
            with db:
                db.execute("UPDATE sms_orders SET status = 'RECEIVED', code = ? WHERE activation_id = ? AND user_id = ?", (code, act_id, user_id))
            await query.edit_message_text(f"📩 Kod: <code>{code}</code>", parse_mode="HTML")
        else:
            await query.edit_message_text("⏳ Kod hali kelmadi.", parse_mode="HTML", reply_markup=sms_active_kb(act_id))
    elif data.startswith("sms_cancel:"):
        act_id = data.split(":", 1)[1]
        await dispatch_cancel(act_id)
        row = db.execute("SELECT charged_cost, status FROM sms_orders WHERE activation_id = ? AND user_id = ?", (act_id, user_id)).fetchone()
        if row and row[1] == "WAIT":
            set_balance(user_id, get_balance(user_id) + int(row[0] or 0))
            with db:
                db.execute("UPDATE sms_orders SET status = 'CANCELLED' WHERE activation_id = ? AND user_id = ?", (act_id, user_id))
        await query.edit_message_text("❌ Nomer bekor qilindi.")
    elif data.startswith("smm_plat:"):
        plat = data.split(":", 1)[1]
        await smm_get_services()
        items = select_balanced_services([], plat)
        rows = []
        for svc in items:
            rate_1k = calc_rate_1k(svc)
            if rate_1k is None:
                continue
            rows.append([InlineKeyboardButton(f"{svc['name']} ({rate_1k:,.0f}/1k)", callback_data=f"smm_svc:{svc['service']}")])
        rows.append([InlineKeyboardButton("⬅️ Yopish", callback_data="close_menu")])
        await query.edit_message_text(f"🔥 <b>{plat.upper()}</b> xizmatlari:", parse_mode="HTML", reply_markup=InlineKeyboardMarkup(rows))
    elif data.startswith("smm_svc:"):
        sid = data.split(":", 1)[1]
        svc = next((s for lst in DEFAULT_SMM_PRESETS.values() for s in lst if str(s["service"]) == sid), None) or {}
        rate_1k = calc_rate_1k(svc)
        if rate_1k is None:
            await query.edit_message_text("⚠️ Narx topilmadi.")
            return
        context.user_data["smm_svc_id"] = sid
        context.user_data["smm_svc_name"] = str(svc.get("name", f"Service {sid}"))
        context.user_data["smm_rate_1k"] = rate_1k
        context.user_data["smm_step"] = "link"
        await query.edit_message_text(f"🔥 <b>{context.user_data['smm_svc_name']}</b>\n💵 Narx: <b>{rate_1k:,.0f} / 1000</b>\nHavola yuboring:", parse_mode="HTML")
    elif data == "guide:smm":
        await query.edit_message_text("📘 Platforma → xizmat → havola va miqdor.")
    elif data == "guide:sms":
        await query.edit_message_text("📘 Servis → davlat → nomer → kodni tekshirish.")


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
    try:
        payload = json.loads(raw_body) if raw_body.strip() else {}
    except Exception:
        return web.json_response({"ok": False, "error": "invalid json"}, status=400)
    is_paid, _, status = _is_paid_payload(payload if isinstance(payload, dict) else {})
    if not is_paid:
        return web.json_response({"ok": True, "credited": False, "status": status})
    data_obj = payload.get("data") if isinstance(payload.get("data"), dict) else {}
    payment = payload.get("payment") if isinstance(payload.get("payment"), dict) else {}
    candidates = [
        payment.get("_id"), data_obj.get("id"), payment.get("id"), data_obj.get("uuid"),
        data_obj.get("invoice_id"), payload.get("invoice_id"), payload.get("order_id"),
    ]
    inv_ids = [str(c).strip() for c in candidates if c is not None and str(c).strip()]
    primary_ext = inv_ids[0] if inv_ids else None
    for inv_id in inv_ids:
        credited, _, _ = mark_payment_paid(inv_id, ext_id=primary_ext)
        if credited:
            return web.json_response({"ok": True, "credited": True, "invoice_id": inv_id})
    return web.json_response({"ok": True, "credited": False, "seen_ids": inv_ids})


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
    site = web.TCPSite(runner, "0.0.0.0", PORT)
    await site.start()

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
