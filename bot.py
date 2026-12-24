import os
import base64
import logging
import asyncio
import json
import io
import fitz
import urllib.request
import urllib.error
import urllib.parse
from datetime import datetime, timedelta, timezone

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.error import BadRequest
from telegram.request import HTTPXRequest

from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler, ContextTypes,
    MessageHandler, filters,
)

from http import HTTPStatus
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import PlainTextResponse, Response
from starlette.routing import Route
import uvicorn

logging.basicConfig(level=logging.INFO)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("telegram").setLevel(logging.WARNING)
log = logging.getLogger("nervity")

# Shared with the custom ASGI webhook route.
application = None

async def safe_edit_message_text(query, text, reply_markup=None):
    """Avoid treating Telegram's harmless 'message is not modified' response as a failure."""
    try:
        await query.edit_message_text(text, reply_markup=reply_markup)
    except BadRequest as exc:
        if "Message is not modified" in str(exc):
            log.debug("Skipped unchanged Telegram message edit")
            return
        raise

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
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(request, timeout=15) as response:
        content_range = response.headers.get("Content-Range", "")
        body = response.read().decode("utf-8")
    if count:
        total = content_range.rsplit("/", 1)[-1]
        return int(total) if total.isdigit() else 0
    return json.loads(body) if body else None

# Existing semesters, subjects, exam names and published links are preserved.
VIP_CATEGORIES = [
    ("🧪 Biochemistry", "Biochemistry"),
    ("🧬 Biology", "Biology"),
    ("⚗️ Chemistry", "Chemistry"),
    ("⚛️ Physics", "Physics"),
    ("📊 Statistics", "Statistics"),
]

