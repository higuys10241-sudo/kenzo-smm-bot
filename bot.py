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


# TopSMM / SMM API (narx hisobida +20% ustama saqlanadi, matnda ko'rsatilmaydi)
SMM_API_URL = clean_url(os.environ.get("SMM_API_URL", ""), "https://topsmm.uz/api/v2")
SMM_API_KEY = os.environ.get("SMM_API_KEY", "").strip()
SMM_MARKUP_PCT = 20.0

# Seen.uz / SeenSMS Virtual nomer API (handler_api.php ishlatilmaydi)
SEEN_SMS_API_URL = clean_url(
    os.environ.get("SEEN_SMS_API_URL", ""), "https://seensms.uz/api/v1"
)
SEEN_SMS_API_KEY = os.environ.get("SEEN_SMS_API_KEY", "").strip()
SMS_MARKUP_PCT = float(os.environ.get("SMS_MARKUP_PCT", "20"))
SMS_SVC_TG = os.environ.get("SMS_SVC_TG", "tg").strip()
SMS_SVC_WA = os.environ.get("SMS_SVC_WA", "wa").strip()
SMS_SVC_YT = os.environ.get("SMS_SVC_YT", "yt").strip()

SMS_SERVICE_MAP = {
    "tg": SMS_SVC_TG,
    "wa": SMS_SVC_WA,
    "yt": SMS_SVC_YT,
}

SMS_COUNTRY_MAP = {
    "175": os.environ.get("SMS_CN_UZ", "175").strip(),
    "0": os.environ.get("SMS_CN_RU", "0").strip(),
    "6": os.environ.get("SMS_CN_ID", "6").strip(),
    "187": os.environ.get("SMS_CN_US", "187").strip(),
}

MAIN_MENU_BUTTONS = {
    "🔥 Nakrutka (SMM)",
    "📱 Virtual nomer",
    "💰 Balans",
    "📦 Buyurtmalarim",
    "📘 Qo‘llanma",
    "⚙️ Sozlamalar / Yordam",
}

