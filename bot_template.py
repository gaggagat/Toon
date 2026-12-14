import telebot
import re
import requests
import sqlite3
import time
import schedule
import threading
import os
from telebot import types

# استيراد المتغيرات الخاصة بالبوت المصنوع من ملف config التابع له
from config import TOKEN, BTN_NAME, BTN_LINK

bot = telebot.TeleBot(TOKEN)
ADMIN_ID = 1606981331

# --- إعداد قاعدة البيانات وتحديث الجداول تلقائياً ---
def init_db():
    conn = sqlite3.connect("users_data.db")
    c = conn.cursor()
    c.execute("""CREATE TABLE IF NOT EXISTS users
                 (user_id INTEGER PRIMARY KEY,
                  name TEXT,
                  asia TEXT,
                  master TEXT,
                  zain TEXT,
                  bep20 TEXT,
                  ton_addr TEXT,
                  trc20 TEXT,
                  binance_id TEXT)""")

    # إضافة عمود القناة إذا لم يكن موجوداً في النسخة القديمة
    try:
        c.execute("ALTER TABLE users ADD COLUMN channel TEXT")
    except sqlite3.OperationalError:
        pass # العمود موجود مسبقاً

    c.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)")
    conn.commit()
    conn.close()

init_db()

def update_setting(key, value):
    conn = sqlite3.connect("users_data.db")
    c = conn.cursor()
    c.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, str(value)))
    conn.commit()
    conn.close()

def get_setting(key):
    conn = sqlite3.connect("users_data.db")
    c = conn.cursor()
    c.execute("SELECT value FROM settings WHERE key = ?", (key,))
    res = c.fetchone()
    conn.close()
    return res[0] if res else None

# --- وظيفة إرسال النسخة الاحتياطية ---
def send_backup(chat_id=ADMIN_ID):
    try:
        if os.path.exists("users_data.db"):
            with open("users_data.db", "rb") as db:
                bot.send_document(chat_id, db, caption=f"📦 نسخة قاعدة البيانات\n⏰ التوقيت: {time.strftime('%Y-%m-%d %H:%M')}")
        else:
            bot.send_message(chat_id, "⚠️ ملف قاعدة البيانات غير موجود حالياً.")
    except Exception as e:
        print(f"Error sending backup: {e}")

# --- وظيفة النشر التلقائي كل دقيقة ---
def auto_posting_loop():
    while True:
        try:
            channel_id = get_setting("pub_channel")
            if channel_id:
                ton_now = get_ton_price()
                usd_to_iqd_now = get_usd_to_iqd_price()
                usd_val = ton_now
                iqd_val = usd_val * usd_to_iqd_now
                asia_val = (iqd_val / 1000) * ASIA_PREMIUM

                response = (
                    f"<tg-emoji emoji-id='5080216385771014247'>💎</tg-emoji> <b>صرف التون الحالي :</b>\n"
                    f"━━━━━━━━━━━━━━\n"
                    f"<tg-emoji emoji-id='5080498384733734798'>💵</tg-emoji> صرف التون بالدولار : {fmt(usd_val)} $\n"
                    f"<tg-emoji emoji-id='5082652856293525265'>💳</tg-emoji> صرف التون بالماستر : {fmt(iqd_val, 0)} IQD\n"
                    f"<tg-emoji emoji-id='5077817921414105496'>🇮🇶</tg-emoji> صرف التون بالاسيا : {fmt(asia_val, 2)} AS\n"
                )
                bot.send_message(channel_id, response, parse_mode="HTML", reply_markup=get_ox_button())
        except Exception as e:
            print(f"Auto post error: {e}")
        time.sleep(60)

def setup_schedule():
    schedule.every().day.at("09:00").do(send_backup)
    schedule.every().day.at("21:00").do(send_backup)
    while True:
        schedule.run_pending()
        time.sleep(1)

threading.Thread(target=setup_schedule, daemon=True).start()
threading.Thread(target=auto_posting_loop, daemon=True).start()