LIBRARY = {
    "Semester One": {
        "Examination VIP": [],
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
        "الدراسات السودانية 🇸🇩": [],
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

WELCOME = (
    "🌿 NERVITY EXAMS 🌿\n"
    "جامعة أم درمان الأهلية – كلية الطب\n\n"
    "مرحباً بك في منصتك التعليمية.\n"
    "اختر الـ Semester الذي تريد الدخول إليه:"
)

def save_bot_user(user):
    if not supabase_configured():
        return
    payload = {
        "telegram_user_id": user.id,
        "username": user.username,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "last_seen_at": datetime.now(timezone.utc).isoformat(),
    }
    supabase_request("POST", "bot_users?on_conflict=telegram_user_id", payload=payload)

def ensure_seeded_links():
    if not supabase_configured():
        return
    existing = supabase_request("GET", "bot_exam_links?select=id&limit=1")
    if existing:
        return
    seed = []
    for semester, subjects in LIBRARY.items():
        for subject, items in subjects.items():
            for index, item in enumerate(items):
                seed.append({
                    "semester": semester, "subject": subject,
                    "title": item["title"], "exam_url": item["url"],
                    "sort_order": index, "is_active": True,
                })
    if seed:
        supabase_request("POST", "bot_exam_links", payload=seed)
        log.info("Seeded %s existing exam links into the bot database", len(seed))

def get_library():
    if not supabase_configured():
        return LIBRARY
    try:
        rows = supabase_request(
            "GET",
            "bot_exam_links?select=semester,subject,title,exam_url&is_active=eq.true&order=sort_order.asc,created_at.asc",
        ) or []
        if not rows:
            return LIBRARY
        result = {sem: {sub: [] for sub in subjects} for sem, subjects in LIBRARY.items()}
        for row in rows:
            sem, sub = row["semester"], row["subject"]
            if sem in result and sub in result[sem]:
                result[sem][sub].append({"title": row["title"], "url": row["exam_url"]})
        return result
    except Exception:
        log.exception("Could not load exam links; using the preserved built-in menu")
        return LIBRARY

def get_bot_stats():
    now = datetime.now(timezone.utc)
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    week = now - timedelta(days=7)
    month = now - timedelta(days=30)

    def count_since(moment=None):
        path = "bot_users?select=telegram_user_id"
        if moment:
            value = urllib.parse.quote(moment.isoformat(), safe=":")
            path += f"&last_seen_at=gte.{value}"
        return supabase_request("GET", path, count=True)

    return {
        "total": supabase_request("GET", "bot_users?select=telegram_user_id", count=True),
        "today": count_since(today),
        "week": count_since(week),
        "month": count_since(month),
    }

def secondary_supabase_configured():
    return bool(os.getenv("SECONDARY_SUPABASE_URL") and os.getenv("SECONDARY_SUPABASE_SERVICE_ROLE_KEY"))

def secondary_supabase_request(path):
    base_url = os.environ["SECONDARY_SUPABASE_URL"].rstrip("/")
    api_key = os.environ["SECONDARY_SUPABASE_SERVICE_ROLE_KEY"]
    request = urllib.request.Request(
        f"{base_url}/rest/v1/{path}",
        headers={"apikey": api_key, "Authorization": f"Bearer {api_key}"},
        method="GET",
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        body = response.read().decode("utf-8")
    return json.loads(body) if body else []

def get_attempts(exam_id=None):
    # The leaderboard is intentionally limited to the Islamic Studies exam
    # in the primary OAU database. Do not mix attempts from other projects.
    path = (
        "exam_attempts?select=student_name,user_id,exam_id,exam_title,score,"
        "total_questions,percentage,submitted_at&order=percentage.desc&limit=500"
    )
    if exam_id:
        path += "&exam_id=eq." + urllib.parse.quote(exam_id, safe="")
    return supabase_request("GET", path) or []

def _student_key(row):
    # Exam attempts may share a platform-level user_id; rank students by the
    # name entered for each attempt, falling back to user_id only when unnamed.
    return str(row.get("student_name") or row.get("user_id") or "").strip().casefold()

def leaderboard_text(exam_id=None):
    rows = get_attempts(exam_id)
    rows = [r for r in rows if r.get("student_name") and _student_key(r)]
    if not rows:
        return "🏆 لا توجد نتائج امتحانات مسجلة حتى الآن."

    best = {}
    if exam_id:
        for row in rows:
            key = _student_key(row)
            pct = float(row.get("percentage") or 0)
            # Keep each student's LOWEST recorded attempt, not their latest or best.
            if key not in best or pct < float(best[key].get("percentage") or 0):
                best[key] = row
        ranked = sorted(best.values(), key=lambda r: (float(r.get("percentage") or 0), int(r.get("score") or 0)), reverse=True)
        title = ranked[0].get("exam_title", "الامتحان") if ranked else "الامتحان"
        lines = [f"🏆 المتصدرون – {title}", ""]
        for i, row in enumerate(ranked[:20], 1):
            medal = ["🥇", "🥈", "🥉"][i-1] if i <= 3 else f"{i}."
            lines.append(f"{medal} {row['student_name']} — {row.get('score', 0)}/{row.get('total_questions', 0)} ({float(row.get('percentage') or 0):.0f}%)")
        return "\n".join(lines)

    # Overall board: keep each student's best attempt in each exam, then average those exam percentages.
    per_student_exam = {}
    for row in rows:
        key = (_student_key(row), str(row.get("exam_id") or row.get("exam_title") or ""))
        pct = float(row.get("percentage") or 0)
        if key not in per_student_exam or pct > float(per_student_exam[key].get("percentage") or 0):
            per_student_exam[key] = row
    grouped = {}
    for (student_key, _), row in per_student_exam.items():
        grouped.setdefault(student_key, []).append(row)
    ranked = []
    for attempts in grouped.values():
        average = sum(float(r.get("percentage") or 0) for r in attempts) / len(attempts)
        ranked.append({
            "name": attempts[0]["student_name"], "average": average,
            "exam_count": len(attempts),
        })
    ranked.sort(key=lambda r: (r["average"], r["exam_count"]), reverse=True)
    lines = ["🏆 المتصدرون العامون – Nervity Exams", "الترتيب حسب متوسط أفضل نتيجة في كل امتحان", ""]
    for i, row in enumerate(ranked[:10], 1):
        medal = ["🥇", "🥈", "🥉"][i-1] if i <= 3 else f"{i}."
        lines.append(f"{medal} {row['name']} — متوسط {row['average']:.0f}% ({row['exam_count']} امتحان)")
    return "\n".join(lines)

def leaderboard_keyboard():
    rows = [[InlineKeyboardButton("⬅️ رجوع للوحات المتصدرين", callback_data="lb:choose")]]
    return InlineKeyboardMarkup(rows)

def leaderboard_list_keyboard():
    rows = [
        [InlineKeyboardButton("🧬 Biology – المتصدرون", callback_data="lb:biology")],
        [InlineKeyboardButton("⬅️ رجوع للقائمة", callback_data="home")],
    ]
    return InlineKeyboardMarkup(rows)

BIOLOGY_LEADERBOARD = (
    "🏆🌿 قائمة المتصدرين حالياً – امتحان Biology 🧬\n\n"
    "نبارك للطلاب المتفوقين في امتحان البيولوجي (100 سؤال)، ونحيّي اجتهادهم وتميّزهم 👏❤️\n\n"
    "🥇 المركز الأول: راضية أحمد دفع الله — 98/100\n\n"
    "🥈 المركز الثاني: المهند عوض شيخ إدريس الأمين — 94/100\n\n"
    "🥉 المركز الثالث: عبدالمحمود علي حامد — 94/100\n\n"
    "━━━━━━━━━━━━━━\n\n"
    "❤️ ألف مبروك لأبطالنا، ومنها للأعلى دائماً. وحظاً أوفر لبقية الدكاترة! 🔥\n\n"
    "Nervity Exams | كلية الطب – جامعة أم درمان الأهلية"
)

def is_admin(user_id):
    admin_id = os.getenv("ADMIN_TELEGRAM_ID", "")
    return bool(admin_id and str(user_id) == admin_id)

def semesters_keyboard(user_id=None):
    # The home menu must never wait for Supabase; semester names are local and stable.
    rows = [[InlineKeyboardButton(name, callback_data=f"sem:{name}")] for name in LIBRARY]
    rows.append([InlineKeyboardButton("🏆 لوحة المتصدرين", callback_data="lb:choose")])
    rows.append([InlineKeyboardButton("ℹ️ نبذة عن البوت", callback_data="about:bot")])
    if user_id and is_admin(user_id):
        rows.append([InlineKeyboardButton("⚙️ إدارة المنصة", callback_data="admin:home")])
    return InlineKeyboardMarkup(rows)

def back_keyboard(target="home"):
    return InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ رجوع", callback_data=target)]])

def vip_categories_keyboard(prefix="vip:show:"):
    # Keep the student-facing VIP image menu limited to the five requested subjects.
    rows = [[InlineKeyboardButton(label, callback_data=prefix + category)] for label, category in VIP_CATEGORIES]
    rows.append([InlineKeyboardButton("⬅️ رجوع", callback_data="sub:Semester One:Examination VIP")])
    return InlineKeyboardMarkup(rows)

async def save_user_in_background(user):
    try:
        await asyncio.to_thread(save_bot_user, user)
    except Exception:
        log.exception("Could not register/update bot user in background")

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # Reset the non-/start reply sequence whenever the user opens the main menu.
    context.user_data.pop("non_start_message_count", None)
    # Show the menu immediately, then wait for the database write to finish.
    # This avoids losing /start registrations in an un-awaited background task.
    await update.message.reply_text(WELCOME, reply_markup=semesters_keyboard(update.effective_user.id))
    try:
        await asyncio.to_thread(save_bot_user, update.effective_user)
        log.info("Registered /start user %s in Supabase", update.effective_user.id)
    except Exception:
        log.exception("Could not register /start user %s in Supabase", update.effective_user.id)
    about_keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("ℹ️ نبذة عن البوت", callback_data="about:bot")]])
    await update.message.reply_text("للتعرّف على البوت:", reply_markup=about_keyboard)

