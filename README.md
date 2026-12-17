# Nervity Exams Bot

Telegram library menu:
1. Arabic welcome message.
2. Semester One through Semester Six.
3. Semester → subject → original file title (Sheet / Lesson / Exam).
4. Exam buttons open their supplied Nervity URLs.
5. Back navigation.

## Render setup
- Service type: Background Worker
- Runtime: Python 3
- Build command: `pip install -r requirements.txt`
- Start command: `python bot.py`
- Environment variable: `BOT_TOKEN` = token from BotFather

Do not commit the bot token to this repository.

## Add subjects and exam links
Edit `LIBRARY` in `bot.py`. Example:

```python
"Semester One": {
    "Biology": [
        {"title": "Sheet 1", "url": "https://your-exam-link"}
    ],
    "Chemistry": [
        {"title": "Lesson 1", "url": "https://your-exam-link"}
    ]
}
```
Keep each file's original title and place it under its correct subject.
