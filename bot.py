import os
import logging
import asyncio
import json
import urllib.request
import urllib.parse
from datetime import datetime, timedelta, timezone

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("nervity")


def supabase_configured():
    return bool(os.getenv("SUPABASE_URL") and os.getenv("SUPABASE_SERVICE_ROLE_KEY"))


def supabase_request(method, path, payload=None, count=False):
    base_url = os.environ["SUPABASE_URL"].rstrip("/")
    api_key = os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    url = f"{base_url}/rest/v1/{path}"
    headers = {
        "apikey": api_key,
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    if count:
        headers["Prefer"] = "count=exact"
        headers["Range"] = "0-0"
    elif method == "POST":
        headers["Prefer"] = "resolution=merge-duplicates,return=minimal"

    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(request, timeout=12) as response:
        content_range = response.headers.get("Content-Range", "")
        body = response.read().decode("utf-8")
    if count:
        total = content_range.rsplit("/", 1)[-1]
        return int(total) if total.isdigit() else 0
    return body


def save_bot_user(user):
    if not supabase_configured():
        log.warning("User tracking is disabled: Supabase environment variables are missing.")
        return
    payload = {
        "telegram_user_id": user.id,
        "username": user.username,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "last_seen_at": datetime.now(timezone.utc).isoformat(),
    }
    path = "bot_users?on_conflict=telegram_user_id"
    supabase_request("POST", path, payload=payload)


def get_bot_stats():
    now = datetime.now(timezone.utc)
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    week = now - timedelta(days=7)
    month = now - timedelta(days=30)

    def count_since(moment=None):
        path = "bot_users?select=telegram_user_id"
        if moment:
            value = urllib.parse.quote(moment.isoformat(), safe=":")
            path += f"&first_seen_at=gte.{value}"
        return supabase_request("GET", path, count=True)

    return {
        "total": count_since(),
        "today": count_since(today),
        "week": count_since(week),
        "month": count_since(month),
    }


# Add exams here using their original title and published URL.
LIBRARY = {
    "Semester One": {
        "Biology 🧬": [
            {"title": "Characteristics of Living Things", "url": "https://roaring-tulumba-8cc23a.netlify.app/"},
            {"title": "Classification of Living Organisms", "url": "https://funny-fox-3d6230.netlify.app/"},
            {"title": "Cell Types Examination", "url": "https://spiffy-taffy-535989.netlify.app/"},
            {"title": "Cell Structure and Function", "url": "https://cheerful-moonbeam-2f07b6.netlify.app/"},
            {"title": "Biology Examination – Lectures 5 & 6: Mitosis and Meiosis", "url": "https://superlative-sable-b583fd.netlify.app/"},
            {"title": "اختبار الأحياء – 100 سؤال (70 اختيار متعدد + 30 صح وخطأ)", "url": "https://verdant-zabaione-710cd3.netlify.app/"},
            {"title": "Biology – Sheet 7", "url": "https://gentle-cactus-730737.netlify.app/"},
            {"title": "Glandular Epithelium", "url": "https://chipper-dolphin-bcf8bd.netlify.app/"},
        ],
        "Chemistry ⚗️": [
            {"title": "اختبار الكيمياء الأول", "url": "https://fluffy-monstera-071313.netlify.app/"},
            {"title": "Gases – Online MCQ Examination", "url": "https://shiny-gumption-8ffd6d.netlify.app/"},
            {"title": "Chemistry & Biochemistry – Sheet 2", "url": "https://jolly-frangipane-3806ef.netlify.app/"},
        ],
        "Physics ⚛️": [],
        "Mathematics 📐": [
            {"title": "Mathematics Examination – 50 Questions", "url": "https://wonderful-fairy-a28baf.netlify.app/"},
        ],
        "ICT 💻": [
            {"title": "ICT (1) – First Year – Lecture 4: Communication and Internet Technologies in Healthcare", "url": "https://precious-cocada-7c2697.netlify.app/"},
            {"title": "Introduction to ICT and Its Importance in Medicine", "url": "https://tranquil-gelato-702a2c.netlify.app/"},
            {"title": "ICT – Computer & Medical Data (Lectures 2 & 3)", "url": "https://incandescent-bonbon-71265d.netlify.app/"},
        ],
        "Medical Ethics 🩺": [
            {"title": "Medical Error", "url": "https://elaborate-stroopwafel-79ac3e.netlify.app/"},
            {"title": "Professionalism & Ethics", "url": "https://prismatic-puppy-36a877.netlify.app/"},
            {"title": "Doctors’ Professional Relations and Duties", "url": "https://rainbow-hamster-053d7f.netlify.app/"},
        ],
        "الدراسات الإسلامية 📖": [
            {"title": "الحكم الشرعي", "url": "https://mellifluous-pavlova-64ffa2.netlify.app/"},
            {"title": "امتحان أصول الفقه – المحاضرة الأولى", "url": "https://teal-seahorse-6841ff.netlify.app/"},
            {"title": "أصول الفقه والحكم الشرعي – المحاضرتان الأولى والثانية", "url": "https://precious-pothos-392c4a.netlify.app/"},
            {"title": "امتحان الدراسات الإسلامية – 50 سؤال", "url": "https://dulcet-phoenix-bd50ac.netlify.app/"},
        ],
        "الدراسات السودانية 🇸🇩": [
            {"title": "امتحان دراسات سودانية", "url": "https://harmonious-figolla-5085b3.netlify.app/"},
        ],
        "اللغة العربية 📝": [
            {"title": "Arabic Grammar Exam", "url": "https://arabic-grammar-exam.netlify.app/"},
        ],
        "اللغة الإنجليزية 🔤": [],
        "الإحصاء 📊": [
            {"title": "Research Methodology & Statistics | Lecture 1", "url": "https://timely-flan-918919.netlify.app/"},
        ],
    },
    "Semester Two": {},
    "Semester Three": {},
    "Semester Four": {},
    "Semester Five": {},
    "Semester Six": {},
}

WELCOME = "مرحباً بك في منصة نيرفتي 🌿\\nاختر الـ Semester الذي تريد الدخول إليه:"


def semesters_keyboard():
    rows = [[InlineKeyboardButton(name, callback_data=f"sem:{name}")] for name in LIBRARY]
    rows.append([InlineKeyboardButton("ℹ️ نبذة عن البوت", callback_data="about:bot")])
    return InlineKeyboardMarkup(rows)


def back_keyboard(target="home"):
    return InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ رجوع", callback_data=target)]])


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        await asyncio.to_thread(save_bot_user, update.effective_user)
    except Exception:
        log.exception("Could not register bot user in Supabase")
    await update.message.reply_text(WELCOME, reply_markup=semesters_keyboard())
    about_keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("ℹ️ نبذة عن البوت", callback_data="about:bot")]])
    await update.message.reply_text("للتعرّف على البوت:", reply_markup=about_keyboard)