async def stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("عذراً، هذا الأمر مخصص لإدارة البوت فقط.")
        return
    if not supabase_configured():
        await update.message.reply_text("قاعدة البيانات تحتاج مفتاح الربط السري في إعدادات Render لتفعيل الإحصائيات.")
        return
    try:
        data = await asyncio.to_thread(get_bot_stats)
        message = (
            "📊 إحصائيات Nervity Exams\n\n"
            f"👥 إجمالي المستخدمين: {data['total']}\n"
            f"🟢 النشطون اليوم: {data['today']}\n"
            f"📅 آخر 7 أيام: {data['week']}\n"
            f"🗓 آخر 30 يوماً: {data['month']}"
        )
        await update.message.reply_text(message)
    except Exception:
        log.exception("Could not fetch bot statistics")
        await update.message.reply_text("تعذّر جلب الإحصائيات حالياً. تحقق من ربط قاعدة البيانات.")

async def done_vip_upload(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    category = context.user_data.pop("vip_upload_category", None)
    if category:
        await update.message.reply_text(f"✅ انتهى رفع صور {category}.")
    else:
        await update.message.reply_text("لا توجد عملية رفع صور نشطة حالياً.")

async def admin_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("عذراً، هذه اللوحة مخصصة لإدارة البوت فقط.")
        return
    await update.message.reply_text(
        "⚙️ لوحة إدارة Nervity Exams\nاختر الخدمة المطلوبة:",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("📊 إحصائيات المستخدمين", callback_data="admin:stats")],
            [InlineKeyboardButton("🔗 إدارة روابط الامتحانات", callback_data="admin:links")],
            [InlineKeyboardButton("🏆 لوحة المتصدرين", callback_data="admin:leaderboard")],
            [InlineKeyboardButton("📸 إضافة صور VIP", callback_data="admin:vip_upload")],
        ]),
    )

async def notify_new_exam(context, semester, subject, title, url):
    if not supabase_configured():
        return
    try:
        users = supabase_request("GET", "bot_users?select=telegram_user_id&limit=10000") or []
        message = (
            "📢 امتحان جديد متاح في Nervity Exams!\n\n"
            f"📚 السمستر: {semester}\n"
            f"🧪 المادة: {subject}\n"
            f"📝 الامتحان: {title}\n\n"
            "بالتوفيق لجميع الطلاب 💚"
        )
        markup = InlineKeyboardMarkup([[InlineKeyboardButton("🚀 دخول الامتحان", url=url)]])
        sent = 0
        for user in users:
            try:
                await context.bot.send_message(
                    chat_id=int(user["telegram_user_id"]), text=message,
                    reply_markup=markup,
                )
                sent += 1
                await asyncio.sleep(0.04)
            except Exception as exc:
                log.info("Could not notify Telegram user %s: %s", user.get("telegram_user_id"), exc)
        log.info("New exam notification sent to %s users", sent)
    except Exception:
        log.exception("Could not send new exam notifications")

