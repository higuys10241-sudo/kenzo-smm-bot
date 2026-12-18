import asyncio
import hashlib
import hmac
import json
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
ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME", "@kenzo_youtuber").strip()
if not ADMIN_USERNAME.startswith("@"):
    ADMIN_USERNAME = f"@{ADMIN_USERNAME}"
PORT = int(os.environ.get("PORT", "10000"))

# TopSMM / SMM API (faqat saytdagi narx + 20% ustama)
SMM_API_URL = os.environ.get("SMM_API_URL", "https://topsmm.uz/api/v2")
SMM_API_KEY = os.environ.get("SMM_API_KEY", "")
SMM_MARKUP_PCT = 20.0

# Virtual nomer (SMS) API
SMS_API_URL = os.environ.get(
    "SMS_API_URL", "https://sms-provider.example/stubs/handler_api.php"
)
SMS_API_KEY = os.environ.get("SMS_API_KEY", "")
SMS_SVC_YT = os.environ.get("SMS_SVC_YT", "yt")

# Checkout.uz
CHECKOUT_SECRET_KEY = os.environ.get("CHECKOUT_SECRET_KEY", "").strip()
CHECKOUT_API_URL = os.environ.get(
    "CHECKOUT_API_URL", "https://api.checkout.uz/v1/payments"
).strip()
CHECKOUT_PAYMENT_LINK = os.environ.get(
    "CHECKOUT_PAYMENT_LINK", "https://checkout.uz"
).strip()
CHECKOUT_WEBHOOK_SECRET = os.environ.get(
    "CHECKOUT_WEBHOOK_SECRET", CHECKOUT_SECRET_KEY
).strip()
CHECKOUT_WEBHOOK_PATH = os.environ.get("CHECKOUT_WEBHOOK_PATH", "/webhook/checkout")

MAIN_MENU_BUTTONS = {
    "🔥 Nakrutka (SMM)",
    "📱 Virtual nomer",
    "💰 Balans",
    "📦 Buyurtmalarim",
    "📘 Qo‘llanma",
    "⚙️ Sozlamalar / Yordam",
}

MIN_TOPUP_UZS = 1000
MAX_TOPUP_UZS = 50_000_000

# Vaqtinchalik xotira
balances: dict[int, int] = {}
orders: dict[int, list[str]] = {}
services_cache: list[dict] = []


def get_balance(user_id: int) -> int:
    return balances.get(user_id, 0)


def clear_user_steps(context: ContextTypes.DEFAULT_TYPE) -> None:
    context.user_data.pop("smm_step", None)
    context.user_data.pop("topup_step", None)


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


def topup_amounts_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("10 000 so‘m", callback_data="topup:10000"),
            InlineKeyboardButton("30 000 so‘m", callback_data="topup:30000"),
        ],
        [
            InlineKeyboardButton("50 000 so‘m", callback_data="topup:50000"),
            InlineKeyboardButton("100 000 so‘m", callback_data="topup:100000"),
        ],
        [InlineKeyboardButton("✍️ Boshqa summa", callback_data="topup:custom")],
        [InlineKeyboardButton("⬅️ Yopish", callback_data="close_menu")],
    ])


def balance_kb(user_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "💳 Checkout.uz (To‘lov qilish)", callback_data="pay:checkout_menu"
            )
        ],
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


def extract_payment_url(data: dict) -> str | None:
    if not isinstance(data, dict):
        return None
    for key in ("payment_url", "checkout_url", "url", "pay_url"):
        val = data.get(key)
        if isinstance(val, str) and val.startswith(("http://", "https://")):
            return val
    nested = data.get("data")
    if isinstance(nested, dict):
        return extract_payment_url(nested)
    return None


def fallback_checkout_url(user_id: int, amount_uzs: int) -> str:
    base = CHECKOUT_PAYMENT_LINK.rstrip("/") or "https://checkout.uz"
    sep = "&" if "?" in base else "?"
    return f"{base}{sep}ref={user_id}&amount={amount_uzs}"


async def create_checkout_payment(user_id: int, amount_uzs: int) -> tuple[str, bool]:
    if CHECKOUT_API_URL and CHECKOUT_SECRET_KEY:
        headers = {
            "Authorization": f"Bearer {CHECKOUT_SECRET_KEY}",
            "X-Api-Key": CHECKOUT_SECRET_KEY,
            "Content-Type": "application/json",
        }
        payload = {
            "amount": amount_uzs,
            "currency": "UZS",
            "metadata": {"user_id": user_id, "amount_uzs": amount_uzs},
        }
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    CHECKOUT_API_URL, json=payload, headers=headers, timeout=20
                ) as resp:
                    data = await resp.json(content_type=None)
                    url = extract_payment_url(data)
                    if url:
                        return url, True
                    logger.warning("Checkout API URL qaytarmadi: %s", data)
        except Exception:
            logger.exception("Checkout API xatosi")
    return fallback_checkout_url(user_id, amount_uzs), False


