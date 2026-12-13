import re
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import Task, Memory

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
                return "مفيش مهام مسجلة لسه. ابعت: ضيف مهمة وبعدها اكتب وصف المهمة."
            return "مهامك الحالية:\n" + "\n".join(
                f"{'✓' if t.status == 'completed' else '○'} #{t.id} — {t.description} (الأولوية {t.priority}/5)"
                for t in tasks
            )

        complete = re.search(r"(?:complete|finish|done|mark\s+done|اكمل|خلص|انهِ|انهي).*?(\d+)", lowered)
        if complete:
            task_id = int(complete.group(1))
            task = await db.scalar(select(Task).where(Task.id == task_id, Task.user_id == user_id))
            if task is None:
                return f"مش لاقي مهمة بالرقم #{task_id} في مساحة العمل دي."
            task.status = "completed"
            await db.commit()
            return f"تم إنجاز المهمة #{task.id}: {task.description}"

        is_create = any(k in lowered for k in ["add task", "create task", "new task", "ضيف مهمة", "اضف مهمة", "أضف مهمة", "اعمل مهمة", "سجل مهمة", "عايز اعمل تاسك"])
        if is_create:
            description = _clean_command(text, [
                r"^(?:please\s+)?(?:add|create|new)\s+task\s*",
                r"^(?:ضيف|اضف|أضف|اعمل|سجل)\s+(?:لي\s+)?(?:مهمة|تاسك)\s*",
                r"^عايز\s+اعمل\s+(?:مهمة|تاسك)\s*",
            ])
            if not description:
                return "اكتب وصف المهمة بعد عبارة «ضيف مهمة»، مثال: ضيف مهمة أراجع محاضرة الذكاء الاصطناعي."
            task = Task(user_id=user_id, description=description, priority=3)
            db.add(task)
            await db.commit()
            await db.refresh(task)
            return f"اتضافت المهمة بنجاح. رقمها #{task.id}: {task.description}"
        return "أقدر أنفذ مهام فعلية في مساحة العمل: «ضيف مهمة ...»، «اعرض مهامي»، أو «أنجز المهمة رقم 3»."

    if agent == "memory":
        if any(k in lowered for k in ["list memories", "show memories", "what do you remember", "اعرض ذكرياتي", "ايه فاكر", "ماذا تتذكر", "الذكريات المحفوظة"]):
            rows = await db.scalars(select(Memory).where(Memory.user_id == user_id).order_by(Memory.created_at.desc()).limit(30))
            memories = list(rows)
            if not memories:
                return "لسه مفيش معلومات محفوظة. قولّي «افتكر إن ...» لحفظ معلومة."
            return "المعلومات المحفوظة في مساحة العمل دي:\n" + "\n".join(f"• [{m.category}] {m.content}" for m in memories)

        is_save = any(k in lowered for k in ["remember that", "remember:", "save memory", "store this", "افتكر ان", "افتكر إن", "احفظ ان", "احفظ إن", "خزن ان", "خزن إن", "سجل عندك"])
        if is_save:
            content = _clean_command(text, [
                r"^(?:please\s+)?remember\s+that\s*",
                r"^remember:\s*",
                r"^(?:save memory|store this)\s*",
                r"^(?:افتكر ان|افتكر إن|احفظ ان|احفظ إن|خزن ان|خزن إن|سجل عندك)\s*",
            ])
            if not content:
                return "اكتب المعلومة اللي عايزني أحفظها، مثال: افتكر إن عندي مشروع اسمه Astra AI."
            item = Memory(user_id=user_id, category="general", content=content)
            db.add(item)
            await db.commit()
            return "حفظت المعلومة في ذاكرة مساحة العمل الحالية."
        terms = [w for w in re.findall(r"[\w\u0600-\u06FF]+", text) if len(w) > 2]
        query = select(Memory).where(Memory.user_id == user_id).order_by(Memory.created_at.desc()).limit(30)
        rows = list(await db.scalars(query))
        matches = [m for m in rows if any(term.lower() in m.content.lower() for term in terms)]
        if not matches:
            return "ملقتش معلومة محفوظة مرتبطة بسؤالك. تقدر تحفظ معلومة بقول «افتكر إن ...»."
        return "لقيت المعلومات دي في الذاكرة:\n" + "\n".join(f"• [{m.category}] {m.content}" for m in matches[:10])

    return None