async def menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    data = q.data
    # Do not make Telegram button responses wait for the analytics database.
    asyncio.create_task(save_user_in_background(q.from_user))

    if data == "home":
        await q.edit_message_text(WELCOME, reply_markup=semesters_keyboard(q.from_user.id))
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
    if data == "lb:choose":
        await q.edit_message_text("🏆 لوحات المتصدرين المتاحة حالياً:\nاختر الامتحان:", reply_markup=leaderboard_list_keyboard())
        return
    if data == "lb:biology":
        await q.edit_message_text(BIOLOGY_LEADERBOARD, reply_markup=leaderboard_keyboard())
        return
    if data == "lb:all":
        try:
            text = await asyncio.to_thread(leaderboard_text)
            await safe_edit_message_text(q, text, reply_markup=leaderboard_keyboard())
        except Exception:
            log.exception("Could not build overall leaderboard")
            await safe_edit_message_text(q, "تعذّر تحميل لوحة المتصدرين حالياً.", reply_markup=back_keyboard("home"))
        return
    if data.startswith("lb:exam:"):
        exam_id = data.split(":", 2)[2]
        try:
            text = await asyncio.to_thread(leaderboard_text, exam_id)
            await safe_edit_message_text(q, text, reply_markup=leaderboard_keyboard())
        except Exception:
            log.exception("Could not build exam leaderboard")
            await safe_edit_message_text(q, "تعذّر تحميل نتائج هذا الامتحان حالياً.", reply_markup=back_keyboard("home"))
        return

    if data.startswith("admin:") or data.startswith("manage:"):
        if not is_admin(q.from_user.id):
            await q.answer("هذه الخدمة مخصصة للإدارة فقط.", show_alert=True)
            return
        if data == "admin:home":
            await q.edit_message_text(
                "⚙️ لوحة إدارة Nervity Exams\nاختر الخدمة المطلوبة:",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("📊 إحصائيات المستخدمين", callback_data="admin:stats")],
                    [InlineKeyboardButton("🔗 إدارة روابط الامتحانات", callback_data="admin:links")],
                    [InlineKeyboardButton("🏆 لوحة المتصدرين", callback_data="admin:leaderboard")],
                    [InlineKeyboardButton("📸 إضافة صور VIP", callback_data="admin:vip_upload")],
                ]),
            )
            return
        if data == "admin:stats":
            if not supabase_configured():
                await q.edit_message_text("قاعدة البيانات تحتاج مفتاح الربط السري في إعدادات Render لتفعيل الإحصائيات.", reply_markup=back_keyboard("admin:home"))
                return
            try:
                s = await asyncio.to_thread(get_bot_stats)
                msg = (
                    "📊 إحصائيات Nervity Exams\n\n"
                    f"👥 إجمالي المستخدمين: {s['total']}\n"
                    f"🟢 النشطون اليوم: {s['today']}\n"
                    f"📅 آخر 7 أيام: {s['week']}\n"
                    f"🗓 آخر 30 يوماً: {s['month']}"
                )
                await q.edit_message_text(msg, reply_markup=back_keyboard("admin:home"))
            except Exception:
                log.exception("Admin stats failed")
                await q.edit_message_text("تعذّر تحميل الإحصائيات. راجع إعدادات قاعدة البيانات.", reply_markup=back_keyboard("admin:home"))
            return
        if data == "admin:leaderboard":
            await q.edit_message_text("🏆 إدارة لوحات المتصدرين:\nاختر اللوحة لعرضها:", reply_markup=leaderboard_list_keyboard())
            return
        if data == "admin:vip_upload":
            await q.edit_message_text(
                "📸 اختر المادة التي تريد إضافة صورها. بعد الاختيار أرسل ملف PDF أو الصور واحدة واحدة:",
                reply_markup=vip_categories_keyboard(prefix="vip:upload:"),
            )
            return
        if data == "admin:links":
            if not supabase_configured():
                await q.edit_message_text("إدارة الروابط تحتاج إكمال ربط قاعدة البيانات في Render.", reply_markup=back_keyboard("admin:home"))
                return
            semesters = list(LIBRARY.keys())
            context.user_data["admin_semesters"] = semesters
            rows = [[InlineKeyboardButton(sem, callback_data=f"manage:semidx:{i}")] for i, sem in enumerate(semesters)]
            rows.append([InlineKeyboardButton("⬅️ رجوع", callback_data="admin:home")])
            await q.edit_message_text("🔗 اختر السمستر لإدارة امتحاناته:", reply_markup=InlineKeyboardMarkup(rows))
            return
        if data.startswith("manage:semidx:"):
            index = int(data.rsplit(":", 1)[1])
            semesters = context.user_data.get("admin_semesters", list(LIBRARY.keys()))
            if index < 0 or index >= len(semesters):
                await q.edit_message_text("انتهت صلاحية القائمة. افتح إدارة الروابط من جديد.", reply_markup=back_keyboard("admin:links"))
                return
            sem = semesters[index]
            context.user_data["manage_semester"] = sem
            subjects = list(LIBRARY.get(sem, {}).keys())
            context.user_data["admin_subjects"] = subjects
            rows = [[InlineKeyboardButton(sub, callback_data=f"manage:subidx:{i}")] for i, sub in enumerate(subjects)]
            rows.append([InlineKeyboardButton("⬅️ رجوع", callback_data="admin:links")])
            await q.edit_message_text("اختر المادة:", reply_markup=InlineKeyboardMarkup(rows))
            return
        if data.startswith("manage:subidx:"):
            index = int(data.rsplit(":", 1)[1])
            subjects = context.user_data.get("admin_subjects", [])
            if index < 0 or index >= len(subjects):
                await q.edit_message_text("انتهت صلاحية القائمة. افتح إدارة الروابط من جديد.", reply_markup=back_keyboard("admin:links"))
                return
            sem = context.user_data.get("manage_semester")
            subject = subjects[index]
            context.user_data["manage_subject"] = subject
            encoded_sem = urllib.parse.quote(sem, safe="")
            encoded_sub = urllib.parse.quote(subject, safe="")
            links = await asyncio.to_thread(
                supabase_request, "GET",
                "bot_exam_links?select=id,title,exam_url&is_active=eq.true&semester=eq." + encoded_sem +
                "&subject=eq." + encoded_sub + "&order=sort_order.asc,created_at.asc"
            )
            rows = []
            for link in links or []:
                rows.append([InlineKeyboardButton("✏️ " + link["title"][:35], callback_data="manage:edit:" + link["id"])])
                rows.append([InlineKeyboardButton("🗑 حذف: " + link["title"][:30], callback_data="manage:delete:" + link["id"])])
            rows.append([InlineKeyboardButton("➕ إضافة امتحان", callback_data="manage:add")])
            rows.append([InlineKeyboardButton("⬅️ رجوع", callback_data="manage:semidx:" + str(list(LIBRARY.keys()).index(sem)))])
            await q.edit_message_text("📚 " + subject + "\nاختر امتحاناً لتعديل رابطه أو حذفه:", reply_markup=InlineKeyboardMarkup(rows))
            return
        if data == "manage:add":
            sem = context.user_data.get("manage_semester")
            subject = context.user_data.get("manage_subject")
            if not sem or not subject:
                await q.message.reply_text("افتح إدارة الروابط واختر السمستر والمادة أولاً.")
                return
            context.user_data["admin_state"] = {"step": "add_title", "semester": sem, "subject": subject}
            await q.message.reply_text("أرسل اسم الامتحان الجديد:")
            return
        if data.startswith("manage:edit:"):
            link_id = data.split(":", 2)[2]
            rows = await asyncio.to_thread(
                supabase_request, "GET",
                "bot_exam_links?select=id,title,exam_url,semester,subject&id=eq." + urllib.parse.quote(link_id, safe="")
            )
            if not rows:
                await q.message.reply_text("لم أجد هذا الامتحان في قاعدة البيانات.")
                return
            row = rows[0]
            context.user_data["admin_state"] = {"step": "edit_url", "id": link_id}
            await q.message.reply_text("أرسل الرابط الجديد للامتحان:\n" + row["title"])
            return
        if data.startswith("manage:delete:"):
            link_id = data.split(":", 2)[2]
            await q.edit_message_text(
                "هل تريد حذف رابط هذا الامتحان من قائمة البوت؟",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("نعم، احذف", callback_data="manage:delete_yes:" + link_id)],
                    [InlineKeyboardButton("إلغاء", callback_data="manage:cancel")],
                ]),
            )
            return
        if data.startswith("manage:delete_yes:"):
            link_id = data.split(":", 2)[2]
            await asyncio.to_thread(
                supabase_request, "DELETE",
                "bot_exam_links?id=eq." + urllib.parse.quote(link_id, safe="")
            )
            await q.edit_message_text("تم حذف رابط الامتحان من قائمة البوت.", reply_markup=back_keyboard("admin:links"))
            return
        if data == "manage:cancel":
            context.user_data.pop("admin_state", None)
            await q.edit_message_text("تم إلغاء العملية.", reply_markup=back_keyboard("admin:links"))
            return

    if data == "vip:home":
        await q.edit_message_text("📸 صور Exam VIP\nاختر المادة:", reply_markup=vip_categories_keyboard())
        return

    if data.startswith("vip:show:"):
        category = data.split(":", 2)[2]
        if category not in {value for _, value in VIP_CATEGORIES}:
            await q.answer("القسم غير معروف.", show_alert=True)
            return
        try:
            rows = await asyncio.to_thread(
                supabase_request, "GET",
                "bot_vip_images?select=page_number,telegram_file_id&category=eq."
                + urllib.parse.quote(category, safe="")
                + "&is_active=eq.true&order=page_number.asc",
            )
            if not rows:
                await q.edit_message_text(
                    f"📸 {category}\nلا توجد صور مضافة حالياً. ستظهر هنا بعد رفع الصور.",
                    reply_markup=vip_categories_keyboard(),
                )
                return
            await q.edit_message_text(f"📸 {category}\nجاري إرسال الصور...")
            total = len(rows)
            for row in rows:
                await context.bot.send_photo(
                    chat_id=q.message.chat_id, photo=row["telegram_file_id"],
                    caption=f"📸 {category} — الصورة {row['page_number']} من {total}",
                )
            await context.bot.send_message(
                chat_id=q.message.chat_id, text=f"✅ انتهت صور {category}.",
                reply_markup=vip_categories_keyboard(),
            )
        except Exception:
            log.exception("Could not send VIP subject images for %s", category)
            await context.bot.send_message(
                chat_id=q.message.chat_id, text="تعذّر إرسال الصور حالياً. أبلغ الإدارة.",
                reply_markup=vip_categories_keyboard(),
            )
        return

    if data.startswith("vip:upload:"):
        if not is_admin(q.from_user.id):
            await q.answer("هذه الخدمة مخصصة للإدارة فقط.", show_alert=True)
            return
        category = data.split(":", 2)[2]
        if category not in {value for _, value in VIP_CATEGORIES}:
            await q.answer("القسم غير معروف.", show_alert=True)
            return
        context.user_data["vip_upload_category"] = category
        await q.edit_message_text(
            f"✅ اخترت {category}. أرسل الصور الآن واحدة تلو الأخرى، ثم اضغط /done للانتهاء.",
            reply_markup=back_keyboard("admin:vip_upload"),
        )
        return

    if data == "vip:images":
        try:
            rows = await asyncio.to_thread(
                supabase_request, "GET",
                "bot_vip_images?select=page_number,telegram_file_id&category=eq.General%20VIP&is_active=eq.true&order=page_number.asc",
            )
            if not rows:
                await q.edit_message_text("📚 General VIP\nلا توجد صور مضافة حالياً.", reply_markup=vip_categories_keyboard())
                return
            await q.edit_message_text("📚 General VIP\nجاري إرسال الصفحات...")
            total = len(rows)
            for row in rows:
                await context.bot.send_photo(
                    chat_id=q.message.chat_id, photo=row["telegram_file_id"],
                    caption=f"📚 General VIP — الصفحة {row['page_number']} من {total}",
                )
            await context.bot.send_message(
                chat_id=q.message.chat_id, text="✅ انتهت صفحات General VIP.",
                reply_markup=vip_categories_keyboard(),
            )
        except Exception:
            log.exception("Could not send General VIP images")
            await context.bot.send_message(
                chat_id=q.message.chat_id, text="تعذّر إرسال الصور حالياً. أبلغ الإدارة.",
                reply_markup=vip_categories_keyboard(),
            )
        return

    if data.startswith("sem:"):
        semester = data[4:]
        library = await asyncio.to_thread(get_library)
        subjects = library.get(semester, {})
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
                await q.edit_message_text(f"{semester}\nلا توجد مواد مضافة حالياً.", reply_markup=back_keyboard("home"))
            return
        keyboard = [[InlineKeyboardButton(subject, callback_data=f"sub:{semester}:{subject}")] for subject in subjects]
        keyboard.append([InlineKeyboardButton("⬅️ رجوع", callback_data="home")])
        await q.edit_message_text(semester, reply_markup=InlineKeyboardMarkup(keyboard))
        return
    if data.startswith("sub:"):
        _, semester, subject = data.split(":", 2)
        if semester == "Semester One" and subject == "Examination VIP":
            library = await asyncio.to_thread(get_library)
            items = library.get(semester, {}).get(subject, [])
            keyboard = [[InlineKeyboardButton(item["title"], url=item["url"])] for item in items if item.get("url")]
            keyboard.append([InlineKeyboardButton("📸 صور Exam VIP", callback_data="vip:home")])
            keyboard.append([InlineKeyboardButton("⬅️ رجوع", callback_data=f"sem:{semester}")])
            await q.edit_message_text(subject, reply_markup=InlineKeyboardMarkup(keyboard))
            return
        library = await asyncio.to_thread(get_library)
        items = library.get(semester, {}).get(subject, [])
        if not items:
            await q.edit_message_text(subject + "\nلا توجد ملفات مضافة حالياً.", reply_markup=back_keyboard(f"sem:{semester}"))
            return
        keyboard = [[InlineKeyboardButton(item["title"], url=item["url"])] for item in items if item.get("url")]
        keyboard.append([InlineKeyboardButton("⬅️ رجوع", callback_data=f"sem:{semester}")])
        await q.edit_message_text(subject, reply_markup=InlineKeyboardMarkup(keyboard))