# --- ميزة الرفع ---
@bot.message_handler(content_types=['document'])
def handle_database_upload(message):
    if message.from_user.id == ADMIN_ID:
        if message.document.file_name.endswith(".db"):
            try:
                file_info = bot.get_file(message.document.file_id)
                downloaded_file = bot.download_file(file_info.file_path)
                with open("users_data.db", 'wb') as new_db:
                    new_db.write(downloaded_file)
                init_db()
                bot.reply_to(message, "✅ تم رفع نسخة قاعدة البيانات وتحديثها بنجاح.")
            except Exception as e:
                bot.reply_to(message, f"❌ حدث خطأ أثناء محاولة الرفع: {e}")
        else:
            bot.reply_to(message, "⚠️ يرجى إرسال ملف ينتهي بصيغة .db حصراً.")

# --- إعدادات السوق العراقي (سحب مباشر من باينانس) ---
ASIA_PREMIUM = 1.14
STARS_WITHDRAW_USD = 13.0
STARS_BUY_USD = 15.0

def get_usd_to_iqd_price():
    """جلب سعر صرف الدولار مقابل الدينار العراقي (IQD) مباشرة من باينانس بالوقت الفعلي"""
    headers = {'User-Agent': 'Mozilla/5.0'}

    # المحاولة الأولى: من خلال P2P API الخاص بـ Binance للعملة IQD
    try:
        p2p_url = "https://p2p.binance.com/bapi/c2c/v2/friendly/c2c/adv/search"
        payload = {
            "asset": "USDT",
            "fiat": "IQD",
            "merchantCheck": False,
            "page": 1,
            "payTypes": [],
            "rows": 5,
            "tradeType": "BUY"
        }
        res = requests.post(p2p_url, json=payload, headers=headers, timeout=10)
        if res.status_code == 200:
            data = res.json()
            if "data" in data and len(data["data"]) > 0:
                prices = [float(item["adv"]["price"]) for item in data["data"] if "adv" in item and "price" in item["adv"]]
                if prices:
                    return sum(prices) / len(prices) # متوسط أسعار العروض الأولى
    except Exception:
        pass

    # المحاولة الثانية: البحث عبر أسعار التداول الفوري المباشر إذا توفر زوج IQD
    try:
        url = "https://api.binance.com/api/v3/ticker/price?symbol=USDTIQD"
        response = requests.get(url, headers=headers, timeout=10)
        if response.status_code == 200:
            data = response.json()
            if "price" in data:
                return float(data["price"])
    except Exception:
        pass

    # القيمة الاحتياطية في حال تعذر الاتصال بـ باينانس مؤقتاً
    return 1550.0

def get_ton_price():
    urls = [
        "https://api.binance.com/api/v3/ticker/price?symbol=TONUSDT",
        "https://api.coinbase.com/v2/prices/TON-USD/spot",
        "https://min-api.cryptocompare.com/data/price?fsym=TON&tsyms=USD"
    ]
    headers = {'User-Agent': 'Mozilla/5.0'}
    for url in urls:
        try:
            response = requests.get(url, headers=headers, timeout=10)
            if response.status_code == 200:
                data = response.json()
                if "price" in data: return float(data["price"])
                if "data" in data and "amount" in data["data"]: return float(data["data"]["amount"])
                if "USD" in data: return float(data["USD"])
        except: continue
    return 5.38 

def fmt(num, decimal=2):
    return "{:,.{}f}".format(num, decimal)

def get_ox_button():
    markup = types.InlineKeyboardMarkup()
    btn = types.InlineKeyboardButton(BTN_NAME, url=BTN_LINK)
    markup.add(btn)
    return markup

def get_wallet_management_markup():
    markup = types.InlineKeyboardMarkup(row_width=2)
    btns = [
        types.InlineKeyboardButton("رقم الأسيا", callback_data="set_asia"),
        types.InlineKeyboardButton("رقم الماستر", callback_data="set_master"),
        types.InlineKeyboardButton("رقم الزين كاش", callback_data="set_zain"),
        types.InlineKeyboardButton("ادرس Bep20", callback_data="set_bep20"),
        types.InlineKeyboardButton("ادرس Ton", callback_data="set_ton"),
        types.InlineKeyboardButton("ادرس Trc20", callback_data="set_trc20"),
        types.InlineKeyboardButton("ايدي باينانس", callback_data="set_binance"),
        types.InlineKeyboardButton("قناتي 📢", callback_data="set_channel"),
        types.InlineKeyboardButton("⚠️ حذف كل البيانات", callback_data="delete_all"),
    ]
    markup.add(*btns)
    return markup

