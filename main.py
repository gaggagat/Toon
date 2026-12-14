import telebot
import os
import shutil
import subprocess
import sys
import signal
from telebot import types

# توكن بوت الصانع الرئيسي الخاص بك
MAKER_TOKEN = "8688124109:AAFWxgmE4N4RR-usORfSjcWqUravyLHCVLM"
ADMIN_ID = 1606981331
bot = telebot.TeleBot(MAKER_TOKEN)
user_data = {}

def get_bot_folder(token):
    token_prefix = token.split(':')[0]
    return f"bot_{token_prefix}"

# دالة لتشغيل البوت تلقائياً في الخلفية
def start_bot_process(folder_name):
    try:
        # تحديد مسار ملف التشغيل داخل المجلد
        script_path = os.path.join(folder_name, "main.py")

        # تشغيل البوت في عملية منفصلة بالخلفية
        process = subprocess.Popen(
            [sys.executable, script_path],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True  # تجعل العملية تعمل بشكل مستقل ولا تموت عند إعادة تشغيل الصانع
        )

        # حفظ رقم العملية (PID) في ملف لاستخدامه عند الحذف أو التعديل
        with open(f"{folder_name}/bot.pid", "w") as f:
            f.write(str(process.pid))
        return True
    except Exception as e:
        print(f"Error starting bot process: {e}")
        return False