def is_missing_exam_question(text):
    t = " ".join((text or "").casefold().replace("؟", " ").replace("?", " ").split())
    exam_terms = (
        "امتحان", "امتحانات", "الامتحان", "الامتحانات", "اختبار", "اختبارات",
        "الشيت", "شيت", "sheet", "exam", "exams", "الإنجليزي", "الانجليزي",
        "الإنجليزية", "الانجليزية", "english", "الكيمياء", "كيمياء",
        "الأحياء", "الاحياء", "biology", "chemistry", "الفيزياء", "فيزياء",
        "physics", "ict", "الحاسوب", "حاسوب", "الإحصاء", "الاحصاء"
    )
    availability_terms = (
        "وين", "فين", "متى", "امتى", "لسه", "لِسّه", "ما نزل", "ما نزلت",
        "منزل", "نزل", "نزلت", "اتنزل", "اترفع", "اتنشر", "ما ظهر",
        "ما ظاهرة", "ما ظاهر", "ما لقي", "مش لاقي", "باقي", "الجديد",
        "جديد", "متين", "حنزل", "حتنزل", "موجود", "متوفر", "ظهر"
    )
    has_exam_topic = any(term in t for term in exam_terms)
    asks_about_availability = any(term in t for term in availability_terms)
    return has_exam_topic and asks_about_availability