# لوحة أزرار مخصصة لقناتي فقط (بدون الأزرار المحذوفة)
def get_channel_management_markup():
    markup = types.InlineKeyboardMarkup(row_width=1)
    btns = [
        types.InlineKeyboardButton("📢 تعديل / اضافة قناتي", callback_data="set_channel"),
        types.InlineKeyboardButton("⚠️ حذف كل البيانات", callback_data="delete_all"),
    ]
    markup.add(*btns)
    return markup

def get_user_info_text(user_id, first_name):
    conn = sqlite3.connect("users_data.db")
    c = conn.cursor()
    c.execute("SELECT name, asia, master, zain, bep20, ton_addr, trc20, binance_id FROM users WHERE user_id = ?", (user_id,))
    d = c.fetchone()
    conn.close()
    name = d[0] if d and d[0] else first_name
    if not d: return f"👤 معلومات المحفظة لـ {name}:\n\n• لم تقم بتسجيل بيانات بعد."
    fields = [
        (f"<tg-emoji emoji-id='5077817921414105496'>🇮🇶</tg-emoji> رقم الأسيا", d[1]),
        (f"<tg-emoji emoji-id='5082652856293525265'>💳</tg-emoji> رقم الماستر", d[2]),
        (f"<tg-emoji emoji-id='5080363269357569586'>🏦</tg-emoji> زين كاش", d[3]),
        (f"<tg-emoji emoji-id='5080404934835308111'>🔗</tg-emoji> ادريس BEP20", d[4]),
        (f"<tg-emoji emoji-id='5080216385771014247'>💎</tg-emoji> ادرس تون", d[5]),
        (f"<tg-emoji emoji-id='5080404934835308111'>⛓️</tg-emoji> ادرس TRC20", d[6]),
        (f"<tg-emoji emoji-id='5080404934835308111'>🆔</tg-emoji> ايدي باينانس", d[7]),
    ]
    info_lines = [f"• {label}   -  <code>{value}</code>" for label, value in fields if value and str(value).strip() != "" and str(value).lower() != "none"]
    if not info_lines: return f"👤 معلومات المحفظة لـ {name}:\n\n• لم تقم بتسجيل أي بيانات بعد."
    return f"👤 معلومات المحفظة لـ {name}:\n\n" + "\n".join(info_lines)

def get_user_channel_text(user_id, first_name):
    conn = sqlite3.connect("users_data.db")
    c = conn.cursor()
    try:
        c.execute("SELECT name, channel FROM users WHERE user_id = ?", (user_id,))
    except sqlite3.OperationalError:
        conn.close()
        return f"📢 قناة المستخدم {first_name}:\n\n• لم يقم بتسجيل قناته بعد."
    d = c.fetchone()
    conn.close()
    name = d[0] if d and d[0] else first_name
    channel = d[1] if d and len(d) > 1 else None

    if not channel or str(channel).strip() == "" or str(channel).lower() == "none":
        return f"📢 قناة المستخدم {name}:\n\n• لم يقم بتسجيل قناته بعد."
    return f"📢 قناة المستخدم {name}:\n\n• معرف القناة: <b>{channel}</b>"

@bot.message_handler(commands=["set_ch"])
def set_channel_cmd(message):
    if message.from_user.id == ADMIN_ID:
        msg = bot.reply_to(message, "ارسل آيدي القناة الآن (يجب أن يبدأ بـ -100) ليتم النشر التلقائي فيها كل دقيقة:")
        bot.register_next_step_handler(msg, save_channel_id)

def save_channel_id(message):
    if message.text:
        update_setting("pub_channel", message.text.strip())
        bot.reply_to(message, f"✅ تم حفظ آيدي القناة: {message.text}\nسيتم النشر التلقائي كل دقيقة.")

