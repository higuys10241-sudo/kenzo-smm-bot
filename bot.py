import telebot
from telebot.types import ReplyKeyboardMarkup, KeyboardButton

TOKEN = "9119637695:AAHPWJ8G4_4iiuQ60Gslj1uJeF82QzwxU0c"
bot = telebot.TeleBot(TOKEN)

# 1. Asosiy menyu
def main_menu():
    markup = ReplyKeyboardMarkup(resize_keyboard=True)
    markup.add(KeyboardButton("🛒 Xizmatlar"), KeyboardButton("📞 Nomer olish"))
    markup.add(KeyboardButton("📦 Buyurtmalarim"), KeyboardButton("💰 Pul ishlash"))
    markup.add(KeyboardButton("💳 Mening hisobim"), KeyboardButton("💵 Hisob to'ldirish"))
    markup.add(KeyboardButton("📩 Murojaat"), KeyboardButton("🤝 Hamkorlik"))
    return markup

# 2. Xizmatlar menyusi
def services_menu():
    markup = ReplyKeyboardMarkup(resize_keyboard=True)
    markup.add(KeyboardButton("📢 Telegram xizmatlari"), KeyboardButton("📸 Instagram xizmatlari"))
    markup.add(KeyboardButton("🎵 TikTok xizmatlari"), KeyboardButton("🔙 Orqaga qaytish"))
    return markup

# 3. Nomer olish asosiy menyusi (Siz so'ragan 3 ta bo'lim)
def numbers_main_menu():
    markup = ReplyKeyboardMarkup(resize_keyboard=True)
    markup.add(KeyboardButton("✈️ Telegram nomer"), KeyboardButton("🌐 Boshqa tarmoq"))
    markup.add(KeyboardButton("🔙 Orqaga qaytish"))
    return markup

# 4. Telegram nomer uchun barcha davlatlar menyusi
def telegram_countries_menu():
    markup = ReplyKeyboardMarkup(resize_keyboard=True)
    markup.add(KeyboardButton("🇺🇿 O'zbekiston (TG)"), KeyboardButton("🇷🇺 Rossiya (TG)"))
    markup.add(KeyboardButton("🇰🇿 Qozog'iston (TG)"), KeyboardButton("🇺🇸 AQSh (TG)"))
    markup.add(KeyboardButton("🇬🇧 Buyuk Britaniya (TG)"), KeyboardButton("🇹🇷 Turkiya (TG)"))
    markup.add(KeyboardButton("🇺🇦 Ukraina (TG)"), KeyboardButton("🇩🇪 Germaniya (TG)"))
    markup.add(KeyboardButton("🔙 Orqaga qaytish"))
    return markup

# 5. Boshqa tarmoq menyusi (YouTube va Google)
def other_networks_menu():
    markup = ReplyKeyboardMarkup(resize_keyboard=True)
    markup.add(KeyboardButton("▶️ YouTube nomer tasdiqlash"), KeyboardButton("🔍 Google nomer tasdiqlash"))
    markup.add(KeyboardButton("🔙 Orqaga qaytish"))
    return markup

# 6. Hisob to'ldirish menyusi
def balance_menu():
    markup = ReplyKeyboardMarkup(resize_keyboard=True)
    markup.add(KeyboardButton("💳 Uzcard / Humo"), KeyboardButton("🌐 Click / Payme"))
    markup.add(KeyboardButton("🔙 Orqaga qaytish"))
    return markup

@bot.message_handler(commands=['start'])
def send_welcome(message):
    bot.send_message(
        message.chat.id, 
        f"Assalomu alaykum! {message.from_user.first_name}\nAsosiy menyudasiz:", 
        reply_markup=main_menu()
    )