async def gemini_reply(user_text: str, history: list, audio_data: bytes = None, audio_mime_type: str = "audio/ogg"):
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        log.error("GEMINI_API_KEY is missing")
        return "خدمة الرد الذكي غير مفعّلة حالياً. أبلغ الإدارة."

    contents = [
        {"role": item["role"], "parts": [{"text": item["text"]}]}
        for item in history[-4:]
    ]
    user_parts = [{"text": user_text}]
    if audio_data:
        user_parts.append({
            "inlineData": {
                "mimeType": audio_mime_type or "audio/ogg",
                "data": base64.b64encode(audio_data).decode("ascii"),
            }
        })
    contents.append({"role": "user", "parts": user_parts})
    payload = {
        "systemInstruction": {"parts": [{
            "text": (
                "أنت مساعد تعليمي ودود داخل بوت Nervity Exams لطلاب الطب. "
                "أجب بالعربية الواضحة وافهم اللهجة السودانية ورد بها طبيعياً. "
                "اشرح ببساطة وباختصار. لا تخترع روابط أو مواعيد امتحانات أو معلومات عن مكتبة البوت. "
                "في الأسئلة الطبية الشخصية أو الطارئة، وضّح أنك لا تستبدل الطبيب ووجّه لطلب الرعاية المناسبة."
            )
        }]},
        "contents": contents,
        "generationConfig": {"maxOutputTokens": 220, "thinkingConfig": {"thinkingLevel": "MINIMAL"}}
    }

    # Race two supported lightweight models: return the first successful answer.
    models = ("gemini-3.5-flash-lite", "gemini-3.1-flash-lite")

    async def request_model(model):
        def send_request():
            request = urllib.request.Request(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
                method="POST",
            )
            with urllib.request.urlopen(request, timeout=9) as response:
                return json.loads(response.read().decode("utf-8"))

        result = await asyncio.to_thread(send_request)
        candidates = result.get("candidates") or []
        if not candidates:
            raise RuntimeError(f"{model}: empty candidates")
        parts = candidates[0].get("content", {}).get("parts", [])
        answer = "".join(part.get("text", "") for part in parts).strip()
        if not answer:
            raise RuntimeError(f"{model}: empty text")
        return model, answer[:3900]

    tasks = {asyncio.create_task(request_model(model)): model for model in models}
    last_error = "unknown"
    try:
        while tasks:
            done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                model = tasks.pop(task)
                try:
                    winner, answer = task.result()
                    log.info("Gemini reply succeeded using %s", winner)
                    for other in pending:
                        other.cancel()
                    return answer
                except urllib.error.HTTPError as exc:
                    details = exc.read().decode("utf-8", errors="replace")[:500]
                    last_error = f"HTTP {exc.code}"
                    log.warning("Gemini %s HTTP %s: %s", model, exc.code, details)
                except Exception as exc:
                    last_error = type(exc).__name__
                    log.warning("Gemini %s failed: %s", model, str(exc)[:300])
        log.error("All Gemini models failed: %s", last_error)
        return "الاتصال بخدمة الذكاء الاصطناعي متعذّر حالياً. أرسل رسالتك مرة ثانية بعد لحظات."
    finally:
        for task in tasks:
            task.cancel()


