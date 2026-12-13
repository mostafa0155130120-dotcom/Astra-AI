import re
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import Task, Memory


def _uses_arabic(message: str) -> bool:
    """Use Arabic only when the user's current request is primarily Arabic."""
    letters = [ch for ch in message if ch.isalpha()]
    if not letters:
        return False
    arabic = sum("\u0600" <= ch <= "\u06FF" for ch in letters)
    return arabic / len(letters) >= 0.25


def _localized(message: str, arabic: str, english: str) -> str:
    return arabic if _uses_arabic(message) else english


def _clean_command(message: str, patterns: list[str]) -> str:
    value = message.strip()
    for pattern in patterns:
        value = re.sub(pattern, "", value, count=1, flags=re.IGNORECASE)
    return value.strip(" \t\n:：-،,.")


async def execute_native_agent(agent: str, message: str, user_id: int, db: AsyncSession) -> str | None:
    """Execute database-backed agent actions. Return None when the request is not a supported action."""
    text = message.strip()
    lowered = text.lower()

    if agent == "task":
        if any(k in lowered for k in ["list tasks", "show tasks", "my tasks", "مهامي", "اعرض المهام", "كل المهام", "قائمة المهام"]):
            rows = await db.scalars(select(Task).where(Task.user_id == user_id).order_by(Task.created_at.desc()).limit(30))
            tasks = list(rows)
            if not tasks:
                return _localized(text, "مفيش مهام مسجلة لسه. ابعت: ضيف مهمة وبعدها اكتب وصف المهمة.", "You do not have any tasks yet. Say “add task”, followed by the task description.")
            heading = _localized(text, "مهامك الحالية:", "Here are your current tasks:")
            return heading + "\n" + "\n".join(
                f"{'✓' if t.status == 'completed' else '○'} #{t.id} — {t.description} (priority {t.priority}/5)"
                for t in tasks
            )

        complete = re.search(r"(?:complete|finish|done|mark\s+done|اكمل|خلص|انهِ|انهي).*?(\d+)", lowered)
        if complete:
            task_id = int(complete.group(1))
            task = await db.scalar(select(Task).where(Task.id == task_id, Task.user_id == user_id))
            if task is None:
                return _localized(text, f"مش لاقي مهمة بالرقم #{task_id} في مساحة العمل دي.", f"I could not find task #{task_id} in this workspace.")
            task.status = "completed"
            await db.commit()
            return _localized(text, f"تم إنجاز المهمة #{task.id}: {task.description}", f"Task #{task.id} completed: {task.description}")

        is_create = any(k in lowered for k in ["add task", "create task", "new task", "ضيف مهمة", "اضف مهمة", "أضف مهمة", "اعمل مهمة", "سجل مهمة", "عايز اعمل تاسك"])
        if is_create:
            description = _clean_command(text, [
                r"^(?:please\s+)?(?:add|create|new)\s+task\s*",
                r"^(?:ضيف|اضف|أضف|اعمل|سجل)\s+(?:لي\s+)?(?:مهمة|تاسك)\s*",
                r"^عايز\s+اعمل\s+(?:مهمة|تاسك)\s*",
            ])
            if not description:
                return _localized(text, "اكتب وصف المهمة بعد عبارة «ضيف مهمة»، مثال: ضيف مهمة أراجع محاضرة الذكاء الاصطناعي.", "Please provide a task description after “add task”, for example: Add task — review my AI lecture.")
            task = Task(user_id=user_id, description=description, priority=3)
            db.add(task)
            await db.commit()
            await db.refresh(task)
            return _localized(text, f"اتضافت المهمة بنجاح. رقمها #{task.id}: {task.description}", f"Task created successfully. ID #{task.id}: {task.description}")
        return _localized(text, "أقدر أنفذ مهام فعلية في مساحة العمل: «ضيف مهمة ...»، «اعرض مهامي»، أو «أنجز المهمة رقم 3».", "I can manage tasks in this workspace. Try “add task …”, “list tasks”, or “complete task 3”.")

    if agent == "memory":
        if any(k in lowered for k in ["list memories", "show memories", "what do you remember", "اعرض ذكرياتي", "ايه فاكر", "ماذا تتذكر", "الذكريات المحفوظة"]):
            rows = await db.scalars(select(Memory).where(Memory.user_id == user_id).order_by(Memory.created_at.desc()).limit(30))
            memories = list(rows)
            if not memories:
                return _localized(text, "لسه مفيش معلومات محفوظة. قولّي «افتكر إن ...» لحفظ معلومة.", "There are no saved memories yet. Say “remember that …” to save one.")
            heading = _localized(text, "المعلومات المحفوظة في مساحة العمل دي:", "Saved information in this workspace:")
            return heading + "\n" + "\n".join(f"• [{m.category}] {m.content}" for m in memories)

        is_save = any(k in lowered for k in ["remember that", "remember:", "save memory", "store this", "افتكر ان", "افتكر إن", "احفظ ان", "احفظ إن", "خزن ان", "خزن إن", "سجل عندك"])
        if is_save:
            content = _clean_command(text, [
                r"^(?:please\s+)?remember\s+that\s*",
                r"^remember:\s*",
                r"^(?:save memory|store this)\s*",
                r"^(?:افتكر ان|افتكر إن|احفظ ان|احفظ إن|خزن ان|خزن إن|سجل عندك)\s*",
            ])
            if not content:
                return _localized(text, "اكتب المعلومة اللي عايزني أحفظها، مثال: افتكر إن عندي مشروع اسمه Astra AI.", "Please tell me what you'd like me to remember, for example: Remember that I have a project called Astra AI.")
            item = Memory(user_id=user_id, category="general", content=content)
            db.add(item)
            await db.commit()
            return _localized(text, "حفظت المعلومة في ذاكرة مساحة العمل الحالية.", "I saved that information to this workspace’s memory.")

        terms = [w for w in re.findall(r"[\w\u0600-\u06FF]+", text) if len(w) > 2]
        query = select(Memory).where(Memory.user_id == user_id).order_by(Memory.created_at.desc()).limit(30)
        rows = list(await db.scalars(query))
        matches = [m for m in rows if any(term.lower() in m.content.lower() for term in terms)]
        if not matches:
            return _localized(text, "ملقتش معلومة محفوظة مرتبطة بسؤالك. تقدر تحفظ معلومة بقول «افتكر إن ...».", "I could not find a saved memory related to your question. You can save one by saying “remember that …”.")
        heading = _localized(text, "لقيت المعلومات دي في الذاكرة:", "I found these matching memories:")
        return heading + "\n" + "\n".join(f"• [{m.category}] {m.content}" for m in matches[:10])

    return None
