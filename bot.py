import asyncio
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
ADMIN_ID = int(os.environ.get("ADMIN_ID", "0"))
ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME", "@kenzo_youtuber").strip()
if not ADMIN_USERNAME.startswith("@"):
    ADMIN_USERNAME = f"@{ADMIN_USERNAME}"
PORT = int(os.environ.get("PORT", "10000"))


def clean_url(raw: str, default: str) -> str:
    val = (raw or "").strip()
    md_match = re.match(r"^\[[^\]]*\]\((https?://[^)]+)\)$", val)
    if md_match:
        val = md_match.group(1)
    val = val.strip("[]()<>\"' ")
    return val or default


# Nakrutka: TopSMM (+20% ustama hisobda saqlanadi, matnda ko'rsatilmaydi)
SMM_API_URL = clean_url(os.environ.get("SMM_API_URL", ""), "https://topsmm.uz/api/v2")
SMM_API_KEY = os.environ.get("SMM_API_KEY", "").strip()
SMM_MARKUP_PCT = 20.0

# Virtual nomer: Vak-SMS API
VAKSMS_API_URL = clean_url(os.environ.get("VAKSMS_API_URL", ""), "https://vak-sms.com/api")
VAKSMS_API_KEY = os.environ.get("VAKSMS_API_KEY", "").strip()
SMS_MARKUP_PCT = float(os.environ.get("SMS_MARKUP_PCT", "20"))
VAKSMS_TG_PRICE = int(os.environ.get("VAKSMS_TG_PRICE", "25000"))

# TG nomerlar (baza ichidagi ombor)
TG_ACCOUNT_PRICE = int(os.environ.get("TG_ACCOUNT_PRICE", "25000"))

MAIN_MENU_BUTTONS = {
    "🔥 Nakrutka (SMM)",
    "📱 Virtual nomer",
    "📲 TG nomerlar",
    "💰 Balans",
    "📦 Buyurtmalarim",
    "📘 Qo‘llanma",
    "⚙️ Sozlamalar / Yordam",
}

SMS_COUNTRIES = [
    ("🇺🇿 O‘zbekiston", "uz"),
    ("🇷🇺 Rossiya", "ru"),
    ("🇮🇩 Indoneziya", "id"),
    ("🇺🇸 AQSH", "us"),
]

SMS_SERVICE_MAP = {
    "tg": "tg",
    "wa": "wa",
    "yt": "yt",
}

DB_PATH = os.environ.get("DB_PATH", "bot_data.db")