async def admin_text_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message and update.message.photo and is_admin(update.effective_user.id):
        category = context.user_data.get("vip_upload_category")
        if category:
            if not supabase_configured():
                await update.message.reply_text("رفع الصور يحتاج اتصال قاعدة البيانات في إعدادات Render.")
                return
            try:
                current = await asyncio.to_thread(
                    supabase_request, "GET",
                    "bot_vip_images?select=page_number&category=eq."
                    + urllib.parse.quote(category, safe="")
                    + "&order=page_number.desc&limit=1",
                )
                page_number = (int(current[0]["page_number"]) + 1) if current else 1
                file_id = update.message.photo[-1].file_id
                await asyncio.to_thread(
                    supabase_request, "POST",
                    "bot_vip_images?on_conflict=category,page_number",
                    {"category": category, "page_number": page_number,
                     "telegram_file_id": file_id, "is_active": True},
                )
                await update.message.reply_text(
                    f"✅ تم حفظ الصورة {page_number} في {category}. أرسل التالية أو /done."
                )
            except Exception:
                log.exception("Could not save VIP image for %s", category)
                await update.message.reply_text("❌ تعذّر حفظ الصورة. حاول مرة أخرى.")
            return

    if update.message and update.message.document and is_admin(update.effective_user.id):
        document = update.message.document
        if document.mime_type != "application/pdf" and not (document.file_name or "").lower().endswith(".pdf"):
            await update.message.reply_text("أرسل ملف PDF للمادة التي اخترتها من «إضافة صور VIP».")
            return
        if not supabase_configured():
            await update.message.reply_text("رفع الصور يحتاج اتصال قاعدة البيانات في إعدادات Render.")
            return
        category = context.user_data.get("vip_upload_category")
        if not category:
            await update.message.reply_text(
                "لم يتم تحديد المادة لهذا الملف. افتح الإدارة ← إضافة صور VIP، "
                "واختر المادة أولاً ثم أرسل ملف PDF."
            )
            return
        if category not in {value for _, value in VIP_CATEGORIES}:
            await update.message.reply_text("القسم المختار غير معروف. اختر المادة من لوحة الإدارة مرة أخرى.")
            return
        status = await update.message.reply_text(
            f"📄 استلمت ملف {category}، جاري تحويل الصفحات وحفظها..."
        )
        try:
            tg_file = await context.bot.get_file(document.file_id)
            pdf_bytes = bytes(await tg_file.download_as_bytearray())
            pdf = fitz.open(stream=pdf_bytes, filetype="pdf")
            current = await asyncio.to_thread(
                supabase_request, "GET",
                "bot_vip_images?select=page_number&category=eq."
                + urllib.parse.quote(category, safe="")
                + "&order=page_number.desc&limit=1",
            )
            first_page = (int(current[0]["page_number"]) + 1) if current else 1
            uploaded = 0
            for offset, page in enumerate(pdf, start=0):
                page_number = first_page + offset
                pix = page.get_pixmap(matrix=fitz.Matrix(1.7, 1.7), alpha=False)
                image_bytes = pix.tobytes("jpeg")
                photo_file = io.BytesIO(image_bytes)
                photo_file.name = f"{category.lower().replace(' ', '_')}_{page_number:02d}.jpg"
                sent = await context.bot.send_photo(
                    chat_id=update.effective_chat.id,
                    photo=photo_file,
                    caption=f"📸 {category} — الصفحة {offset + 1} من {len(pdf)}",
                )
                file_id = sent.photo[-1].file_id
                await asyncio.to_thread(
                    supabase_request, "POST",
                    "bot_vip_images?on_conflict=category,page_number",
                    {"category": category, "page_number": page_number,
                     "telegram_file_id": file_id, "is_active": True},
                )
                uploaded += 1
            context.user_data.pop("vip_upload_category", None)
            await status.edit_text(
                f"✅ تم تحويل وحفظ {uploaded} صفحة في قسم {category}. الصور جاهزة للطلاب."
            )
        except Exception:
            log.exception("Could not process VIP PDF upload for %s", category)
            await status.edit_text("❌ حصل خطأ أثناء تحويل أو حفظ الصور. راجع إعدادات البوت وقاعدة البيانات.")
        return

    state = context.user_data.get("admin_state")
    if not state and update.message and (update.message.voice or update.message.audio):
        audio_message = update.message.voice or update.message.audio
        try:
            # Accept Telegram voice notes and ordinary audio files as spoken input.
            telegram_file = await context.bot.get_file(audio_message.file_id)
            audio_bytes = bytes(await telegram_file.download_as_bytearray())
            mime_type = getattr(audio_message, "mime_type", None) or "audio/ogg"
            history = context.user_data.setdefault("ai_history", [])
            pending = await update.message.reply_text("🎙️ وصلتني رسالتك الصوتية، جاري الاستماع والرد...")
            await context.bot.send_chat_action(
                chat_id=update.effective_chat.id,
                action="typing",
            )
            answer = await gemini_reply(
                "استمع إلى التسجيل الصوتي وافهم كلام المستخدم باللهجة السودانية أو العربية. أجب مباشرة عن طلبه، وإذا كان الصوت غير واضح فاطلب منه إعادة التسجيل.",
                history,
                audio_data=audio_bytes,
                audio_mime_type=mime_type,
            )
            history.append({"role": "user", "text": "[رسالة صوتية]"})
            history.append({"role": "model", "text": answer})
            context.user_data["ai_history"] = history[-12:]
            await pending.edit_text(answer)
        except Exception:
            log.exception("Could not process Telegram voice/audio message")
            await update.message.reply_text("ما قدرت أسمع التسجيل بوضوح حالياً. أرسل التسجيل مرة تانية أو اكتب رسالتك.")
        return
    if not state:
        if update.message and is_missing_exam_question(update.message.text):
            reply = (
                "😂 يا حبيبنا، الامتحانات دي ما هاربة منك، بس لسه ما نزلت!\n\n"
                "أدينا فرصة نجهزها ليك ونقدمها في أحلى صورة 📚🔥\n\n"
                "أول ما تنزل حتلقاها في منصة Nervity Exams، بس خليك قريب وما تعمل لينا فيها مفتش امتحانات كل خمس دقائق 😂❤️\n\n"
                "بالتوفيق يا دكتور المستقبل ❤️🩺"
            )
        else:
            # Preserve the existing five-message reply sequence for ordinary text.
            count = context.user_data.get("non_start_message_count", 0) + 1
            context.user_data["non_start_message_count"] = count
            if count == 1:
                reply = (
                    "📞 لو محتاج تتواصل مع الإدارة بخصوص الامتحانات أو أي مشكلة إدارية، ده رقم محمد أبوبكر الواتساب:0900994353\n"
                    "لكن لو ما داير الإدارة، وعايزني أنا البوت أساعدك وأتكلم معاك، أرسل لي: «أنت محتاج شنو؟» 😎\n"
                    "وحأرد عليك في الرسالة الجاية مباشرة. 🤖💚"
                )
            else:
                history = context.user_data.setdefault("ai_history", [])
                # Acknowledge immediately so the student knows the bot received the message.
                pending = await update.message.reply_text("🤖 وصل سؤالك! جاري تجهيز الرد...")
                await context.bot.send_chat_action(
                    chat_id=update.effective_chat.id,
                    action="typing",
                )
                answer = await gemini_reply(update.message.text.strip(), history)
                history.append({"role": "user", "text": update.message.text.strip()})
                history.append({"role": "model", "text": answer})
                context.user_data["ai_history"] = history[-12:]
                await pending.edit_text(answer)
                return
        if update.message:
            await update.message.reply_text(reply)
        return
    if not update.message.text:
        await update.message.reply_text("أرسل النص المطلوب لإكمال العملية الإدارية.")
        return
    if not is_admin(update.effective_user.id):
        context.user_data.pop("admin_state", None)
        return
    value = (update.message.text or "").strip()
    step = state.get("step")
    if step == "add_title":
        if not value:
            await update.message.reply_text("اسم الامتحان لا يمكن أن يكون فارغاً. أرسل الاسم مرة أخرى:")
            return
        state["title"] = value
        state["step"] = "add_url"
        await update.message.reply_text("أرسل رابط الامتحان (يبدأ بـ https://):")
        return
    if step in {"add_url", "edit_url"}:
        parsed = urllib.parse.urlparse(value)
        if parsed.scheme != "https" or not parsed.netloc:
            await update.message.reply_text("الرابط غير صحيح. أرسل رابطاً كاملاً يبدأ بـ https://")
            return
        try:
            if step == "add_url":
                sem, subject = state["semester"], state["subject"]
                count = await asyncio.to_thread(
                    supabase_request, "GET",
                    "bot_exam_links?select=id&semester=eq." + urllib.parse.quote(sem, safe="") +
                    "&subject=eq." + urllib.parse.quote(subject, safe="")
                )
                await asyncio.to_thread(
                    supabase_request, "POST", "bot_exam_links",
                    {"semester": sem, "subject": subject, "title": state["title"],
                     "exam_url": value, "sort_order": len(count or []), "is_active": True}
                )
                await update.message.reply_text("✅ تمت إضافة الامتحان بنجاح. سأرسل إشعاراً للطلاب.")
                await notify_new_exam(context, sem, subject, state["title"], value)
            else:
                await asyncio.to_thread(
                    supabase_request, "PATCH",
                    "bot_exam_links?id=eq." + urllib.parse.quote(state["id"], safe=""),
                    {"exam_url": value, "updated_at": datetime.now(timezone.utc).isoformat()}
                )
                await update.message.reply_text("✅ تم تحديث رابط الامتحان بنجاح.")
        except Exception:
            log.exception("Could not save admin exam link")
            await update.message.reply_text("تعذّر حفظ التغيير. تأكد من اتصال قاعدة البيانات.")
        context.user_data.pop("admin_state", None)