def verify_checkout_signature(raw_body: bytes, signature: str) -> bool:
    if not CHECKOUT_WEBHOOK_SECRET or not signature:
        return True
    expected = hmac.new(
        CHECKOUT_WEBHOOK_SECRET.encode(), raw_body, hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, signature.strip())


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


async def sms_get_number(service_code: str, country: str = "0") -> str:
    if not SMS_API_KEY:
        return "ERROR:NO_API_KEY"
    api_service = SMS_SVC_YT if service_code == "yt" else service_code
    params = {
        "api_key": SMS_API_KEY,
        "action": "getNumber",
        "service": api_service,
        "country": country,
    }
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(SMS_API_URL, params=params, timeout=20) as resp:
                return (await resp.text()).strip()
    except Exception as exc:
        logger.exception("SMS API xatosi")
        return f"ERROR:{exc}"


async def send_topup_link_message(
    target_msg, user_id: int, amount: int
) -> None:
    pay_url, is_api = await create_checkout_payment(user_id, amount)
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton(f"💳 {amount:,} so‘m to‘lash", url=pay_url)],
        [InlineKeyboardButton("⬅️ Yopish", callback_data="close_menu")],
    ])
    note = (
        "API orqali havola yaratildi."
        if is_api
        else f"To‘lovdan so‘ng chekni {ADMIN_USERNAME} ga yuboring."
    )
    await target_msg.reply_text(
        f"💳 <b>{amount:,} so‘m</b> uchun Checkout.uz havolasi tayyor.\n{note}",
        parse_mode="HTML",
        reply_markup=kb,
    )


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
        f"• Foydalanuvchilar: <b>{len(balances)}</b>\n"
        f"• SMM API: <b>{'OK' if SMM_API_KEY else 'YO‘Q'}</b> (kesh: {len(services_cache)} xizmat)\n"
        f"• Ustama: <b>+{int(SMM_MARKUP_PCT)}%</b> (TopSMM narxidan)\n"
        f"• SMS API: <b>{'OK' if SMS_API_KEY else 'YO‘Q'}</b>\n"
        f"• Checkout.uz: <b>{'API OK' if (CHECKOUT_SECRET_KEY and CHECKOUT_API_URL) else 'LINK/FALLBACK'}</b>",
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
    balances[uid] = get_balance(uid) + amt
    await update.message.reply_text(f"✅ {uid} balansiga +{amt:,} so‘m qo‘shildi.")


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    msg = (update.message.text or "").strip()

    if msg in MAIN_MENU_BUTTONS:
        clear_user_steps(context)

    if context.user_data.get("topup_step") == "custom_amount":
        cleaned = msg.replace(" ", "").replace(",", "")
        if not cleaned.isdigit():
            await update.message.reply_text(
                "⚠️ Summani faqat raqam bilan kiriting (masalan: <code>25000</code>).",
                parse_mode="HTML",
            )
            return
        amount = int(cleaned)
        if amount < MIN_TOPUP_UZS or amount > MAX_TOPUP_UZS:
            await update.message.reply_text(
                f"⚠️ Summa <b>{MIN_TOPUP_UZS:,}</b> dan <b>{MAX_TOPUP_UZS:,}</b> so‘mgacha bo‘lsin.",
                parse_mode="HTML",
            )
            return
        context.user_data.pop("topup_step", None)
        await send_topup_link_message(update.message, user.id, amount)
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
            "🔢 Miqdorni kiriting (masalan: <code>100</code>, <code>500</code>, <code>1000</code>)\n"
            f"💵 Narx (+20%): {rate_text}",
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
                f"💵 Kerak: <b>{cost:,} so‘m</b> | 💰 Sizda: <b>{bal:,} so‘m</b>",
                parse_mode="HTML",
                reply_markup=balance_kb(user.id),
            )
            return

        res = await smm_create_order(svc_id, link, qty)
        if "error" in res:
            await update.message.reply_text(
                f"⚠️ TopSMM xatosi: <code>{res['error']}</code>", parse_mode="HTML"
            )
            return

        balances[user.id] = bal - cost
        order_id = res.get("order", "N/A")
        orders.setdefault(user.id, []).append(
            f"#{order_id} | {svc_name[:28]} | {qty} | -{cost:,}"
        )
        await update.message.reply_text(
            "✅ <b>Buyurtma yuborildi!</b>\n"
            f"🆔 ID: <code>{order_id}</code>\n"
            f"💵 Yechildi: <b>{cost:,} so‘m</b>\n"
            f"💰 Qolgan balans: <b>{get_balance(user.id):,} so‘m</b>",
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
            "📱 <b>Virtual nomer</b>\nQaysi servis uchun nomer kerak?",
            parse_mode="HTML",
            reply_markup=sms_services_kb(),
        )
    elif msg == "💰 Balans":
        bal = get_balance(user.id)
        await update.message.reply_text(
            f"💰 Joriy balans: <b>{bal:,} so‘m</b>",
            parse_mode="HTML",
            reply_markup=balance_kb(user.id),
        )
    elif msg == "📦 Buyurtmalarim":
        user_orders = orders.get(user.id, [])
        text = (
            "📦 Hozircha bo‘sh."
            if not user_orders
            else "📦 <b>Buyurtmalar:</b>\n"
            + "\n".join(f"• {x}" for x in user_orders[-10:])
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

    if data == "close_menu":
        clear_user_steps(context)
        await query.message.delete()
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
            f"🔥 <b>{plat.upper()}</b> — Oddiy (👤) va Premium (⭐️) (+20%):",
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
            f"💵 Narx (+20%): <b>{rate_1k:,.2f} / 1000</b>\n"
            "Havola (<code>https://...</code>) yoki <code>@username</code> yuboring:",
            parse_mode="HTML",
        )
    elif data.startswith("sms_srv:"):
        srv = data.split(":", 1)[1]
        raw = await sms_get_number(srv)
        orders.setdefault(query.from_user.id, []).append(f"SMS ({srv}): {raw}")
        await query.edit_message_text(
            f"📱 Servis: <b>{srv.upper()}</b>\nJavob: <code>{raw}</code>",
            parse_mode="HTML",
        )
    elif data == "pay:checkout_menu":
        await query.edit_message_text(
            "💳 <b>Checkout.uz</b> — balansni to‘ldirish summasini tanlang yoki o‘zingiz kiriting:",
            parse_mode="HTML",
            reply_markup=topup_amounts_kb(),
        )
    elif data == "topup:custom":
        context.user_data.pop("smm_step", None)
        context.user_data["topup_step"] = "custom_amount"
        await query.edit_message_text(
            f"✍️ To‘ldirmoqchi bo‘lgan summani kiriting (masalan: <code>25000</code>)\n"
            f"Chegara: <b>{MIN_TOPUP_UZS:,}</b> – <b>{MAX_TOPUP_UZS:,} so‘m</b>",
            parse_mode="HTML",
        )
    elif data.startswith("topup:"):
        amount = int(data.split(":", 1)[1])
        pay_url, is_api = await create_checkout_payment(query.from_user.id, amount)
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton(f"💳 {amount:,} so‘m to‘lash", url=pay_url)],
            [InlineKeyboardButton("⬅️ Yopish", callback_data="close_menu")],
        ])
        note = (
            "API orqali havola yaratildi."
            if is_api
            else f"To‘lovdan so‘ng chekni {ADMIN_USERNAME} ga yuboring."
        )
        await query.edit_message_text(
            f"💳 <b>{amount:,} so‘m</b> uchun Checkout.uz havolasi tayyor.\n{note}",
            parse_mode="HTML",
            reply_markup=kb,
        )
    elif data == "pay:stars":
        await query.edit_message_text(
            f"⭐️ Telegram Stars hozircha test rejimida. Yordam: {ADMIN_USERNAME}"
        )
    elif data == "guide:smm":
        await query.edit_message_text(
            "📘 Platformani tanlang → Oddiy (👤) yoki Premium (⭐️) xizmatni oling → havola va miqdor yuboring."
        )
    elif data == "guide:sms":
        await query.edit_message_text(
            "📘 Servisni tanlang (Telegram, WhatsApp, YouTube) → nomer oling → SMS kodni kuting."
        )
    elif data == "guide:pay":
        await query.edit_message_text(
            f"📘 Balans → Checkout.uz → summani tanlang yoki boshqa summa kiriting. Yordam: {ADMIN_USERNAME}"
        )