@bot.message_handler(func=lambda message: True)
def handle_message(message):
    text = message.text
    
    # Asosiy menyuga yoki bo'lim boshiga qaytish
    if text == "🔙 Orqaga qaytish":
        bot.send_message(message.chat.id, "🏠 Asosiy menyu:", reply_markup=main_menu())
        
    # --- XIZMATLAR BO'LIMI ---
    elif text == "🛒 Xizmatlar":
        bot.send_message(message.chat.id, "✨ Kerakli tarmoqni tanlang:", reply_markup=services_menu())
        
    elif text == "📢 Telegram xizmatlari":
        bot.send_message(message.chat.id, "📌 Telegram obunachilar va ko'rishlar narxlari...")
    elif text == "📸 Instagram xizmatlari":
        bot.send_message(message.chat.id, "📌 Instagram followers va layklar narxlari...")
    elif text == "🎵 TikTok xizmatlari":
        bot.send_message(message.chat.id, "📌 TikTok prosmotr va LIKE narxlari...")
        
    # --- NOMER OLISH (ASOSIY 3 TA BO'LIM) ---
    elif text == "📞 Nomer olish":
        bot.send_message(message.chat.id, "📞 Kerakli bo'limni tanlang:", reply_markup=numbers_main_menu())
        
    # 1. Telegram nomer bo'limi
    elif text == "✈️ Telegram nomer":
        bot.send_message(message.chat.id, "🇺🇿 🇷🇺 Telegram uchun davlatni tanlang:", reply_markup=telegram_countries_menu())
        
    elif text == "🇺🇿 O'zbekiston (TG)":
        bot.send_message(message.chat.id, "🇺🇿 O'zbekiston Telegram raqami narxi: 6,000 so'm.")
    elif text == "🇷🇺 Rossiya (TG)":
        bot.send_message(message.chat.id, "🇷🇺 Rossiya Telegram raqami narxi: 9,000 so'm.")
    elif text == "🇰🇿 Qozog'iston (TG)":
        bot.send_message(message.chat.id, "🇰🇿 Qozog'iston Telegram raqami narxi: 8,000 so'm.")
    elif text == "🇺🇸 AQSh (TG)":
        bot.send_message(message.chat.id, "🇺🇸 AQSh Telegram raqami narxi: 14,000 so'm.")
    elif text == "🇬🇧 Buyuk Britaniya (TG)":
        bot.send_message(message.chat.id, "🇬🇧 Buyuk Britaniya Telegram raqami narxi: 11,000 so'm.")
    elif text == "🇹🇷 Turkiya (TG)":
        bot.send_message(message.chat.id, "🇹🇷 Turkiya Telegram raqami narxi: 10,000 so'm.")
    elif text == "🇺🇦 Ukraina (TG)":
        bot.send_message(message.chat.id, "🇺🇦 Ukraina Telegram raqami narxi: 7,000 so'm.")
    elif text == "🇩🇪 Germaniya (TG)":
        bot.send_message(message.chat.id, "🇩🇪 Germaniya Telegram raqami narxi: 12,000 so'm.")

    # 2. Boshqa tarmoq bo'limi (YouTube va Google)
    elif text == "🌐 Boshqa tarmoq":
        bot.send_message(message.chat.id, "🌐 Xizmat turini tanlang:", reply_markup=other_networks_menu())
        
    elif text == "▶️ YouTube nomer tasdiqlash":
        bot.send_message(message.chat.id, "▶️ YouTube kanalni nomer orqali tasdiqlash (SMS qabul qilish) narxi: 15,000 so'm.")
    elif text == "🔍 Google nomer tasdiqlash":
        bot.send_message(message.chat.id, "🔍 Google akkountni nomer orqali tasdiqlash (SMS qabul qilish) narxi: 15,000 so'm.")
        
    # --- HISOB TO'LDIRISH BO'LIMI ---
    elif text == "💵 Hisob to'ldirish":
        bot.send_message(message.chat.id, "💳 To'lov turini tanlang:", reply_markup=balance_menu())
        
    elif text == "💳 Uzcard / Humo":
        bot.send_message(message.chat.id, "💳 Karta: 8600 0000 0000 0000\nKarta egasi: Kenzo SMM\n\nTo'lov qilgach chekni adminga yuboring.", parse_mode="Markdown")
    elif text == "🌐 Click / Payme":
        bot.send_message(message.chat.id, "🌐 Avtomatik to'lov havolasi: click.uz/...", parse_mode="Markdown")

    # --- ODDIY BO'LIMLAR ---
    elif text == "📦 Buyurtmalarim":
        bot.send_message(message.chat.id, "📦 Sizda hozircha faol buyurtmalar yo'q.")
        
    elif text == "💰 Pul ishlash":
        bot.send_message(message.chat.id, "💰 Do'stlaringizni taklif qiling va foiz oling!\n\nSizning havolangiz: t.me/KenzoSmmBot?start=ref123", parse_mode="Markdown")
        
    elif text == "💳 Mening hisobim":
        bot.send_message(message.chat.id, f"👤 Ism: {message.from_user.first_name}\n🆔 ID: {message.from_user.id}\n💳 Balans: 0 so'm", parse_mode="Markdown")
        
    elif text == "📩 Murojaat":
        bot.send_message(message.chat.id, "📩 Savol va takliflar uchun admin: @Admin")
        
    elif text == "🤝 Hamkorlik":
        bot.send_message(message.chat.id, "🤝 Reklama va hamkorlik bo'yicha adminga yozing.")
        
    else:
        bot.send_message(message.chat.id, "Iltimos, pastdagi tugmalardan foydalaning 🔽", reply_markup=main_menu())

print("Bot ishga tushdi...")
bot.infinity_polling()
