import asyncio
import json
import logging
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


# Nakrutka: TopSMM (+20% ustama hisobda saqlanadi, matnda ko'rsatilmaydi)
SMM_API_URL = clean_url(os.environ.get("SMM_API_URL", ""), "https://topsmm.uz/api/v2")
SMM_API_KEY = os.environ.get("SMM_API_KEY", "").strip()
SMM_MARKUP_PCT = 20.0

# Virtual nomer: Vak-SMS API
VAKSMS_API_URL = clean_url(os.environ.get("VAKSMS_API_URL", ""), "https://vak-sms.com/api")
VAKSMS_API_KEY = os.environ.get("VAKSMS_API_KEY", "").strip()
SMS_MARKUP_PCT = float(os.environ.get("SMS_MARKUP_PCT", "40"))
VAKSMS_TG_PRICE = int(os.environ.get("VAKSMS_TG_PRICE", "25000"))

# HeroSMS API (Google uchun)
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
    "💰 Balans",
    "💳 Balansni to‘ldirish",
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

DEFAULT_SMM_PRESETS: dict[str, list[dict]] = {
    "telegram": [
        {
            "service": os.environ.get("TG_SUB_SID", "tg_subs"),
            "name": "Telegram obunachi",
            "rate": 15000.0,
            "is_preset": True,
        },
        {
            "service": os.environ.get("TG_REACT_SID", "tg_reacts"),
            "name": "Telegram reaksiya",
            "rate": 5000.0,
            "is_preset": True,
        },
    ],
    "youtube": [
        {
            "service": os.environ.get("YT_VIEW_SID", "yt_views"),
            "name": "YouTube prosmotr",
            "rate": 6000.0,
            "is_preset": True,
        },
        {
            "service": os.environ.get("YT_LIKE_SID", "yt_likes"),
            "name": "YouTube like",
            "rate": 8000.0,
            "is_preset": True,
        },
        {
            "service": os.environ.get("YT_SUB_SID", "yt_subs"),
            "name": "YouTube obuna",
            "rate": 35000.0,
            "is_preset": True,
        },
    ],
    "instagram": [
        {
            "service": os.environ.get("IG_VIEW_SID", "ig_views"),
            "name": "Instagram prosmotr",
            "rate": 3000.0,
            "is_preset": True,
        },
        {
            "service": os.environ.get("IG_SUB_SID", "ig_subs"),
            "name": "Instagram obunachi",
            "rate": 15000.0,
            "is_preset": True,
        },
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
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT DEFAULT '',
            first_name TEXT DEFAULT '',
            last_seen INTEGER NOT NULL DEFAULT 0
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
        """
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

    now = int(time.time())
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


def is_admin(user_id: int) -> bool:
    return bool(ADMIN_ID and user_id == ADMIN_ID)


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


def track_user(user) -> None:
    if not user:
        return
    uname = f"@{user.username}" if user.username else ""
    with db:
        db.execute(
            """
            INSERT INTO users (user_id, username, first_name, last_seen) VALUES (?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                username = excluded.username,
                first_name = excluded.first_name,
                last_seen = excluded.last_seen
            """,
            (user.id, uname, user.first_name or "", int(time.time())),
        )


def ensure_admin_balance(user_id: int) -> None:
    if is_admin(user_id):
        current = get_balance(user_id)
        if current < ADMIN_FLOOR_BALANCE:
            set_balance(user_id, ADMIN_FLOOR_BALANCE)


def get_balance(user_id: int) -> int:
    row = db.execute(
        "SELECT balance FROM balances WHERE user_id = ?", (user_id,)
    ).fetchone()
    bal = int(row[0]) if row else 0
    if is_admin(user_id) and bal < ADMIN_FLOOR_BALANCE:
        set_balance(user_id, ADMIN_FLOOR_BALANCE)
        return ADMIN_FLOOR_BALANCE
    return bal


def set_balance(user_id: int, amount: int) -> None:
    final_amount = max(0, amount)
    if is_admin(user_id) and final_amount < ADMIN_FLOOR_BALANCE:
        final_amount = ADMIN_FLOOR_BALANCE
    with db:
        db.execute(
            """
            INSERT INTO balances (user_id, balance) VALUES (?, ?)
            ON CONFLICT(user_id) DO UPDATE SET balance = excluded.balance
            """,
            (user_id, final_amount),
        )


def apply_smm_markup(base_rate_1k: float) -> float:
    return round(float(base_rate_1k) * (1.0 + SMM_MARKUP_PCT / 100.0), 2)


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
    ):
        context.user_data.pop(k, None)


def main_menu(user_id: int = 0) -> ReplyKeyboardMarkup:
    keyboard = [
        [KeyboardButton("🔥 Nakrutka (SMM)"), KeyboardButton("📱 Virtual nomer")],
        [KeyboardButton("💰 Balans"), KeyboardButton("💳 Balansni to‘ldirish")],
        [KeyboardButton("📦 Buyurtmalarim"), KeyboardButton("📘 Qo‘llanma")],
        [KeyboardButton("⚙️ Sozlamalar / Yordam")],
    ]
    if is_admin(user_id):
        keyboard.append([
            KeyboardButton("👑 Admin boshqaruvi"),
            KeyboardButton("👥 Foydalanuvchilar"),
        ])
        keyboard.append([KeyboardButton("🎨 Dizayn")])
    return ReplyKeyboardMarkup(keyboard, resize_keyboard=True)


def admin_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("➕ Balans qo‘shish", callback_data="adm:addbal"),
            InlineKeyboardButton("♻️ Admin 1M tiklash", callback_data="adm:reset1m"),
        ],
        [
            InlineKeyboardButton("📢 Broadcast xabar", callback_data="adm:broadcast"),
            InlineKeyboardButton("📊 Statistika", callback_data="adm:stats"),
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
        [
            InlineKeyboardButton(
                "💳 Checkout.uz orqali to‘ldirish", callback_data="pay:start"
            )
        ],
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
            InlineKeyboardButton(
                "🔄 SMS kodni tekshirish", callback_data=f"sms_chk:{activation_id}"
            ),
            InlineKeyboardButton(
                "❌ Bekor qilish", callback_data=f"sms_cancel:{activation_id}"
            ),
        ],
        [InlineKeyboardButton("⬅️ Yopish", callback_data="close_menu")],
    ])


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
                    logger.info("Checkout status=%s body=%s", resp.status, text[:400])
                    if not text:
                        return None, None, f"HTTP {resp.status} (bo‘sh javob)", {}
                    try:
                        data = json.loads(text)
                    except Exception:
                        return None, None, f"HTTP {resp.status}: JSON emas ({text[:120]})", {}

                    if isinstance(data, dict):
                        data_obj = (
                            data.get("data")
                            if isinstance(data.get("data"), dict)
                            else {}
                        )
                        payment = (
                            data.get("payment")
                            if isinstance(data.get("payment"), dict)
                            else {}
                        )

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
                logger.info("Checkout status_payment=%s body=%s", resp.status, text[:400])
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
                logger.info("VakSMS %s status=%s body=%s", endpoint, resp.status, text[:300])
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
                logger.info("HeroSMS %s status=%s body=%s", params.get("action"), resp.status, text[:200])
                return text
    except Exception as exc:
        logger.exception("HeroSMS xatosi")
        return f"ERROR:{exc}"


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
    plat_l = plat.lower()
    presets = DEFAULT_SMM_PRESETS.get(plat_l, [])

    plat_services = [
        svc
        for svc in all_services
        if plat_l in f"{svc.get('name', '')} {svc.get('category', '')}".lower()
    ]

    if plat_l == "telegram":
        picked_api: list[dict] = []
        for kw in ("sub", "member", "obuna", "react", "reaksiya"):
            match = next(
                (s for s in plat_services if kw in f"{s.get('name', '')}".lower()),
                None,
            )
            if match and match not in picked_api:
                picked_api.append(match)
        return presets + picked_api[:3]

    if plat_l == "youtube":
        picked_api: list[dict] = []
        for kw in ("view", "prosmotr", "like", "sub", "obuna"):
            match = next(
                (s for s in plat_services if kw in f"{s.get('name', '')}".lower()),
                None,
            )
            if match and match not in picked_api:
                picked_api.append(match)
        return presets + picked_api[:3]

    if plat_l == "instagram":
        picked_api: list[dict] = []
        for kw in ("view", "prosmotr", "reels", "follow", "sub", "obuna"):
            match = next(
                (s for s in plat_services if kw in f"{s.get('name', '')}".lower()),
                None,
            )
            if match and match not in picked_api:
                picked_api.append(match)
        return presets + picked_api[:4]

    normal = [s for s in plat_services if not is_premium_service(s)]
    premium = [s for s in plat_services if is_premium_service(s)]
    selected = normal[:6] + premium[:3]
    return selected or plat_services[:8]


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
    if str(service_id).startswith(("tg_", "yt_", "ig_")):
        return {
            "error": "Bu xizmat uchun TopSMM service ID (TG_SUB_SID / TG_REACT_SID / YT_* / IG_VIEW_SID / IG_SUB_SID) sozlanmagan"
        }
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
    track_user(user)
    if not await is_subscribed(context.bot, user.id):
        await send_sub_prompt(update)
        return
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
    await update.message.reply_text(
        "👨‍💻 <b>Admin panel (@kenzosmmbot)</b>\n"
        f"• Admin: <b>{ADMIN_USERNAME}</b>\n"
        f"• Majburiy obuna: <b>{REQUIRED_CHAT}</b>\n"
        f"• TopSMM API: <b>{'OK' if SMM_API_KEY else 'YO‘Q'}</b>\n"
        f"• Vak-SMS API: <b>{'OK' if VAKSMS_API_KEY else 'YO‘Q'}</b>\n"
        f"• HeroSMS API: <b>{'OK' if HEROSMS_API_KEY else 'YO‘Q'}</b>\n"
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
    new_bal = get_balance(uid) + amt
    set_balance(uid, new_bal)
    await update.message.reply_text(f"✅ {uid} balansiga +{amt:,} so‘m qo‘shildi.")


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    track_user(user)
    if not await is_subscribed(context.bot, user.id):
        await send_sub_prompt(update)
        return
    ensure_admin_balance(user.id)
    msg = (update.message.text or "").strip()

    if msg in MAIN_MENU_BUTTONS:
        clear_user_steps(context)

    if is_admin(user.id) and context.user_data.get("admin_step") == "addbal":
        context.user_data.pop("admin_step", None)
        parts = msg.split()
        if len(parts) != 2 or not parts[0].isdigit() or not parts[1].lstrip("-").isdigit():
            await update.message.reply_text(
                "⚠️ Format: <code>user_id summa</code> (masalan: <code>8826469440 50000</code>)",
                parse_mode="HTML",
            )
            return
        uid, amt = int(parts[0]), int(parts[1])
        new_bal = get_balance(uid) + amt
        set_balance(uid, new_bal)
        await update.message.reply_text(
            f"✅ <code>{uid}</code> balansi yangilandi: <b>{new_bal:,} so‘m</b>",
            parse_mode="HTML",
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
        try:
            inv_id, pay_url, info, pay_via = await checkout_create_invoice(user.id, amount)
        except Exception as exc:
            logger.exception("checkout_create_invoice xatosi")
            await update.message.reply_text(
                f"⚠️ Hisob yaratishda xato: <code>{exc}</code>",
                parse_mode="HTML",
            )
            return

        if not inv_id and info != "WEBHOOK_ONLY":
            await update.message.reply_text(
                f"⚠️ Checkout.uz hisob yaratmadi: <code>{info}</code>",
                parse_mode="HTML",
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
            method_row_2.append(
                InlineKeyboardButton("Humo / Uzcard", url=pay_via["via_card"])
            )
        if method_row_2:
            kb_rows.append(method_row_2)

        if inv_id and CHECKOUT_API_KEY:
            kb_rows.append([
                InlineKeyboardButton(
                    "🔄 To‘lovni tekshirish", callback_data=f"pay_chk:{inv_id}"
                )
            ])
        kb_rows.append([InlineKeyboardButton("⬅️ Yopish", callback_data="close_menu")])

        extra = (
            "\n<i>Kassada to‘g‘ridan-to‘g‘ri havola berilmagan; to‘lovdan so‘ng «To‘lovni tekshirish»ni bosing.</i>"
            if not pay_url and not pay_via
            else ""
        )
        shop_line = f"\n• Kassa ID: <code>#{CHECKOUT_SHOP_ID}</code>" if CHECKOUT_SHOP_ID else ""
        await update.message.reply_text(
            f"💳 <b>Hisob yaratildi (kutilmoqda)</b>{shop_line}\n"
            f"• ID: <code>{inv_id}</code>\n"
            f"• Summa: <b>{amount:,} so‘m</b>\n"
            f"To‘lov tasdiqlangach balans qo‘shiladi.{extra}",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(kb_rows),
        )
        return

    if context.user_data.get("smm_step") == "link":
        if not (
            msg.startswith("http://")
            or msg.startswith("https://")
            or msg.startswith("@")
        ):
            await update.message.reply_text(
                "⚠️ To‘g‘ri havola yoki <code>@username</code> yuboring.",
                parse_mode="HTML",
            )
            return
        context.user_data["smm_link"] = msg
        context.user_data["smm_step"] = "qty"
        rate_1k = context.user_data.get("smm_rate_1k")
        rate_text = (
            f"<b>{rate_1k:,.2f} / 1000</b>" if rate_1k is not None else "TopSMM saytidan"
        )
        await update.message.reply_text(
            f"🔢 Miqdorni kiriting (masalan: <code>100</code>, <code>500</code>, <code>1000</code>)\n💵 Narx: {rate_text}",
            parse_mode="HTML",
        )
        return

    if context.user_data.get("smm_step") == "qty":
        if not msg.isdigit() or int(msg) < 10:
            await update.message.reply_text(
                "⚠️ Miqdor kamida <code>10</code> bo‘lgan butun son bo‘lsin.",
                parse_mode="HTML",
            )
            return
        qty = int(msg)
        svc_id = str(context.user_data.get("smm_svc_id", ""))
        svc_name = str(context.user_data.get("smm_svc_name", "TopSMM xizmati"))
        rate_1k = context.user_data.get("smm_rate_1k")
        link = context.user_data.get("smm_link", "")
        context.user_data.pop("smm_step", None)

        if rate_1k is None:
            await update.message.reply_text(
                "⚠️ Xizmat narxi TopSMM’dan olinmadi. Qaytadan tanlang."
            )
            return

        cost = max(1, int(round((qty * float(rate_1k)) / 1000.0)))
        bal = get_balance(user.id)
        if bal < cost:
            await update.message.reply_text(
                f"❌ Balans yetarli emas!\n💵 Kerak: <b>{cost:,} so‘m</b> | 💰 Sizda: <b>{bal:,} so‘m</b>",
                parse_mode="HTML",
            )
            return

        res = await smm_create_order(svc_id, link, qty)
        if "error" in res:
            await update.message.reply_text(
                f"⚠️ TopSMM xatosi: <code>{res['error']}</code>", parse_mode="HTML"
            )
            return

        new_bal = bal - cost
        set_balance(user.id, new_bal)
        ensure_admin_balance(user.id)
        final_bal = get_balance(user.id)
        order_id = res.get("order", "N/A")
        orders.setdefault(user.id, []).append(
            f"#{order_id} | {svc_name[:28]} | {qty} | -{cost:,}"
        )
        await update.message.reply_text(
            f"✅ <b>Buyurtma yuborildi!</b>\n🆔 ID: <code>{order_id}</code>\n💵 Yechildi: <b>{cost:,} so‘m</b>\n💰 Qolgan balans: <b>{final_bal:,} so‘m</b>",
            parse_mode="HTML",
        )
        return

    if msg == "👑 Admin boshqaruvi":
        if not is_admin(user.id):
            return
        await update.message.reply_text(
            "👑 <b>Admin boshqaruvi</b>\nKerakli amalni tanlang:",
            parse_mode="HTML",
            reply_markup=admin_menu_kb(),
        )
    elif msg == "👥 Foydalanuvchilar":
        if not is_admin(user.id):
            return
        total = db.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        rows = db.execute(
            "SELECT user_id, username, first_name FROM users ORDER BY last_seen DESC LIMIT 10"
        ).fetchall()
        lines = [f"👥 <b>Jami foydalanuvchilar:</b> {total}"]
        for uid, uname, fname in rows:
            bal = get_balance(int(uid))
            label = uname or fname or "User"
            lines.append(f"• <code>{uid}</code> ({label}) — <b>{bal:,} so‘m</b>")
        await update.message.reply_text("\n".join(lines), parse_mode="HTML")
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
        await update.message.reply_text(
            "🔥 <b>Nakrutka (SMM)</b>\nPlatformani tanlang:",
            parse_mode="HTML",
            reply_markup=smm_platforms_kb(),
        )
    elif msg == "📱 Virtual nomer":
        await update.message.reply_text(
            "📱 <b>Virtual nomer</b>\nServisni tanlang (Telegram, WhatsApp, Google):",
            parse_mode="HTML",
            reply_markup=sms_services_kb(),
        )
    elif msg == "💰 Balans":
        bal = get_balance(user.id)
        await update.message.reply_text(
            f"💰 Joriy balans: <b>{bal:,} so‘m</b>",
            parse_mode="HTML",
        )
    elif msg == "💳 Balansni to‘ldirish":
        await update.message.reply_text(
            "💳 <b>Balansni to‘ldirish</b>\n"
            f"To‘ldirish uchun Checkout.uz tugmasini bosing yoki {ADMIN_USERNAME} ga murojaat qiling.",
            parse_mode="HTML",
            reply_markup=topup_kb(),
        )
    elif msg == "📦 Buyurtmalarim":
        sms_rows = db.execute(
            "SELECT service, phone, charged_cost, status, code FROM sms_orders WHERE user_id = ? ORDER BY id DESC LIMIT 5",
            (user.id,),
        ).fetchall()
        lines = []
        for s, p, cost, st, c in sms_rows:
            code_part = f" | kod: <code>{c}</code>" if c else ""
            lines.append(f"• 📱 {s.upper()} <code>{p}</code> ({cost:,} so‘m, {st}){code_part}")
        for x in orders.get(user.id, [])[-5:]:
            lines.append(f"• {x}")
        text = "📦 Hozircha bo‘sh." if not lines else "📦 <b>Buyurtmalar:</b>\n" + "\n".join(lines)
        await update.message.reply_text(text, parse_mode="HTML")
    elif msg == "📘 Qo‘llanma":
        await update.message.reply_text(
            "📘 <b>Qo‘llanma markazi</b>", parse_mode="HTML", reply_markup=guide_kb()
        )
    elif msg == "⚙️ Sozlamalar / Yordam":
        await update.message.reply_text(
            f"⚙️ Til: O‘zbekcha\n👨‍💻 Admin: {ADMIN_USERNAME}"
        )


async def handle_callbacks(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    data = query.data
    user = query.from_user
    user_id = user.id

    if data == "check_sub":
        if await is_subscribed(context.bot, user_id):
            await query.answer("✅ Obuna tasdiqlandi!", show_alert=False)
            try:
                await query.message.delete()
            except Exception:
                pass
            await send_welcome(query.message, user)
        else:
            await query.answer(
                f"❗️ Hali {REQUIRED_CHAT} guruhiga a’zo bo‘lmadingiz!",
                show_alert=True,
            )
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
            await query.edit_message_text(
                "➕ <code>user_id summa</code> ko‘rinishida yuboring:", parse_mode="HTML"
            )
        elif data == "adm:reset1m":
            set_balance(user_id, ADMIN_FLOOR_BALANCE)
            await query.edit_message_text(
                f"♻️ Admin balansi <b>{ADMIN_FLOOR_BALANCE:,} so‘m</b> ga tiklandi.",
                parse_mode="HTML",
            )
        elif data == "adm:broadcast":
            context.user_data["admin_step"] = "broadcast"
            await query.edit_message_text(
                "📢 Barcha foydalanuvchilarga yuboriladigan xabarni kiriting:", parse_mode="HTML"
            )
        elif data == "adm:stats":
            users_cnt = db.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            paid_cnt = db.execute("SELECT COUNT(*) FROM payments WHERE status = 'PAID'").fetchone()[0]
            sms_cnt = db.execute("SELECT COUNT(*) FROM sms_orders").fetchone()[0]
            await query.edit_message_text(
                f"📊 <b>Statistika</b>\n• Foydalanuvchilar: <b>{users_cnt}</b>\n• To‘lovlar: <b>{paid_cnt}</b>\n• SMS buyurtmalar: <b>{sms_cnt}</b>",
                parse_mode="HTML",
            )
        elif data == "des:banner":
            context.user_data["admin_step"] = "banner"
            await query.edit_message_text(
                "✏️ Yangi banner matnini yuboring (HTML qo‘llab-quvvatlanadi):",
                parse_mode="HTML",
            )
        elif data.startswith("des:emoji:"):
            em = data.split(":", 2)[2]
            set_setting("theme_emoji", em)
            await query.edit_message_text(f"✅ Emoji <b>{em}</b> ga o‘zgartirildi.", parse_mode="HTML")
    elif data == "pay:start":
        if not (CHECKOUT_API_KEY or CHECKOUT_SHOP_ID or CHECKOUT_PAY_URL):
            await query.edit_message_text(
                f"⚠️ Checkout.uz hali sozlanmagan. Balans uchun {ADMIN_USERNAME} ga murojaat qiling.",
                parse_mode="HTML",
            )
            return
        context.user_data["pay_step"] = "amount"
        await query.edit_message_text(
            f"💳 To‘ldirmoqchi bo‘lgan summani kiriting (kamida <b>{CHECKOUT_MIN_AMOUNT:,} so‘m</b>):",
            parse_mode="HTML",
        )
    elif data.startswith("pay_chk:"):
        inv_id = data.split(":", 1)[1]
        row = db.execute(
            "SELECT user_id, amount, status FROM payments WHERE invoice_id = ? AND user_id = ?",
            (inv_id, user_id),
        ).fetchone()
        if not row:
            await query.edit_message_text("⚠️ Hisob topilmadi.")
            return
        uid, amt, st = int(row[0]), int(row[1]), str(row[2])
        if st == "PAID":
            await query.edit_message_text(
                f"✅ Bu hisob allaqachon tasdiqlangan (<b>{amt:,} so‘m</b>).",
                parse_mode="HTML",
            )
            return
        paid, api_amt, api_status = await checkout_check_status(inv_id)
        if paid:
            credited, _, _ = mark_payment_paid(inv_id, ext_id=inv_id)
            if credited:
                credit_amt = api_amt if api_amt > 0 else amt
                await query.edit_message_text(
                    f"✅ To‘lov tasdiqlandi! Balansga <b>{credit_amt:,} so‘m</b> qo‘shildi.",
                    parse_mode="HTML",
                )
            else:
                await query.edit_message_text(
                    f"✅ Bu hisob allaqachon tasdiqlangan (<b>{amt:,} so‘m</b>).",
                    parse_mode="HTML",
                )
        else:
            await query.edit_message_text(
                f"⏳ Holat: <code>{api_status}</code>. To‘lovdan so‘ng yana bosing.",
                parse_mode="HTML",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("🔄 To‘lovni tekshirish", callback_data=f"pay_chk:{inv_id}")],
                    [InlineKeyboardButton("⬅️ Yopish", callback_data="close_menu")],
                ]),
            )
    elif data == "sms_back":
        await query.edit_message_text(
            "📱 <b>Virtual nomer</b>\nServisni tanlang (Telegram, WhatsApp, Google):",
            parse_mode="HTML",
            reply_markup=sms_services_kb(),
        )
    elif data.startswith("sms_srv:"):
        srv = data.split(":", 1)[1]
        await query.edit_message_text(
            f"📱 <b>{srv.upper()}</b> uchun davlatni tanlang:",
            parse_mode="HTML",
            reply_markup=sms_countries_kb(srv),
        )
    elif data.startswith("sms_buy:"):
        _, srv, country = data.split(":", 2)
        if srv == "go":
            act_id, phone, charged, info = await hero_get_number(srv, country)
        else:
            act_id, phone, charged, info = await vak_get_number(srv, country)

        if not act_id or not phone:
            hint = (
                "Bu davlatda hozir bo‘sh nomer yo‘q, boshqa davlatni tanlang."
                if info in ("noNumber", "NO_NUMBERS")
                else f"Sabab: <code>{info}</code>"
            )
            await query.edit_message_text(
                f"⚠️ Nomer olinmadi (<b>{srv.upper()}</b>).\n{hint}",
                parse_mode="HTML",
                reply_markup=sms_countries_kb(srv),
            )
            return

        bal = get_balance(user_id)
        if bal < charged:
            if act_id.startswith("hero_"):
                await hero_cancel(act_id)
            else:
                await vak_set_status(act_id, "end")
            await query.edit_message_text(
                f"❌ Balans yetarli emas, nomer bekor qilindi.\n💵 Kerak: <b>{charged:,} so‘m</b> | 💰 Sizda: <b>{bal:,} so‘m</b>",
                parse_mode="HTML",
            )
            return

        set_balance(user_id, bal - charged)
        ensure_admin_balance(user_id)
        with db:
            db.execute(
                """
                INSERT INTO sms_orders (
                    user_id, service, country, activation_id, phone, charged_cost, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, 'WAIT', ?)
                """,
                (user_id, srv, country, act_id, phone, charged, int(time.time())),
            )
        await query.edit_message_text(
            "✅ <b>Virtual nomer olindi!</b>\n"
            f"• Servis: <b>{srv.upper()}</b>\n"
            f"• Nomer: <code>{phone}</code>\n"
            f"• Narx: <b>{charged:,} so‘m</b>\n"
            f"• ID: <code>{act_id}</code>",
            parse_mode="HTML",
            reply_markup=sms_active_kb(act_id),
        )
    elif data.startswith("sms_chk:"):
        act_id = data.split(":", 1)[1]
        code = await (
            hero_get_sms(act_id) if act_id.startswith("hero_") else vak_get_sms(act_id)
        )
        if code:
            with db:
                db.execute(
                    "UPDATE sms_orders SET status = 'RECEIVED', code = ? WHERE activation_id = ? AND user_id = ?",
                    (code, act_id, user_id),
                )
            await query.edit_message_text(
                f"📩 <b>SMS kod keldi!</b>\n• ID: <code>{act_id}</code>\n• Kod: <code>{code}</code>",
                parse_mode="HTML",
            )
        else:
            await query.edit_message_text(
                "⏳ Kod hali kelmadi. Birozdan so‘ng qayta tekshiring.",
                parse_mode="HTML",
                reply_markup=sms_active_kb(act_id),
            )
    elif data.startswith("sms_cancel:"):
        act_id = data.split(":", 1)[1]
        if act_id.startswith("hero_"):
            await hero_cancel(act_id)
        else:
            await vak_set_status(act_id, "end")
        row = db.execute(
            "SELECT charged_cost, status FROM sms_orders WHERE activation_id = ? AND user_id = ?",
            (act_id, user_id),
        ).fetchone()
        if row and row[1] == "WAIT":
            refund = int(row[0] or 0)
            if refund > 0:
                set_balance(user_id, get_balance(user_id) + refund)
            with db:
                db.execute(
                    "UPDATE sms_orders SET status = 'CANCELLED' WHERE activation_id = ? AND user_id = ?",
                    (act_id, user_id),
                )
        await query.edit_message_text(
            f"❌ Nomer bekor qilindi (<code>{act_id}</code>).", parse_mode="HTML"
        )
    elif data.startswith("smm_plat:"):
        plat = data.split(":", 1)[1]
        all_svc = await smm_get_services()
        items = select_balanced_services(all_svc, plat)
        if not items:
            await query.edit_message_text(
                "⚠️ TopSMM’dan xizmatlar kelmadi. API kalitni tekshiring."
            )
            return
        rows = []
        for svc in items:
            rate_1k = calc_rate_1k(svc)
            if rate_1k is None:
                continue
            sid = str(svc.get("service"))
            tag = (
                "📣" if plat == "telegram"
                else ("🎬" if plat == "youtube"
                else ("📸" if plat == "instagram"
                else ("⭐️" if is_premium_service(svc) else "👤")))
            )
            name = str(svc.get("name", "Xizmat"))[:28]
            rows.append([
                InlineKeyboardButton(
                    f"{tag} {name} ({rate_1k:,.2f}/1k)", callback_data=f"smm_svc:{sid}"
                )
            ])
        if not rows:
            await query.edit_message_text("⚠️ TopSMM’da narxi mavjud xizmat topilmadi.")
            return
        rows.append([InlineKeyboardButton("⬅️ Yopish", callback_data="close_menu")])
        await query.edit_message_text(
            f"🔥 <b>{plat.upper()}</b> xizmatlari:",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(rows),
        )
    elif data.startswith("smm_svc:"):
        sid = data.split(":", 1)[1]
        svc = next((s for s in services_cache if str(s.get("service")) == sid), None)
        if not svc:
            for preset_list in DEFAULT_SMM_PRESETS.values():
                svc = next((s for s in preset_list if str(s.get("service")) == sid), None)
                if svc:
                    break
        svc = svc or {}
        rate_1k = calc_rate_1k(svc)
        if rate_1k is None:
            await query.edit_message_text("⚠️ Xizmat narxi topilmadi.")
            return
        context.user_data["smm_svc_id"] = sid
        context.user_data["smm_svc_name"] = str(svc.get("name", f"Service {sid}"))
        context.user_data["smm_rate_1k"] = rate_1k
        context.user_data["smm_step"] = "link"
        await query.edit_message_text(
            f"🔥 <b>{context.user_data['smm_svc_name']}</b>\n"
            f"💵 Narx: <b>{rate_1k:,.2f} / 1000</b>\n"
            "Havola (<code>https://...</code>) yoki <code>@username</code> yuboring:",
            parse_mode="HTML",
        )
    elif data == "guide:smm":
        await query.edit_message_text(
            "📘 Platformani tanlang → kerakli xizmatni oling → havola va miqdor yuboring."
        )
    elif data == "guide:sms":
        await query.edit_message_text(
            "📘 Servisni tanlang → davlatni bosing → nomer oling → SMS kodni tekshiring."
        )


async def checkout_webhook(request: web.Request) -> web.Response:
    raw_body = await request.text()
    logger.info("Checkout webhook headers=%s body=%s", dict(request.headers), raw_body[:600])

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

    if not isinstance(payload, dict):
        return web.json_response({"ok": False, "error": "invalid payload"}, status=400)

    is_paid, _, status = _is_paid_payload(payload)
    if not is_paid:
        return web.json_response({"ok": True, "credited": False, "status": status})

    data_obj = payload.get("data") if isinstance(payload.get("data"), dict) else {}
    payment = payload.get("payment") if isinstance(payload.get("payment"), dict) else {}

    candidates = [
        payment.get("_id"),
        data_obj.get("id"),
        payment.get("id"),
        data_obj.get("uuid"),
        data_obj.get("invoice_id"),
        payload.get("invoice_id"),
        payload.get("order_id"),
        payload.get("uuid"),
        payload.get("_uuid"),
        payload.get("payment_id"),
        payment.get("_uuid"),
        payment.get("uuid"),
    ]
    inv_ids = [str(c).strip() for c in candidates if c is not None and str(c).strip()]

    primary_ext = inv_ids[0] if inv_ids else None
    for inv_id in inv_ids:
        credited, _, _ = mark_payment_paid(inv_id, ext_id=primary_ext)
        if credited:
            return web.json_response({"ok": True, "credited": True, "invoice_id": inv_id})

    user_id = payload.get("user_id") or data_obj.get("user_id")
    amount = (
        data_obj.get("amount")
        or payment.get("_amount")
        or payment.get("amount")
        or payload.get("amount")
    )

    if user_id and amount and primary_ext:
        try:
            uid = int(user_id)
            amt = int(float(amount))
        except Exception:
            return web.json_response({"ok": False, "error": "invalid amount/user_id"}, status=400)
        if amt > 0:
            now = int(time.time())
            with db:
                seen = db.execute(
                    "SELECT invoice_id FROM paid_external_ids WHERE ext_id = ?",
                    (primary_ext,),
                ).fetchone()
                if seen:
                    return web.json_response({"ok": True, "credited": False, "duplicate": True})
                cur = db.execute(
                    "INSERT OR IGNORE INTO payments (invoice_id, user_id, amount, status, created_at, paid_at) VALUES (?, ?, ?, 'PAID', ?, ?)",
                    (primary_ext, uid, amt, now, now),
                )
                if cur.rowcount > 0:
                    db.execute(
                        "INSERT OR IGNORE INTO paid_external_ids (ext_id, invoice_id, paid_at) VALUES (?, ?, ?)",
                        (primary_ext, primary_ext, now),
                    )
                    db.execute(
                        """
                        INSERT INTO balances (user_id, balance) VALUES (?, ?)
                        ON CONFLICT(user_id) DO UPDATE SET balance = balance + excluded.balance
                        """,
                        (uid, amt),
                    )
                    return web.json_response(
                        {"ok": True, "credited": True, "invoice_id": primary_ext}
                    )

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
