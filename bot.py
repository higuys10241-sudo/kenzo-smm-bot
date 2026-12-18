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
SMM_MARKUP_PCT = float(os.environ.get("SMM_MARKUP_PCT", "20"))  # Ustama foiz (%)
SMM_RATE_PER_1K = int(os.environ.get("SMM_RATE_PER_1K", "15000"))  # Fallback narx

# Virtual nomer (SMS) API
SMS_API_URL = os.environ.get("SMS_API_URL", "https://sms-provider.example/stubs/handler_api.php")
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


def filter_services_by_platform(all_services: list[dict], plat: str) -> list[dict]:
    plat_l = plat.lower()
    matched = []
    for svc in all_services:
        name = str(svc.get("name", "")).lower()
        cat = str(svc.get("category", "")).lower()
        if plat_l in name or plat_l in cat:
            matched.append(svc)
    return matched[:8]


def calc_rate_1k(svc: dict) -> int:
    try:
        raw_rate = float(svc.get("rate", 0))
        if raw_rate > 0:
            return max(1, int(round(raw_rate * (1 + SMM_MARKUP_PCT / 100.0))))
    except Exception:
        pass
    return SMM_RATE_PER_1K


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
        f"• Foydalanuvchilar: <b>{len(balances)}</b>\n"
        f"• SMM API: <b>{'OK' if SMM_API_KEY else 'YO‘Q'}</b> (kesh: {len(services_cache)} xizmat)\n"
        f"• SMS API: <b>{'OK' if SMS_API_KEY else 'YO‘Q'}</b>\n"
        f"• Checkout.uz: <b>{'OK' if CHECKOUT_SECRET_KEY else 'YO‘Q'}</b>",
        parse_mode="HTML",
    )


async def addbal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if ADMIN_ID and update.effective_user.id != ADMIN_ID:
        return
    if len(context.args) != 2:
        await update.message.reply_text("Ishlatish: <code>/addbal user_id summa</code>", parse_mode="HTML")
        return
    uid = int(context.args[0])
    amt = int(context.args[1])
    balances[uid] = get_balance(uid) + amt
    await update.message.reply_text(f"✅ {uid} balansiga +{amt:,} so‘m qo‘shildi.")


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    msg = (update.message.text or "").strip()

    if context.user_data.get("smm_step") == "link":
        if not (msg.startswith("http://") or msg.startswith("https://") or msg.startswith("@")):
            await update.message.reply_text("⚠️ To‘g‘ri havola yoki <code>@username</code> yuboring.", parse_mode="HTML")
            return
        context.user_data["smm_link"] = msg
        context.user_data["smm_step"] = "qty"
        rate_1k = int(context.user_data.get("smm_rate_1k", SMM_RATE_PER_1K))
        await update.message.reply_text(
            f"🔢 Miqdorni kiriting (masalan: <code>100</code>, <code>500</code>, <code>1000</code>)\n"
            f"💵 Narx: <b>{rate_1k:,} so‘m / 1000 dona</b>",
            parse_mode="HTML",
        )
        return

    if context.user_data.get("smm_step") == "qty":
        if not msg.isdigit() or int(msg) < 10:
            await update.message.reply_text("⚠️ Miqdor kamida <code>10</code> bo‘lgan butun son bo‘lsin.", parse_mode="HTML")
            return

        qty = int(msg)
        svc_id = str(context.user_data.get("smm_svc_id", ""))
        svc_name = str(context.user_data.get("smm_svc_name", "TopSMM xizmati"))
        rate_1k = int(context.user_data.get("smm_rate_1k", SMM_RATE_PER_1K))
        link = context.user_data.get("smm_link", "")
        cost = max(1, (qty * rate_1k) // 1000)
        bal = get_balance(user.id)
        context.user_data.pop("smm_step", None)

        if bal < cost:
            await update.message.reply_text(
                f"❌ Balans yetarli emas!\n"
                f"💵 Kerak: <b>{cost:,} so‘m</b> | 💰 Sizda: <b>{bal:,} so‘m</b>",
                parse_mode="HTML",
                reply_markup=balance_kb(user.id),
            )
            return

        res = await smm_create_order(svc_id, link, qty)
        if "error" in res:
            await update.message.reply_text(f"⚠️ TopSMM xatosi: <code>{res['error']}</code>", parse_mode="HTML")
            return

        balances[user.id] = bal - cost
        order_id = res.get("order", "N/A")
        orders.setdefault(user.id, []).append(f"#{order_id} | {svc_name[:28]} | {qty} | -{cost:,}")
        await update.message.reply_text(
            f"✅ <b>Buyurtma yuborildi!</b>\n"
            f"🆔 ID: <code>{order_id}</code>\n"
            f"💵 Yechildi: <b>{cost:,} so‘m</b>\n"
            f"💰 Qolgan balans: <b>{get_balance(user.id):,} so‘m</b>",
            parse_mode="HTML",
        )
        return

    if msg == "🔥 Nakrutka (SMM)":
        context.user_data.pop("smm_step", None)
        await update.message.reply_text(
            "🔥 <b>Nakrutka (SMM)</b>\nPlatformani tanlang:",
            parse_mode="HTML",
            reply_markup=smm_platforms_kb(),
        )
    elif msg == "📱 Virtual nomer":
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("Telegram", callback_data="sms_srv:tg"), InlineKeyboardButton("WhatsApp", callback_data="sms_srv:wa")],
            [InlineKeyboardButton("⬅️ Yopish", callback_data="close_menu")],
        ])
        await update.message.reply_text("📱 Servisni tanlang:", reply
