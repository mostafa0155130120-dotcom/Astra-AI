"""Explicit task/memory commands, matched only at the start of a message."""
import re

_P = r"^\s*(?:(?:please|can you|could you|من فضلك|لو سمحت)\s+)?"

def _c(body):
    return re.compile(_P + "(?:" + body + ")", re.IGNORECASE)

TASK_CREATE = _c(r"(?:add|create|new)\s+(?:a\s+)?task\b|(?:remind\s+me\s+to|don.t\s+let\s+me\s+forget\s+to|i\s+need\s+to\s+remember\s+to|todo\s*:)\s*|(?:ضيف|اضف|أضف|اعمل|سجل)\s+(?:لي\s+)?(?:مهمة|تاسك)|عايز\s+اعمل\s+(?:مهمة|تاسك)|(?:فكرني|فكّرني|ذكرني|ذكّرني)(?:\s+(?:إن|ان|ب|بـ))?")
TASK_LIST = _c(r"(?:(?:list|show)\s+(?:all\s+)?(?:my\s+)?tasks|my tasks|(?:اعرض\s+)?مهامي|اعرض المهام|كل المهام|قائمة المهام)\s*[.?؟!]*$")
TASK_COMPLETE = _c(r"(?:complete|finish|done|mark(?=\s+task)|اكمل|أكمل|خلص|انهِ|انهي|أنهي|أنجز|انجز)\s+(?:(?:the\s+)?task\s+|(?:ال)?(?:مهمة|تاسك)\s+)?(?:رقم\s+)?#?(\d+)(?:\s+(?:as\s+)?(?:done|complete))?\s*[.!]*$")
MEMORY_SAVE = _c(r"remember\s+that\b|remember:|keep\s+in\s+mind\s+that\b|save\s+memory\b|save\s+this\s+for\s+later\b|store\s+this\b|(?:افتكر|احفظ|خزن)\s+(?:ان|إن)(?=\s)|(?:خلي|خلّي)\s+بالك\s+(?:ان|إن)|سجل عندك")
MEMORY_LIST = _c(r"(?:list|show)\s+(?:my\s+)?memories\b|what do you remember\s*\??$|اعرض ذكرياتي|ايه فاكر\s*[?؟]?$|ماذا تتذكر\s*[?؟]?$|الذكريات المحفوظة")