async def health_handler(request: web.Request) -> web.Response:
    return web.Response(text="OK")


def make_checkout_webhook(tg_app: Application):
    async def checkout_webhook(request: web.Request) -> web.Response:
        raw_body = await request.read()
        sig = (
            request.headers.get("X-Signature")
            or request.headers.get("X-Checkout-Signature")
            or ""
        )
        if not verify_checkout_signature(raw_body, sig):
            return web.Response(status=401, text="Invalid signature")
        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except Exception:
            return web.Response(status=400, text="Invalid JSON")
        event_type = payload.get("type", "")
        meta = payload.get("data", {}).get("metadata", {})
        user_id = int(meta.get("user_id", 0) or 0)
        amount = int(meta.get("amount_uzs", 0) or 0)
        if event_type in ("payment_approved", "payment_captured") and user_id and amount > 0:
            balances[user_id] = get_balance(user_id) + amount
            await tg_app.bot.send_message(
                chat_id=user_id,
                text=f"✅ Checkout.uz to‘lovi tasdiqlandi: <b>+{amount:,} so‘m</b>",
                parse_mode="HTML",
            )
        return web.Response(status=200, text="OK")

    return checkout_webhook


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
    web_app.router.add_post(CHECKOUT_WEBHOOK_PATH, make_checkout_webhook(tg_app))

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