# دالة لإيقاف البوت المشغل
def stop_bot_process(folder_name):
    pid_file = f"{folder_name}/bot.pid"
    if os.path.exists(pid_file):
        try:
            with open(pid_file, "r") as f:
                pid = int(f.read().strip())

            # إنهاء العملية برقم الـ PID الخاص بها
            if os.name == 'nt':  # لنظام ويندوز
                subprocess.run(["taskkill", "/F", "/PID", str(pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:  # لنظام لينكس / ماك
                os.kill(pid, signal.SIGTERM)

            os.remove(pid_file)
            return True
        except Exception as e:
            print(f"Error stopping bot process: {e}")
            # في حال لم يتمكن من إغلاقه برمجياً نقوم بحذف ملف pid فقط
            try: os.remove(pid_file)
            except: pass
    return False

@bot.message_handler(commands=['start'])
def start(message):
    if message.from_user.id == ADMIN_ID:
        markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
        markup.add(
            types.KeyboardButton("➕ إنشاء بوت"),
            types.KeyboardButton("✏️ تعديل بوت"),
            types.KeyboardButton("❌ حذف بوت")
        )
        bot.send_message(
            message.chat.id, 
            "👋 مرحباً بك في لوحة تحكم الصانع الذكية.\n\nالآن يتم تشغيل وإيقاف البوتات تلقائياً فور الصنع أو التعديل أو الحذف دون أي تدخل منك!", 
            reply_markup=markup
        )

# ==================== (1) نظام إنشاء بوت جديد وتشغيله تلقائياً ====================
@bot.message_handler(func=lambda m: m.text == "➕ إنشاء بوت")
def create_step1(message):
    if message.from_user.id != ADMIN_ID: return
    msg = bot.send_message(message.chat.id, "🔑 أرسل توكن البوت الجديد:")
    bot.register_next_step_handler(msg, create_step2)

def create_step2(message):
    token = message.text.strip()
    if ":" not in token:
        bot.reply_to(message, "❌ التوكن غير صالح! يرجى البدء من جديد والتحقق من التوكن.")
        return

    user_data[message.chat.id] = {'token': token, 'action': 'create'}
    msg = bot.send_message(message.chat.id, "🔘 أرسل اسم الزر الشفاف البديل لـ (ايرين):")
    bot.register_next_step_handler(msg, create_step3)

def create_step3(message):
    btn_name = message.text.strip()
    user_data[message.chat.id]['btn_name'] = btn_name
    msg = bot.send_message(message.chat.id, "🔗 أرسل رابط الزر الجديد:")
    bot.register_next_step_handler(msg, create_step4)

def create_step4(message):
    link = message.text.strip()
    data = user_data[message.chat.id]

    folder_name = get_bot_folder(data['token'])

    if os.path.exists(folder_name):
        bot.reply_to(message, "⚠️ هذا البوت تم إنشاؤه مسبقاً وموجود على السيرفر! لتعديل أزراره استخدم زر (✏️ تعديل بوت).")
        return

    os.makedirs(folder_name, exist_ok=True)

    # كتابة ملف الإعدادات
    with open(f"{folder_name}/config.py", "w", encoding="utf-8") as f:
        f.write(f"TOKEN = '{data['token']}'\n")
        f.write(f"BTN_NAME = '{data['btn_name']}'\n")
        f.write(f"BTN_LINK = '{link}'\n")

    try:
        shutil.copy("bot_template.py", f"{folder_name}/main.py")

        # تشغيل البوت تلقائياً بالخلفية
        if start_bot_process(folder_name):
            bot.reply_to(message, f"✅ تم إنشاء البوت وتشغيله بنجاح بالخلفية تلقائياً!\n📂 المجلد: `{folder_name}`\n🤖 البوت الآن يعمل ونشط ويمكنك تجربته فوراً.", parse_mode="Markdown")
        else:
            bot.reply_to(message, f"⚠️ تم إنشاء الملفات بنجاح في المجلد `{folder_name}`، ولكن واجهنا مشكلة أثناء محاولة التشغيل التلقائي. يرجى مراجعة السيرفر.", parse_mode="Markdown")

    except FileNotFoundError:
        bot.reply_to(message, "❌ خطأ: ملف القالب `bot_template.py` غير موجود بجانب هذا البوت! يرجى رفعه أولاً ثم المحاولة مجدداً.")

# ==================== (2) نظام تعديل بوت وإعادة تشغيله تلقائياً ====================
@bot.message_handler(func=lambda m: m.text == "✏️ تعديل بوت")
def edit_step1(message):
    if message.from_user.id != ADMIN_ID: return
    msg = bot.send_message(message.chat.id, "✏️ أرسل توكن البوت المراد تعديله:")
    bot.register_next_step_handler(msg, edit_step2)

def edit_step2(message):
    token = message.text.strip()
    folder_name = get_bot_folder(token)

    if not os.path.exists(folder_name):
        bot.reply_to(message, f"❌ لم يتم العثور على مجلد لهذا البوت (`{folder_name}`). تأكد من أنك قمت بإنشائه مسبقاً.")
        return

    user_data[message.chat.id] = {'token': token, 'action': 'edit'}
    msg = bot.send_message(message.chat.id, "🔘 أرسل اسم الزر الجديد البديل لـ (ايرين):")
    bot.register_next_step_handler(msg, edit_step3)

def edit_step3(message):
    btn_name = message.text.strip()
    user_data[message.chat.id]['btn_name'] = btn_name
    msg = bot.send_message(message.chat.id, "🔗 أرسل رابط الزر الجديد للبوت:")
    bot.register_next_step_handler(msg, edit_step4)

def edit_step4(message):
    link = message.text.strip()
    data = user_data[message.chat.id]
    folder_name = get_bot_folder(data['token'])

    # 1. إيقاف البوت أولاً
    stop_bot_process(folder_name)

    # 2. تحديث ملف الإعدادات config.py
    with open(f"{folder_name}/config.py", "w", encoding="utf-8") as f:
        f.write(f"TOKEN = '{data['token']}'\n")
        f.write(f"BTN_NAME = '{data['btn_name']}'\n")
        f.write(f"BTN_LINK = '{link}'\n")

    # 3. إعادة تشغيل البوت مجدداً لتطبيق التعديلات تلقائياً
    if start_bot_process(folder_name):
        bot.reply_to(message, f"⚙️ تم تعديل إعدادات البوت وإعادة تشغيله تلقائياً بالخلفية للتحديث!\n\nالزر الجديد: **{data['btn_name']}**\nالرابط الجديد: {link}", parse_mode="Markdown")
    else:
        bot.reply_to(message, "⚠️ تم تعديل الإعدادات بنجاح، ولكن واجهنا مشكلة أثناء محاولة إعادة التشغيل التلقائي.")

# ==================== (3) نظام إيقاف وحذف البوت تلقائياً ====================
@bot.message_handler(func=lambda m: m.text == "❌ حذف بوت")
def delete_step1(message):
    if message.from_user.id != ADMIN_ID: return
    msg = bot.send_message(message.chat.id, "⚠️ أرسل توكن البوت الذي ترغب في حذفه نهائياً ومسح كافة بياناته:")
    bot.register_next_step_handler(msg, delete_step2)

def delete_step2(message):
    token = message.text.strip()
    folder_name = get_bot_folder(token)

    if os.path.exists(folder_name):
        # 1. إيقاف البوت وإنهاء عمليته أولاً من المعالج
        stop_bot_process(folder_name)

        # 2. حذف المجلد نهائياً
        try:
            shutil.rmtree(folder_name)
            bot.reply_to(message, f"🗑️ تم إيقاف عملية البوت النشطة وحذف مجلده `{folder_name}` وكافة الملفات وقواعد البيانات التابعة له بنجاح.")
        except Exception as e:
            bot.reply_to(message, f"❌ حدث خطأ أثناء الحذف الفعلي للمجلد: {e}")
    else:
        bot.reply_to(message, f"❌ لم يتم العثور على أي مجلد نشط لهذا البوت باسم `{folder_name}`.")

if __name__ == "__main__":
    while True:
        try:
            bot.polling(none_stop=True, skip_pending=True)
        except Exception as e:
            import time
            time.sleep(5)