async def stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    admin_id = os.getenv("ADMIN_TELEGRAM_ID")
    if not admin_id or str(update.effective_user.id) != admin_id:
        await update.message.reply_text("عذراً، هذا الأمر مخصص لإدارة البوت فقط.")
        return
    if not supabase_configured():
        await update.message.reply_text("إحصائيات المستخدمين غير مفعّلة بعد. راجع إعدادات قاعدة البيانات.")
        return
    try:
        data = await asyncio.to_thread(get_bot_stats)
        message = (
            "📊 إحصائيات Nervity Exams Bot\\n\\n"
            f"👥 إجمالي المستخدمين: {data['total']}\\n"
            f"🆕 المستخدمون اليوم: {data['today']}\\n"
            f"📅 آخر 7 أيام: {data['week']}\\n"
            f"🗓 آخر 30 يوماً: {data['month']}"
        )
        await update.message.reply_text(message)
    except Exception:
        log.exception("Could not fetch bot statistics")
        await update.message.reply_text("تعذّر جلب الإحصائيات حالياً. تحقق من إعدادات Supabase في Render.")


async def menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    data = q.data
    if data == "home":
        await q.edit_message_text(WELCOME, reply_markup=semesters_keyboard())
        return
    if data == "about:bot":
        about = (
            "🌟 مرحباً بك في Nervity Exams Bot 🌟\n\n"
            "بوت نيرفيتي للامتحانات هو منصتك التعليمية المساعدة لطلاب كلية الطب، جامعة أم درمان الأهلية.\n\n"
            "أنشأنا هذا البوت ليكون وسيلة سهلة ومنظمة للوصول إلى الامتحانات الإلكترونية، مرتبة حسب الفصول الدراسية والمواد والشيتات.\n\n"
            "🎯 هدفنا:\n"
            "- تسهيل الوصول إلى الامتحانات.\n"
            "- مساعدة الطلاب على المراجعة والاستعداد للامتحانات.\n"
            "- توفير مرجع تعليمي يستفيد منه طلاب الدفعات الحالية والقادمة.\n"
            "- جعل رحلة الدراسة أكثر تنظيماً وسهولة.\n\n"
            "نطمح أن يكون هذا العمل بداية لمشروع تعليمي يستمر ويتطور، ويخدمنا ويخدم الأجيال القادمة بإذن الله.\n\n"
            "📅 تاريخ إنشاء البوت: 17 ديسمبر 2026.\n\n"
            "💚 Nervity Exam\n"
            "معاً نحو التميز والنجاح.\n\n"
            "Produced by Dr Mohamed Abu Bakr ✌️✌️✌️☕️\n"
            "Batch 12 😘"
        )
        await q.edit_message_text(about, reply_markup=back_keyboard("home"))
        return
    if data.startswith("sem:"):
        semester = data[4:]
        subjects = LIBRARY.get(semester, {})
        if not subjects:
            if semester in {"Semester Two", "Semester Three", "Semester Four", "Semester Five", "Semester Six"}:
                message = (
                    "😂😂 يا زول إنت مستعجل على شنو؟! أها، أبرد شوية بس!\n\n"
                    "كدي إنت أول حاجة كملت السيمستر الأول دا؟ 😂\n"
                    "أصبر يا زولي، الشفقة خليها، وما تستعجل على الرزق!\n\n"
                    "لسه نحن في بداية المشوار، خلينا نكمل السيمستر الأول على خير، وبعد داك لكل حادث حديث.\n\n"
                    "إن شاء الله بالراحة كدا، خطوة خطوة، نكمل السيمستر الأول، ونرتب أمورنا، وبعدها ندخل السيمستر التاني وباقي السمسترات سوا، ونمشي المشوار دا كلنا مع بعض.\n\n"
                    "ما تشفق يا زولي، كل حاجة بوقتها حلوة. ❤️\n\n"
                    "نيرفيتي معاكم خطوة بخطوة.. ولسه الجايات أحلى بإذن الله! 🌟"
                )
                await q.edit_message_text(message, reply_markup=back_keyboard("home"))
            else:
                await q.edit_message_text(f"{semester}\\nلا توجد مواد مضافة حالياً.", reply_markup=back_keyboard("home"))
            return
        keyboard = [[InlineKeyboardButton(subject, callback_data=f"sub:{semester}:{subject}")] for subject in subjects]
        keyboard.append([InlineKeyboardButton("⬅️ رجوع", callback_data="home")])
        await q.edit_message_text(semester, reply_markup=InlineKeyboardMarkup(keyboard))
        return
    if data.startswith("sub:"):
        _, semester, subject = data.split(":", 2)
        items = LIBRARY.get(semester, {}).get(subject, [])
        if not items:
            await q.edit_message_text(subject + "\\nلا توجد ملفات مضافة حالياً.", reply_markup=back_keyboard(f"sem:{semester}"))
            return
        keyboard = [[InlineKeyboardButton(item["title"], url=item["url"])] for item in items if item.get("url")]
        keyboard.append([InlineKeyboardButton("⬅️ رجوع", callback_data=f"sem:{semester}")])
        await q.edit_message_text(subject, reply_markup=InlineKeyboardMarkup(keyboard))


def main():
    token = os.getenv("BOT_TOKEN")
    if not token:
        raise RuntimeError("Missing BOT_TOKEN environment variable")
    host = os.getenv("RENDER_EXTERNAL_HOSTNAME")
    if not host:
        raise RuntimeError("Missing RENDER_EXTERNAL_HOSTNAME")
    app = Application.builder().token(token).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("stats", stats))
    app.add_handler(CallbackQueryHandler(menu))
    log.info("Starting Nervity bot webhook")
    app.run_webhook(
        listen="0.0.0.0",
        port=int(os.getenv("PORT", "10000")),
        url_path=token,
        webhook_url=f"https://{host}/{token}",
        drop_pending_updates=True,
    )


if __name__ == "__main__":
    main()