def init_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS balances (user_id INTEGER PRIMARY KEY, balance INTEGER NOT NULL DEFAULT 0)"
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
        CREATE TABLE IF NOT EXISTS tg_accounts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            phone TEXT NOT NULL,
            note TEXT DEFAULT '',
            price INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'FREE',
            buyer_id INTEGER DEFAULT 0,
            sold_at INTEGER DEFAULT 0
        )
        """
    )
    conn.commit()
    return conn


db = init_db()
orders: dict[int, list[str]] = {}
services_cache: list[dict] = []


def is_admin(user_id: int) -> bool:
    return bool(ADMIN_ID and user_id == ADMIN_ID)


def get_balance(user_id: int) -> int:
    row = db.execute(
        "SELECT balance FROM balances WHERE user_id = ?", (user_id,)
    ).fetchone()
    return int(row[0]) if row else 0


def set_balance(user_id: int, amount: int) -> None:
    db.execute(
        """
        INSERT INTO balances (user_id, balance) VALUES (?, ?)
        ON CONFLICT(user_id) DO UPDATE SET balance = excluded.balance
        """,
        (user_id, max(0, amount)),
    )
    db.commit()


def clear_user_steps(context: ContextTypes.DEFAULT_TYPE) -> None:
    context.user_data.pop("smm_step", None)


def main_menu() -> ReplyKeyboardMarkup:
    keyboard = [
        [KeyboardButton("🔥 Nakrutka (SMM)"), KeyboardButton("📱 Virtual nomer")],
        [KeyboardButton("📲 TG nomerlar"), KeyboardButton("💰 Balans")],
        [KeyboardButton("📦 Buyurtmalarim"), KeyboardButton("📘 Qo‘llanma")],
        [KeyboardButton("⚙️ Sozlamalar / Yordam")],
    ]
    return ReplyKeyboardMarkup(keyboard, resize_keyboard=True)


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
        [InlineKeyboardButton("YouTube", callback_data="sms_srv:yt")],
        [InlineKeyboardButton("⬅️ Yopish", callback_data="close_menu")],
    ])


def sms_countries_kb(srv: str) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(label, callback_data=f"sms_buy:{srv}:{code}")]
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


def tg_accounts_kb(free_count: int) -> InlineKeyboardMarkup:
    rows = []
    if free_count > 0:
        rows.append([
            InlineKeyboardButton(
                f"🛒 1 ta TG nomer olish ({TG_ACCOUNT_PRICE:,} so‘m)",
                callback_data="tgacc:buy",
            )
        ])
    rows.append([InlineKeyboardButton("⬅️ Yopish", callback_data="close_menu")])
    return InlineKeyboardMarkup(rows)


def guide_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🔥 SMM qo‘llanma", callback_data="guide:smm"),
            InlineKeyboardButton("📱 Virtual nomer", callback_data="guide:sms"),
        ],
        [InlineKeyboardButton("⬅️ Yopish", callback_data="close_menu")],
    ])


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
    charged = (
        max(1, int(round(base_price * (1.0 + SMS_MARKUP_PCT / 100.0))))
        if base_price > 0
        else VAKSMS_TG_PRICE
    )
    if act_id and phone:
        return str(act_id), str(phone), charged, "OK"
    return None, None, charged, str(res)


async def vak_get_sms(activation_id: str) -> str | None:
    res = await vak_get("getSmsCode", {"idNum": activation_id})
    code = res.get("smsCode") or res.get("code")
    return str(code).strip() if code else None


async def vak_set_status(activation_id: str, status: str) -> dict:
    return await vak_get("setStatus", {"idNum": activation_id, "status": status})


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
    plat_services = [
        svc
        for svc in all_services
        if plat_l in f"{svc.get('name', '')} {svc.get('category', '')}".lower()
    ]
    normal = [s for s in plat_services if not is_premium_service(s)]
    premium = [s for s in plat_services if is_premium_service(s)]
    selected = normal[:6] + premium[:3]
    return selected or plat_services[:8]


def calc_rate_1k(svc: dict) -> float | None:
    try:
        raw_rate = float(svc.get("rate", 0))
        if raw_rate > 0:
            return round(raw_rate * (1.0 + SMM_MARKUP_PCT / 100.0), 2)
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


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    clear_user_steps(context)
    user = update.effective_user
    bal = get_balance(user.id)
    await update.message.reply_text(
        "✨ <b>Kenzo Smm</b> — tezkor servis boti\n"
        f"👤 {user.first_name} | 🆔 <code>{user.id}</code>\n"
        f"💰 Balans: <b>{bal:,} so‘m</b>\n\n"
        "Kerakli bo‘limni tanlang:",
        parse_mode="HTML",
        reply_markup=main_menu(),
    )


async def admin_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id):
        return
    free_cnt = db.execute(
        "SELECT COUNT(*) FROM tg_accounts WHERE status = 'FREE'"
    ).fetchone()[0]
    sold_cnt = db.execute(
        "SELECT COUNT(*) FROM tg_accounts WHERE status = 'SOLD'"
    ).fetchone()[0]
    await update.message.reply_text(
        "👨‍💻 <b>Admin panel (@kenzosmmbot)</b>\n"
        f"• Admin: <b>{ADMIN_USERNAME}</b>\n"
        f"• TopSMM API: <b>{'OK' if SMM_API_KEY else 'YO‘Q'}</b>\n"
        f"• Vak-SMS API: <b>{'OK' if VAKSMS_API_KEY else 'YO‘Q'}</b>\n"
        f"• TG nomerlar: <b>{free_cnt}</b> bo‘sh | <b>{sold_cnt}</b> sotilgan\n"
        "• Buyruqlar: <code>/addbal id summa</code>, <code>/addtg +99890... | izoh</code>",
        parse_mode="HTML",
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


async def addtg_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id):
        return
    raw = " ".join(context.args).strip()
    if not raw:
        await update.message.reply_text(
            "Ishlatish: <code>/addtg +998901234567 | 2FA/session izoh</code>",
            parse_mode="HTML",
        )
        return
    if "|" in raw:
        phone, note = [x.strip() for x in raw.split("|", 1)]
    else:
        phone, note = raw, ""
    db.execute(
        "INSERT INTO tg_accounts (phone, note, price, status) VALUES (?, ?, ?, 'FREE')",
        (phone, note, TG_ACCOUNT_PRICE),
    )
    db.commit()
    await update.message.reply_text(
        f"✅ TG nomer qo‘shildi: <code>{phone}</code>", parse_mode="HTML"
    )


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    msg = (update.message.text or "").strip()

    if msg in MAIN_MENU_BUTTONS:
        clear_user_steps(context)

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
        order_id = res.get("order", "N/A")
        orders.setdefault(user.id, []).append(
            f"#{order_id} | {svc_name[:28]} | {qty} | -{cost:,}"
        )
        await update.message.reply_text(
            f"✅ <b>Buyurtma yuborildi!</b>\n🆔 ID: <code>{order_id}</code>\n💵 Yechildi: <b>{cost:,} so‘m</b>\n💰 Qolgan balans: <b>{new_bal:,} so‘m</b>",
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
            "📱 <b>Virtual nomer (Vak-SMS)</b>\nServisni tanlang (Telegram, WhatsApp, YouTube):",
            parse_mode="HTML",
            reply_markup=sms_services_kb(),
        )
    elif msg == "📲 TG nomerlar":
        free_cnt = db.execute(
            "SELECT COUNT(*) FROM tg_accounts WHERE status = 'FREE'"
        ).fetchone()[0]
        await update.message.reply_text(
            "📲 <b>TG nomerlar</b>\n"
            f"• Mavjud: <b>{free_cnt} ta</b>\n"
            f"• Narxi: <b>{TG_ACCOUNT_PRICE:,} so‘m</b>",
            parse_mode="HTML",
            reply_markup=tg_accounts_kb(free_cnt),
        )
    elif msg == "💰 Balans":
        bal = get_balance(user.id)
        await update.message.reply_text(
            f"💰 Joriy balans: <b>{bal:,} so‘m</b>\nBalansni to‘ldirish uchun {ADMIN_USERNAME} ga murojaat qiling.",
            parse_mode="HTML",
        )
    elif msg == "📦 Buyurtmalarim":
        sms_rows = db.execute(
            "SELECT service, phone, charged_cost, status, code FROM sms_orders WHERE user_id = ? ORDER BY id DESC LIMIT 5",
            (user.id,),
        ).fetchall()
        tg_rows = db.execute(
            "SELECT phone, price FROM tg_accounts WHERE buyer_id = ? AND status = 'SOLD' ORDER BY sold_at DESC LIMIT 5",
            (user.id,),
        ).fetchall()
        lines = []
        for s, p, cost, st, c in sms_rows:
            code_part = f" | kod: <code>{c}</code>" if c else ""
            lines.append(f"• 📱 {s.upper()} <code>{p}</code> ({cost:,} so‘m, {st}){code_part}")
        for p, pr in tg_rows:
            lines.append(f"• 📲 TG nomer <code>{p}</code> ({pr:,} so‘m)")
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
    await query.answer()
    data = query.data
    user_id = query.from_user.id

    if data == "close_menu":
        clear_user_steps(context)
        await query.message.delete()
    elif data == "sms_back":
        await query.edit_message_text(
            "📱 <b>Virtual nomer (Vak-SMS)</b>\nServisni tanlang (Telegram, WhatsApp, YouTube):",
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
        act_id, phone, charged, info = await vak_get_number(srv, country)
        if not act_id or not phone:
            await query.edit_message_text(
                f"⚠️ Nomer olinmadi (<b>{srv.upper()}</b>).\nSabab: <code>{info}</code>",
                parse_mode="HTML",
                reply_markup=sms_countries_kb(srv),
            )
            return

        bal = get_balance(user_id)
        if bal < charged:
            await vak_set_status(act_id, "end")
            await query.edit_message_text(
                f"❌ Balans yetarli emas, nomer bekor qilindi.\n💵 Kerak: <b>{charged:,} so‘m</b> | 💰 Sizda: <b>{bal:,} so‘m</b>",
                parse_mode="HTML",
            )
            return

        set_balance(user_id, bal - charged)
        db.execute(
            """
            INSERT INTO sms_orders (
                user_id, service, country, activation_id, phone, charged_cost, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, 'WAIT', ?)
            """,
            (user_id, srv, country, act_id, phone, charged, int(time.time())),
        )
        db.commit()
        await query.edit_message_text(
            "✅ <b>Virtual nomer olindi (Vak-SMS)!</b>\n"
            f"• Servis: <b>{srv.upper()}</b>\n"
            f"• Nomer: <code>{phone}</code>\n"
            f"• Narx: <b>{charged:,} so‘m</b>\n"
            f"• ID: <code>{act_id}</code>",
            parse_mode="HTML",
            reply_markup=sms_active_kb(act_id),
        )
    elif data.startswith("sms_chk:"):
        act_id = data.split(":", 1)[1]
        code = await vak_get_sms(act_id)
        if code:
            db.execute(
                "UPDATE sms_orders SET status = 'RECEIVED', code = ? WHERE activation_id = ? AND user_id = ?",
                (code, act_id, user_id),
            )
            db.commit()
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
        await vak_set_status(act_id, "end")
        row = db.execute(
            "SELECT charged_cost, status FROM sms_orders WHERE activation_id = ? AND user_id = ?",
            (act_id, user_id),
        ).fetchone()
        if row and row[1] == "WAIT":
            refund = int(row[0] or 0)
            if refund > 0:
                set_balance(user_id, get_balance(user_id) + refund)
            db.execute(
                "UPDATE sms_orders SET status = 'CANCELLED' WHERE activation_id = ? AND user_id = ?",
                (act_id, user_id),
            )
            db.commit()
        await query.edit_message_text(
            f"❌ Nomer bekor qilindi (<code>{act_id}</code>).", parse_mode="HTML"
        )
    elif data == "tgacc:buy":
        bal = get_balance(user_id)
        if bal < TG_ACCOUNT_PRICE:
            await query.edit_message_text(
                f"❌ Balans yetarli emas!\n💵 Kerak: <b>{TG_ACCOUNT_PRICE:,} so‘m</b> | 💰 Sizda: <b>{bal:,} so‘m</b>",
                parse_mode="HTML",
            )
            return
        row = db.execute(
            "SELECT id, phone, note FROM tg_accounts WHERE status = 'FREE' ORDER BY id ASC LIMIT 1"
        ).fetchone()
        if not row:
            await query.edit_message_text("⚠️ Hozircha bo‘sh TG nomer qolmagan.")
            return
        acc_id, phone, note = row
        set_balance(user_id, bal - TG_ACCOUNT_PRICE)
        db.execute(
            "UPDATE tg_accounts SET status = 'SOLD', buyer_id = ?, sold_at = ? WHERE id = ?",
            (user_id, int(time.time()), acc_id),
        )
        db.commit()
        note_line = f"\n• Ma’lumot: <code>{note}</code>" if note else ""
        await query.edit_message_text(
            f"✅ <b>TG nomer berildi!</b>\n• Nomer: <code>{phone}</code>{note_line}\n• Yechildi: <b>{TG_ACCOUNT_PRICE:,} so‘m</b>",
            parse_mode="HTML",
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
            tag = "⭐️" if is_premium_service(svc) else "👤"
            name = str(svc.get("name", "Xizmat"))[:26]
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
            f"🔥 <b>{plat.upper()}</b> — Oddiy (👤) va Premium (⭐️):",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(rows),
        )
    elif data.startswith("smm_svc:"):
        sid = data.split(":", 1)[1]
        svc = next((s for s in services_cache if str(s.get("service")) == sid), {})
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
            "📘 Platformani tanlang → Oddiy (👤) yoki Premium (⭐️) xizmatni oling → havola va miqdor yuboring."
        )
    elif data == "guide:sms":
        await query.edit_message_text(
            "📘 Servisni tanlang → davlatni bosing → Vak-SMS orqali nomer oling → SMS kodni tekshiring."
        )


async def health_handler(request: web.Request) -> web.Response:
    return web.Response(text="OK")


async def run_all() -> None:
    tg_app = Application.builder().token(TOKEN).build()
    tg_app.add_handler(CommandHandler("start", start))
    tg_app.add_handler(CommandHandler("admin", admin_cmd))
    tg_app.add_handler(CommandHandler("addbal", addbal_cmd))
    tg_app.add_handler(CommandHandler("addtg", addtg_cmd))
    tg_app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    tg_app.add_handler(CallbackQueryHandler(handle_callbacks))

    web_app = web.Application()
    web_app.router.add_get("/", health_handler)
    web_app.router.add_get("/health", health_handler)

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