SMS_COUNTRIES = [
    ("🇺🇿 O‘zbekiston", "175"),
    ("🇷🇺 Rossiya", "0"),
    ("🇮🇩 Indoneziya", "6"),
    ("🇺🇸 AQSH", "187"),
]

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
            base_cost INTEGER NOT NULL DEFAULT 0,
            charged_cost INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'WAIT',
            code TEXT DEFAULT '',
            created_at INTEGER NOT NULL
        )
        """
    )
    conn.commit()
    return conn


db = init_db()
orders: dict[int, list[str]] = {}
services_cache: list[dict] = []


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
        [KeyboardButton("💰 Balans"), KeyboardButton("📦 Buyurtmalarim")],
        [KeyboardButton("📘 Qo‘llanma"), KeyboardButton("⚙️ Sozlamalar / Yordam")],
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


def guide_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🔥 SMM qo‘llanma", callback_data="guide:smm"),
            InlineKeyboardButton("📱 Nomer qo‘llanma", callback_data="guide:sms"),
        ],
        [InlineKeyboardButton("⬅️ Yopish", callback_data="close_menu")],
    ])


def apply_sms_markup(base_cost: float) -> int:
    return max(1, int(round(base_cost * (1.0 + SMS_MARKUP_PCT / 100.0))))


async def seen_sms_post(payload: dict) -> dict:
    if not SEEN_SMS_API_KEY or not SEEN_SMS_API_URL:
        return {"error": "SEEN_SMS_API_KEY yoki SEEN_SMS_API_URL sozlanmagan"}
    data = {"key": SEEN_SMS_API_KEY, **payload}
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(SEEN_SMS_API_URL, data=data, timeout=25) as resp:
                text = await resp.text()
                logger.info("SeenSMS status=%s body=%s", resp.status, text[:400])
                parsed = await resp.json(content_type=None)
                return parsed if isinstance(parsed, dict) else {"raw": text}
    except Exception as exc:
        logger.exception("SeenSMS API xatosi")
        return {"error": str(exc)}


def resolve_sms_service(service_code: str) -> str:
    return SMS_SERVICE_MAP.get(service_code, service_code)


def resolve_sms_country(country: str) -> str:
    return SMS_COUNTRY_MAP.get(country, country)


async def seen_get_number(
    service_code: str, country: str
) -> tuple[str | None, str | None, float, str]:
    api_service = resolve_sms_service(service_code)
    api_country = resolve_sms_country(country)
    res = await seen_sms_post({
        "action": "numbers_get",
        "service": api_service,
        "country": api_country,
    })
    if "error" in res:
        return None, None, 0.0, str(res["error"])

    act_id = res.get("id") or res.get("activation_id") or res.get("order_id")
    phone = res.get("number") or res.get("phone")
    raw_cost = res.get("cost") or res.get("price") or 0
    try:
        base_cost = float(raw_cost)
    except Exception:
        base_cost = 0.0

    if act_id and phone:
        return str(act_id), str(phone), base_cost, "OK"
    return None, None, base_cost, str(res)


async def seen_get_status(activation_id: str) -> dict:
    return await seen_sms_post({"action": "status", "order": activation_id})


async def seen_cancel_number(activation_id: str) -> dict:
    return await seen_sms_post({"action": "cancel", "order": activation_id})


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
    if not selected:
        selected = plat_services[:8]
    return selected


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
    if ADMIN_ID and update.effective_user.id != ADMIN_ID:
        return
    await update.message.reply_text(
        "👨‍💻 <b>Admin panel (@kenzosmmbot)</b>\n"
        f"• Admin: <b>{ADMIN_USERNAME}</b>\n"
        f"• SMM API: <b>{'OK' if SMM_API_KEY else 'YO‘Q'}</b>\n"
        f"• Seen.uz SMS API: <b>{'OK' if SEEN_SMS_API_KEY else 'YO‘Q'}</b>\n"
        f"• TG / WA / YT kodlari: <code>{SMS_SVC_TG}</code> / <code>{SMS_SVC_WA}</code> / <code>{SMS_SVC_YT}</code>",
        parse_mode="HTML",
    )


async def addbal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if ADMIN_ID and update.effective_user.id != ADMIN_ID:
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
            "🔢 Miqdorni kiriting (masalan: <code>100</code>, <code>500</code>, <code>1000</code>)\n"
            f"💵 Narx: {rate_text}",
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
                "❌ Balans yetarli emas!\n"
                f"💵 Kerak: <b>{cost:,} so‘m</b> | 💰 Sizda: <b>{bal:,} so‘m</b>\n"
                f"Yordam: {ADMIN_USERNAME}",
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
            "✅ <b>Buyurtma yuborildi!</b>\n"
            f"🆔 ID: <code>{order_id}</code>\n"
            f"💵 Yechildi: <b>{cost:,} so‘m</b>\n"
            f"💰 Qolgan balans: <b>{new_bal:,} so‘m</b>",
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
            "📱 <b>Virtual nomer (Seen.uz)</b>\nServisni tanlang (Telegram, WhatsApp, YouTube):",
            parse_mode="HTML",
            reply_markup=sms_services_kb(),
        )
    elif msg == "💰 Balans":
        bal = get_balance(user.id)
        await update.message.reply_text(
            f"💰 Joriy balans: <b>{bal:,} so‘m</b>\n"
            f"Balansni to‘ldirish uchun {ADMIN_USERNAME} ga murojaat qiling.",
            parse_mode="HTML",
        )
    elif msg == "📦 Buyurtmalarim":
        sms_rows = db.execute(
            "SELECT service, phone, charged_cost, status, code FROM sms_orders WHERE user_id = ? ORDER BY id DESC LIMIT 5",
            (user.id,),
        ).fetchall()
        user_orders = orders.get(user.id, [])
        lines = []
        for s, p, cost, st, c in sms_rows:
            code_part = f" | kod: <code>{c}</code>" if c else ""
            lines.append(f"• 📱 {s.upper()} <code>{p}</code> ({cost:,} so‘m, {st}){code_part}")
        for x in user_orders[-5:]:
            lines.append(f"• {x}")
        text = (
            "📦 Hozircha bo‘sh."
            if not lines
            else "📦 <b>Buyurtmalar:</b>\n" + "\n".join(lines)
        )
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
            "📱 <b>Virtual nomer (Seen.uz)</b>\nServisni tanlang (Telegram, WhatsApp, YouTube):",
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
        act_id, phone, base_cost, info = await seen_get_number(srv, country)
        if not act_id or not phone:
            await query.edit_message_text(
                f"⚠️ Nomer olinmadi (<b>{srv.upper()}</b>).\nSabab: <code>{info}</code>",
                parse_mode="HTML",
                reply_markup=sms_countries_kb(srv),
            )
            return

        charged = apply_sms_markup(base_cost) if base_cost > 0 else 0
        bal = get_balance(user_id)
        if charged > 0 and bal < charged:
            await seen_cancel_number(act_id)
            await query.edit_message_text(
                "❌ Balans yetarli emas, nomer avtomatik bekor qilindi.\n"
                f"💵 Kerak: <b>{charged:,} so‘m</b> | 💰 Sizda: <b>{bal:,} so‘m</b>",
                parse_mode="HTML",
            )
            return

        if charged > 0:
            set_balance(user_id, bal - charged)

        db.execute(
            """
            INSERT INTO sms_orders (
                user_id, service, country, activation_id, phone, base_cost, charged_cost, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'WAIT', ?)
            """,
            (
                user_id,
                srv,
                country,
                act_id,
                phone,
                int(round(base_cost)),
                charged,
                int(time.time()),
            ),
        )
        db.commit()
        await query.edit_message_text(
            "✅ <b>Virtual nomer olindi (Seen.uz)!</b>\n"
            f"• Servis: <b>{srv.upper()}</b>\n"
            f"• Nomer: <code>{phone}</code>\n"
            f"• Narx: <b>{charged:,} so‘m</b>\n"
            f"• ID: <code>{act_id}</code>",
            parse_mode="HTML",
            reply_markup=sms_active_kb(act_id),
        )
    elif data.startswith("sms_chk:"):
        act_id = data.split(":", 1)[1]
        res = await seen_get_status(act_id)
        code = str(res.get("code") or res.get("sms") or "").strip()
        status_txt = str(res.get("status") or "").lower()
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
                f"⏳ Kod hali kelmadi (holat: <code>{status_txt or 'wait'}</code>).",
                parse_mode="HTML",
                reply_markup=sms_active_kb(act_id),
            )
    elif data.startswith("sms_cancel:"):
        act_id = data.split(":", 1)[1]
        res = await seen_cancel_number(act_id)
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
            f"❌ Nomer bekor qilindi (<code>{act_id}</code>).\nJavob: <code>{res}</code>",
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
            "📘 Servisni tanlang (Telegram, WhatsApp, YouTube) → davlatni bosing → nomer oling → SMS kodni tekshiring."
        )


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