@bot.callback_query_handler(func=lambda call: True)
def handle_callback(call):
    user_id = call.from_user.id
    if call.message.chat.type != "private":
        bot.answer_callback_query(call.id, "التعديل متاح في الخاص فقط.", show_alert=True)
        return
    if call.data.startswith("set_") and call.data != "set_channel":
        fields = {
            "set_asia": ("رقم الأسيا", "asia"), 
            "set_master": ("رقم الماستر", "master"), 
            "set_zain": ("رقم الزين كاش", "zain"), 
            "set_bep20": ("ادرس Bep20", "bep20"), 
            "set_ton": ("ادرس Ton", "ton_addr"), 
            "set_trc20": ("ادرس Trc20", "trc20"), 
            "set_binance": ("ايدي باينانس", "binance_id")
        }
        label, db_column = fields[call.data]
        sent_msg = bot.send_message(call.message.chat.id, f"ارسل {label} الخاص بك:")
        bot.register_next_step_handler(sent_msg, process_save_step, db_column, label)
    elif call.data == "set_channel":
        sent_msg = bot.send_message(call.message.chat.id, "ارسل معرف قناتك (مثال: @e_i_4):")
        bot.register_next_step_handler(sent_msg, process_save_step, "channel", "معرف القناة")
    elif call.data == "delete_all":
        conn = sqlite3.connect("users_data.db")
        c = conn.cursor()
        c.execute("DELETE FROM users WHERE user_id = ?", (user_id,))
        conn.commit()
        conn.close()
        bot.edit_message_text("تم حذف كافة البيانات المسجلة.", call.message.chat.id, call.message.message_id)

def process_save_step(message, db_column, label):
    if message.chat.type != "private": return
    user_id = message.from_user.id
    val = message.text.strip()
    conn = sqlite3.connect("users_data.db")
    c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO users (user_id, name) VALUES (?, ?)", (user_id, message.from_user.first_name))
    try:
        c.execute(f"UPDATE users SET {db_column} = ? WHERE user_id = ?", (val, user_id))
    except sqlite3.OperationalError:
        c.execute("ALTER TABLE users ADD COLUMN channel TEXT")
        c.execute(f"UPDATE users SET {db_column} = ? WHERE user_id = ?", (val, user_id))
    conn.commit()
    conn.close()

    if db_column == "channel":
        text = get_user_channel_text(user_id, message.from_user.first_name)
        bot.send_message(message.chat.id, text, parse_mode="HTML", reply_markup=get_channel_management_markup())
    else:
        bot.send_message(message.chat.id, f"✅ تم حفظ {label} بنجاح.", reply_markup=get_wallet_management_markup())

@bot.message_handler(commands=["start", "help"])
def send_welcome(message):
    welcome_msg = (f"<b>Currency exchange bot</b> <tg-emoji emoji-id='5080509113562039998'>😌</tg-emoji>\n━━━━━━━━━━━━━━\nأرسل القيمة مباشرة لتحويلها، مثال:\n<code>100as</code> (لتحويل آسيا)\n<code>10$</code> (لتحويل الدولار)\n<code>10t</code> (لتحويل تون)\n<code>1000 نجمه</code> (لتحويل النجوم)\n\nلعرض محفظتك اكتب: رقمي\nلعرض قناتك اكتب: قناتي")
    bot.send_message(message.chat.id, welcome_msg, parse_mode="HTML", reply_markup=get_ox_button())

@bot.message_handler(commands=["get"])
def cmd_get_db(message):
    if message.from_user.id == ADMIN_ID: send_backup(message.chat.id)

@bot.message_handler(func=lambda m: m.text and m.text.strip().lower() in ["رقمي", "معلوماتي", "ادرسي", "/walit", "get_db"])
def wallet_display(message):
    if (message.text.strip().lower() == "get_db" or message.text.strip().lower() == "/get") and message.from_user.id == ADMIN_ID:
        send_backup(message.chat.id)
        return
    text = get_user_info_text(message.from_user.id, message.from_user.first_name)
    if message.chat.type != "private": bot.reply_to(message, text, parse_mode="HTML")
    else: bot.send_message(message.chat.id, text, parse_mode="HTML", reply_markup=get_wallet_management_markup())