async def telegram_webhook(request: Request) -> Response:
    """Receive Telegram updates and pass them to python-telegram-bot."""
    try:
        payload = await request.json()
    except ValueError:
        return PlainTextResponse("Invalid Telegram update", status_code=HTTPStatus.BAD_REQUEST)

    await application.update_queue.put(
        Update.de_json(data=payload, bot=application.bot)
    )
    return Response(status_code=HTTPStatus.OK)


async def healthz(_: Request) -> PlainTextResponse:
    """Return a unique marker only when the bot application and web server are running."""
    return PlainTextResponse("NERVITY_BOT_OK", status_code=HTTPStatus.OK)


async def main():
    global application
    token = os.getenv("BOT_TOKEN")
    if not token:
        raise RuntimeError("Missing BOT_TOKEN environment variable")
    host = os.getenv("RENDER_EXTERNAL_HOSTNAME")
    if not host:
        raise RuntimeError("Missing RENDER_EXTERNAL_HOSTNAME")

    if supabase_configured():
        try:
            ensure_seeded_links()
        except Exception:
            log.exception("Could not seed exam links; built-in menu remains available")

    request = HTTPXRequest(connection_pool_size=20, connect_timeout=30, read_timeout=30, write_timeout=30, pool_timeout=30)
    app = Application.builder().token(token).updater(None).request(request).build()
    application = app
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("stats", stats))
    app.add_handler(CommandHandler("admin", admin_command))
    app.add_handler(CommandHandler("done", done_vip_upload))
    app.add_handler(MessageHandler(filters.ALL, admin_text_input))
    app.add_handler(CallbackQueryHandler(menu))

    async def log_unhandled_error(update, context):
        log.error("Unhandled Telegram update error", exc_info=context.error)

    app.add_error_handler(log_unhandled_error)

    web_app = Starlette(routes=[
        Route("/healthz", healthz, methods=["GET"]),
        Route(f"/{token}", telegram_webhook, methods=["POST"]),
    ])
    port = int(os.getenv("PORT", "10000"))
    webserver = uvicorn.Server(
        uvicorn.Config(web_app, host="0.0.0.0", port=port, log_level="info")
    )

    log.info("Starting Nervity Exams bot with Telegram webhook and /healthz endpoint")
    async with app:
        # Keep the existing Telegram webhook URL path unchanged.
        await app.bot.set_webhook(
            url=f"https://{host}/{token}",
            allowed_updates=Update.ALL_TYPES,
            drop_pending_updates=False,
        )
        await app.start()
        try:
            await webserver.serve()
        finally:
            await app.stop()


if __name__ == "__main__":
    asyncio.run(main())
