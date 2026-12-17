import os
import logging
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("nervity")

# Add exams here using their original title and published URL.
LIBRARY = {
    "Semester One": {
        "Biology 🧬": [
            {
                "title": "Characteristics of Living Things",
                "url": "https://roaring-tulumba-8cc23a.netlify.app/",
            },
            {
                "title": "Classification of Living Organisms",
                "url": "https://funny-fox-3d6230.netlify.app/",
            },
            {
                "title": "Cell Types Examination",
                "url": "https://spiffy-taffy-535989.netlify.app/",
            },
            {
                "title": "Cell Structure and Function",
                "url": "https://cheerful-moonbeam-2f07b6.netlify.app/",
            },
            {
                "title": "Biology Examination – Lectures 5 & 6: Mitosis and Meiosis",
                "url": "https://superlative-sable-b583fd.netlify.app/",
            },
            {
                "title": "اختبار الأحياء – 100 سؤال (70 اختيار متعدد + 30 صح وخطأ)",
                "url": "https://verdant-zabaione-710cd3.netlify.app/",
            },
            {
                "title": "Biology – Sheet 7",
                "url": "https://gentle-cactus-730737.netlify.app/",
            },
            {
                "title": "Glandular Epithelium",
                "url": "https://chipper-dolphin-bcf8bd.netlify.app/",
            }
        ],
        "Chemistry ⚗️": [
            {
                "title": "اختبار الكيمياء الأول",
                "url": "https://fluffy-monstera-071313.netlify.app/",
            },
            {
                "title": "Gases – Online MCQ Examination",
                "url": "https://shiny-gumption-8ffd6d.netlify.app/",
            },
            {
                "title": "Chemistry & Biochemistry – Sheet 2",
                "url": "https://jolly-frangipane-3806ef.netlify.app/",
            }
        ],
        "Physics ⚛️": [],
        "Mathematics 📐": [
            {
                "title": "Mathematics Examination – 50 Questions",
                "url": "https://wonderful-fairy-a28baf.netlify.app/",
            }
        ],
        "ICT 💻": [
            {
                "title": "ICT (1) – First Year – Lecture 4: Communication and Internet Technologies in Healthcare",
                "url": "https://precious-cocada-7c2697.netlify.app/",
            },
            {
                "title": "Introduction to ICT and Its Importance in Medicine",
                "url": "https://tranquil-gelato-702a2c.netlify.app/",
            },
            {
                "title": "ICT – Computer & Medical Data (Lectures 2 & 3)",
                "url": "https://incandescent-bonbon-71265d.netlify.app/",
            }
        ],
        "Medical Ethics 🩺": [
            {
                "title": "Medical Error",
                "url": "https://elaborate-stroopwafel-79ac3e.netlify.app/",
            },
            {
                "title": "Professionalism & Ethics",
                "url": "https://prismatic-puppy-36a877.netlify.app/",
            },
            {
                "title": "Doctors’ Professional Relations and Duties",
                "url": "https://rainbow-hamster-053d7f.netlify.app/",
            }
        ],
        "الدراسات الإسلامية 📖": [
            {
                "title": "الحكم الشرعي",
                "url": "https://mellifluous-pavlova-64ffa2.netlify.app/",
            },
            {
                "title": "امتحان أصول الفقه – المحاضرة الأولى",
                "url": "https://teal-seahorse-6841ff.netlify.app/",
            },
            {
                "title": "أصول الفقه والحكم الشرعي – المحاضرتان الأولى والثانية",
                "url": "https://precious-pothos-392c4a.netlify.app/",
            },
            {
                "title": "امتحان الدراسات الإسلامية – 50 سؤال",
                "url": "https://dulcet-phoenix-bd50ac.netlify.app/",
            }
        ],
        "الدراسات السودانية 🇸🇩": [
            {
                "title": "امتحان دراسات سودانية",
                "url": "https://harmonious-figolla-5085b3.netlify.app/",
            }
        ],
        "اللغة العربية 📝": [
            {
                "title": "Arabic Grammar Exam",
                "url": "https://arabic-grammar-exam.netlify.app/",
            }
        ],
        "اللغة الإنجليزية 🔤": [],
        "الإحصاء 📊": [
            {
                "title": "Research Methodology & Statistics | Lecture 1",
                "url": "https://timely-flan-918919.netlify.app/",
            }
        ],
    },
    "Semester Two": {},
    "Semester Three": {},
    "Semester Four": {},
    "Semester Five": {},
    "Semester Six": {},
}

WELCOME = "مرحباً بك في منصة نيرفتي 🌿\nاختر الـ Semester الذي تريد الدخول إليه:"

def semesters_keyboard():
    rows = [
        [InlineKeyboardButton(name, callback_data=f"sem:{name}")]
        for name in LIBRARY
    ]
    rows.append([InlineKeyboardButton("ℹ️ نبذة عن البوت", callback_data="about:bot")])
    return InlineKeyboardMarkup(rows)

def back_keyboard(target="home"):
    return InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ رجوع", callback_data=target)]])

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(WELCOME, reply_markup=semesters_keyboard())
    about_keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("ℹ️ نبذة عن البوت", callback_data="about:bot")]])
    await update.message.reply_text("للتعرّف على البوت:", reply_markup=about_keyboard)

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
            "💚 Nervity Exams\n"
            "معاً نحو التميز والنجاح.\n\n"
            "Produced by Dr Mohamed Abu Bakr"
        )
        await q.edit_message_text(about, reply_markup=back_keyboard("home"))
        return
    if data.startswith("sem:"):
        semester = data[4:]
        subjects = LIBRARY.get(semester, {})
        if not subjects:
            await q.edit_message_text(
                f"{semester}\nلا توجد مواد مضافة حالياً.",
                reply_markup=back_keyboard("home"))
            return
        keyboard = [[InlineKeyboardButton(subject, callback_data=f"sub:{semester}:{subject}")]
                    for subject in subjects]
        keyboard.append([InlineKeyboardButton("⬅️ رجوع", callback_data="home")])
        await q.edit_message_text(semester, reply_markup=InlineKeyboardMarkup(keyboard))
        return
    if data.startswith("sub:"):
        _, semester, subject = data.split(":", 2)
        items = LIBRARY.get(semester, {}).get(subject, [])
        if not items:
            await q.edit_message_text(
                subject + "\nلا توجد ملفات مضافة حالياً.",
                reply_markup=back_keyboard(f"sem:{semester}"))
            return
        keyboard = [[InlineKeyboardButton(item["title"], url=item["url"])]
                    for item in items if item.get("url")]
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