@bot.message_handler(func=lambda m: m.text and m.text.strip().lower() in ["قناتي"])
def channel_display(message):
    text = get_user_channel_text(message.from_user.id, message.from_user.first_name)
    if message.chat.type != "private": 
        bot.reply_to(message, text, parse_mode="HTML")
    else: 
        bot.send_message(message.chat.id, text, parse_mode="HTML", reply_markup=get_channel_management_markup())

@bot.message_handler(func=lambda message: True)
def handle_all_requests(message):
    text = message.text.strip().lower()
    if text.startswith("/"): return

    dev_keywords = ["المطور", "مطور", "السورس", "سورس"]
    if text in dev_keywords:
        dev_markup = types.InlineKeyboardMarkup()
        dev_markup.add(types.InlineKeyboardButton("Haider Al-Kaabi", url="https://t.me/hdhhh"))
        dev_text = 'المطور هو <a href="https://t.me/hdhhh">Haider Al-Kaabi</a>'
        try:
            photos = bot.get_user_profile_photos(ADMIN_ID)
            if photos.total_count > 0:
                bot.send_photo(message.chat.id, photos.photos[0][-1].file_id, caption=dev_text, parse_mode="HTML", reply_markup=dev_markup)
            else:
                bot.reply_to(message, dev_text, parse_mode="HTML", reply_markup=dev_markup, disable_web_page_preview=True)
        except:
            bot.reply_to(message, dev_text, parse_mode="HTML", reply_markup=dev_markup, disable_web_page_preview=True)
        return

    ton_now = get_ton_price()
    usd_to_iqd_now = get_usd_to_iqd_price()
    markup = get_ox_button()

    if text == "تون":
        usd_val = ton_now
        iqd_val = usd_val * usd_to_iqd_now
        asia_val = (iqd_val / 1000) * ASIA_PREMIUM
        response = (
            f"<tg-emoji emoji-id='5080216385771014247'>💎</tg-emoji> <b>صرف التون الحالي :</b>\n"
            f"━━━━━━━━━━━━━━\n"
            f"<tg-emoji emoji-id='5080498384733734798'>💵</tg-emoji> صرف التون بالدولار : {fmt(usd_val)} $\n"
            f"<tg-emoji emoji-id='5082652856293525265'>💳</tg-emoji> صرف التون بالماستر : {fmt(iqd_val, 0)} IQD\n"
            f"<tg-emoji emoji-id='5077817921414105496'>🇮🇶</tg-emoji> صرف التون بالاسيا : {fmt(asia_val, 2)} AS\n"
                )
        bot.reply_to(message, response, parse_mode="HTML", reply_markup=markup)
        return

    if message.reply_to_message and any(word in text for word in ['معلوماته', 'رقمه', 'ادريسه']):
        target_id = message.reply_to_message.from_user.id
        target_name = message.reply_to_message.from_user.first_name
        info_text = get_user_info_text(target_id, target_name)
        if "لم تقم بتسجيل بيانات بعد" in info_text:
            bot.reply_to(message, "⚠️ لاتوجد معلوماته داخل البوت ، لاضافة المعلومات داخل البوت ارسل ( رقمي بالخاص )")
        else: bot.reply_to(message, info_text, parse_mode="HTML")
        return

    if message.reply_to_message and any(word in text for word in ['قناته']):
        target_id = message.reply_to_message.from_user.id
        target_name = message.reply_to_message.from_user.first_name
        channel_text = get_user_channel_text(target_id, target_name)
        if "لم يقم بتسجيل قناته بعد" in channel_text:
            bot.reply_to(message, "⚠️ لا توجد قناة مسجلة لهذا المستخدم داخل البوت ، لإضافة القناة ارسل ( قناتي بالخاص )")
        else: 
            bot.reply_to(message, channel_text, parse_mode="HTML")
        return

    star_match = re.match(r"^(\d+(\.\d+)?)\s*(نجمة|نجمه)$", text)
    if star_match:
        amount = float(star_match.group(1))
        withdraw_usd = (amount / 1000) * STARS_WITHDRAW_USD
        buy_usd = (amount / 1000) * STARS_BUY_USD
        response = (
            f"<tg-emoji emoji-id='5080240514897282515'>💵</tg-emoji> عدد النجوم: ({fmt(amount, 0)})\n"
            f"━━━━━━━━━━━━━━\n"
            f"سحب الأرباح : \n"
            f"<tg-emoji emoji-id='5080498384733734798'>💵</tg-emoji> دولار: {fmt(withdraw_usd)} $\n"
            f"<tg-emoji emoji-id='5080216385771014247'>💎</tg-emoji> تون: {fmt(withdraw_usd / ton_now, 2)} TON\n"
            f"━━━━━━━━━━━━━━\n"
            f"سعر الشراء : \n"
            f"<tg-emoji emoji-id='5080498384733734798'>💵</tg-emoji> دولار: {fmt(buy_usd)} $\n"
            f"<tg-emoji emoji-id='5080216385771014247'>💎</tg-emoji> تون: {fmt(buy_usd / ton_now, 2)} TON\n"
            f"━━━━━━━━━━━━━━\n"
            f"<tg-emoji emoji-id='5080216385771014247'>💎</tg-emoji> صرف التون الحالي: {fmt(ton_now)}$"
        )
        bot.reply_to(message, response, parse_mode="HTML", reply_markup=markup)
        return

    m_match = re.match(r"^(\d+(\.\d+)?)\s*m$", text)
    if m_match:
        amount = float(m_match.group(1))
        usd_val = amount * 0.6667
        ton_val = usd_val / ton_now
        asia_val = amount * ASIA_PREMIUM
        response = (
            f"<tg-emoji emoji-id='5082652856293525265'>💳</tg-emoji> عدد الماستر: ({amount})\n"
            f"━━━━━━━━━━━━━━\n"
            f"<tg-emoji emoji-id='5080498384733734798'>💵</tg-emoji> دولار: {fmt(usd_val)} $\n"
            f"<tg-emoji emoji-id='5080216385771014247'>💎</tg-emoji> تون: {fmt(ton_val, 4)} TON\n"
            f"<tg-emoji emoji-id='5077817921414105496'>🇮🇶</tg-emoji> آسيا: {fmt(asia_val, 2)} AS\n"
            f"<tg-emoji emoji-id='5082652856293525265'>💳</tg-emoji> ماستر: {fmt(amount)} MASTER\n"
            f"━━━━━━━━━━━━━━\n"
            f"<tg-emoji emoji-id='5080216385771014247'>💎</tg-emoji> صرف التون الحالي: {fmt(ton_now)}$"
        )
        bot.reply_to(message, response, parse_mode="HTML", reply_markup=markup)
        return

    t_match = re.match(r"^(\d+(\.\d+)?)\s*t$", text)
    if t_match:
        amount = float(t_match.group(1))
        usd_total = amount * ton_now
        iqd_total = usd_total * usd_to_iqd_now
        asia_total = (iqd_total / 1000) * ASIA_PREMIUM
        stars_total = (usd_total / STARS_BUY_USD) * 1000
        response = (
            f"<tg-emoji emoji-id='5080216385771014247'>💎</tg-emoji> عدد التون: ({fmt(amount, 2)})\n"
            f"━━━━━━━━━━━━━━\n"
            f"<tg-emoji emoji-id='5080498384733734798'>💵</tg-emoji> دولار: {fmt(usd_total)} $\n"
            f"<tg-emoji emoji-id='5080216385771014247'>💎</tg-emoji> تون: {fmt(amount)} TON\n"
            f"<tg-emoji emoji-id='5077817921414105496'>🇮🇶</tg-emoji> آسيا: {fmt(asia_total, 2)} AS\n"
            f"<tg-emoji emoji-id='5082652856293525265'>💳</tg-emoji> ماستر: {fmt(iqd_total, 0)} IQD\n"
            f"<tg-emoji emoji-id='5080240514897282515'>💵</tg-emoji> نجوم: {fmt(stars_total, 0)} Stars\n"
            f"━━━━━━━━━━━━━━\n"
            f"<tg-emoji emoji-id='5080216385771014247'>💎</tg-emoji> صرف التون الحالي: {fmt(ton_now)}$"
        )
        bot.reply_to(message, response, parse_mode="HTML", reply_markup=markup)
        return

    as_match = re.match(r"^(\d+(\.\d+)?)\s*as$", text)
    if as_match:
        as_amount = float(as_match.group(1))
        iqd_val = (as_amount * 1000) / ASIA_PREMIUM
        usd_val = iqd_val / usd_to_iqd_now
        ton_val = usd_val / ton_now
        stars_val = (usd_val / STARS_BUY_USD) * 1000
        response = (
            f"<tg-emoji emoji-id='5077817921414105496'>🇮🇶</tg-emoji> عدد الاسيا: {fmt(as_amount, 2)} \n"
            f"━━━━━━━━━━━━━━\n"
            f"<tg-emoji emoji-id='5080498384733734798'>💵</tg-emoji> دولار: {fmt(usd_val)} $\n"
            f"<tg-emoji emoji-id='5080216385771014247'>💎</tg-emoji> تون: {fmt(ton_val, 2)} TON\n"
            f"<tg-emoji emoji-id='5077817921414105496'>🇮🇶</tg-emoji> آسيا: {fmt(as_amount, 2)} AS\n"
            f"<tg-emoji emoji-id='5082652856293525265'>💳</tg-emoji> ماستر: {fmt(iqd_val, 0)} IQD\n"
            f"<tg-emoji emoji-id='5080240514897282515'>💵</tg-emoji> نجوم: {fmt(stars_val, 0)} Stars\n"
            f"━━━━━━━━━━━━━━\n"
            f"<tg-emoji emoji-id='5080216385771014247'>💎</tg-emoji> صرف التون الحالي: {fmt(ton_now)}$\n"
            f"<tg-emoji emoji-id='5080498384733734798'>💵</tg-emoji> صرف الدولار الحالي: {fmt(usd_to_iqd_now, 0)}"
        )
        bot.reply_to(message, response, parse_mode="HTML", reply_markup=markup)
        return

    usd_match = re.match(r"^(\d+(\.\d+)?)\s*\$$", text)
    if usd_match:
        usd_amount = float(usd_match.group(1))
        iqd_val = usd_amount * usd_to_iqd_now
        asia_val = (iqd_val / 1000) * ASIA_PREMIUM
        ton_val = usd_amount / ton_now
        stars_val = (usd_amount / STARS_BUY_USD) * 1000
        response = (
            f"<tg-emoji emoji-id='5080498384733734798'>💵</tg-emoji> القيمة بالدولار: ({fmt(usd_amount)} $)\n"
            f"━━━━━━━━━━━━━━\n"
            f"<tg-emoji emoji-id='5082652856293525265'>💳</tg-emoji> ماستر: {fmt(iqd_val, 0)} IQD\n"
            f"<tg-emoji emoji-id='5077817921414105496'>🇮🇶</tg-emoji> آسيا: {fmt(asia_val, 2)} AS\n"
            f"<tg-emoji emoji-id='5080216385771014247'>💎</tg-emoji> تون: {fmt(ton_val, 3)} TON\n"
            f"<tg-emoji emoji-id='5080240514897282515'>💵</tg-emoji> نجوم: {fmt(stars_val, 0)} Stars\n"
            f"━━━━━━━━━━━━━━\n"
            f"<tg-emoji emoji-id='5080216385771014247'>💎</tg-emoji> صرف التون الحالي: {fmt(ton_now)}$"
        )
        bot.reply_to(message, response, parse_mode="HTML", reply_markup=markup)

if __name__ == "__main__":
    while True:
        try:
            bot.polling(none_stop=True, interval=0, timeout=20, skip_pending=True)
        except Exception as e:
            time.sleep(5)
