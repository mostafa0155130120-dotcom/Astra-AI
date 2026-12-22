import re
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.agents.retrieval import normalize_arabic, normalize_token
from app.models import Task, Memory


def _uses_arabic(message: str) -> bool:
    """Use Arabic only when the user's current request is primarily Arabic."""
    letters = [ch for ch in (message or "") if ch.isalpha()]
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


async def retrieve_relevant_memories(
    db: AsyncSession,
    user_id: int,
    query: str,
    limit: int = 4,
) -> list[dict]:
    """Find user-owned memories relevant to the current query for cross-agent context."""
    raw_terms = [
        w for w in re.findall(r"[\w\u0600-\u06FF]+", query or "")
        if len(w) > 2
    ]
    if not raw_terms:
        return []
    norm_terms = {normalize_token(term) for term in raw_terms if len(normalize_token(term)) > 1}
    if not norm_terms:
        return []

    rows = list(
        await db.scalars(
            select(Memory)
            .where(Memory.user_id == user_id)
            .order_by(Memory.created_at.desc())
            .limit(40)
        )
    )
    scored: list[tuple[int, int, Memory]] = []
    for idx, mem in enumerate(rows):
        content_norm = normalize_arabic((mem.content or "").lower())
        hits = sum(1 for term in norm_terms if term in content_norm)
        if hits > 0:
            scored.append((hits, idx, mem))
    scored.sort(key=lambda entry: (-entry[0], entry[1]))
    return [
        {
            "id": mem.id,
            "category": mem.category,
            "content": mem.content,
            "score": hits,
        }
        for hits, _, mem in scored[:limit]
    ]


async def execute_native_agent(agent: str, message: str, user_id: int, db: AsyncSession) -> str | None:
    """Execute database-backed agent actions. Return None when the request is not a supported action."""
    text = message.strip()
    lowered = text.lower()
    norm = normalize_arabic(lowered)

    if agent == "task":
        if any(k in lowered or k in norm for k in [
            "list tasks", "show tasks", "my tasks", "all tasks",
            "مهامي", "اعرض المهام", "عرض المهام", "كل المهام", "قائمة المهام", "قايمه المهام", "ايه مهامي",
        ]):
            rows = await db.scalars(
                select(Task).where(Task.user_id == user_id).order_by(Task.created_at.desc()).limit(30)
            )
            tasks = list(rows)
            if not tasks:
                return _localized(
                    text,
                    "لا توجد مهام مسجلة حالياً. اكتب: «ضيف مهمة» متبوعة بوصف المهمة.",
                    "You do not have any tasks yet. Say “add task” followed by the task description.",
                )
            heading = _localized(text, "مهامك الحالية:", "Here are your current tasks:")
            pending = sum(1 for t in tasks if t.status != "completed")
            summary = _localized(
                text,
                f"({pending} متبقية من {len(tasks)})",
                f"({pending} pending of {len(tasks)})",
            )
            return f"{heading} {summary}\n" + "\n".join(
                f"{'✓' if t.status == 'completed' else '○'} #{t.id} — {t.description} (priority {t.priority}/5)"
                for t in tasks
            )

        complete = re.search(
            r"(?:complete|finish|done|mark\s+(?:as\s+)?done|check\s+off|اكمل|أكمل|خلص|انهِ|انهي|أنجز|انجز|تمت|شطب).*?#?(\d+)",
            lowered,
        )
        if complete:
            task_id = int(complete.group(1))
            task = await db.scalar(select(Task).where(Task.id == task_id, Task.user_id == user_id))
            if task is None:
                return _localized(
                    text,
                    f"لم أجد مهمة بالرقم #{task_id} في مساحة العمل هذه.",
                    f"I could not find task #{task_id} in this workspace.",
                )
            task.status = "completed"
            await db.commit()
            return _localized(
                text,
                f"تم إنجاز المهمة #{task.id}: {task.description}",
                f"Task #{task.id} completed: {task.description}",
            )

        is_create = any(k in lowered for k in [
            "add task", "create task", "new task", "add a task", "remind me to",
            "ضيف مهمة", "اضف مهمة", "أضف مهمة", "ضيف لي مهمة", "أضف لي مهمة",
            "اعمل مهمة", "سجل مهمة", "عايز اعمل تاسك", "ذكرني ب", "ذكرني ان", "ذكرني إن",
        ])
        if is_create:
            description = _clean_command(text, [
                r"^(?:please\s+)?(?:add|create|new)\s+(?:a\s+)?task\s*",
                r"^(?:please\s+)?remind\s+me\s+to\s+",
                r"^(?:ممكن\s+|لو\s+سمحت\s+)?(?:ضيف|اضف|أضف|اعمل|سجل)\s+(?:لي\s+)?(?:مهمة|تاسك)\s*",
                r"^عايز\s+اعمل\s+(?:مهمة|تاسك)\s*",
                r"^(?:ذكرني|فكرني)\s+(?:بـ|ب|ان|إن)\s*",
            ])
            if not description:
                return _localized(
                    text,
                    "اكتب وصف المهمة بعد «ضيف مهمة»، مثال: ضيف مهمة أراجع محاضرة الذكاء الاصطناعي.",
                    "Please provide a task description after “add task”, for example: Add task — review my AI lecture.",
                )
            priority = 3
            if any(w in lowered for w in ["urgent", "high priority", "asap", "عاجل", "مهم جداً", "مهم جدا", "أولوية عالية"]):
                priority = 5
            elif any(w in lowered for w in ["low priority", "later", "مش مستعجل", "أولوية منخفضة"]):
                priority = 2
            task = Task(user_id=user_id, description=description, priority=priority)
            db.add(task)
            await db.commit()
            await db.refresh(task)
            return _localized(
                text,
                f"تمت إضافة المهمة بنجاح. رقمها #{task.id}: {task.description}",
                f"Task created successfully. ID #{task.id}: {task.description}",
            )

        # For open-ended planning questions (e.g. "help me plan my study week"), let the LLM answer!
        if any(k in lowered for k in ["plan", "schedule", "roadmap", "break down", "خطة", "خطه", "جدول مذاكرة", "نظم وقتي", "قسم"]):
            return None

        return _localized(
            text,
            "يمكنني إدارة مهامك مباشرة في مساحة العمل: «ضيف مهمة ...»، «اعرض مهامي»، أو «أنجز المهمة رقم 3».",
            "I can manage tasks in this workspace. Try “add task …”, “list tasks”, or “complete task 3”.",
        )

    if agent == "memory":
        if any(k in lowered or k in norm for k in [
            "list memories", "show memories", "what do you remember", "my memories",
            "اعرض ذكرياتي", "عرض الذاكرة", "ايه فاكر", "ماذا تتذكر", "الذكريات المحفوظة", "ايه المحفوظ",
        ]):
            rows = await db.scalars(
                select(Memory).where(Memory.user_id == user_id).order_by(Memory.created_at.desc()).limit(30)
            )
            memories = list(rows)
            if not memories:
                return _localized(
                    text,
                    "لا توجد معلومات محفوظة بعد. قل «افتكر إن ...» لحفظ معلومة.",
                    "There are no saved memories yet. Say “remember that …” to save one.",
                )
            heading = _localized(text, "المعلومات المحفوظة في مساحة العمل:", "Saved information in this workspace:")
            return heading + "\n" + "\n".join(f"• [{m.category}] {m.content}" for m in memories)

        is_save = any(k in lowered for k in [
            "remember that", "remember:", "save memory", "store this", "keep in mind that",
            "افتكر ان", "افتكر إن", "احفظ ان", "احفظ إن", "خزن ان", "خزن إن", "سجل عندك", "ممكن تحفظ",
        ])
        if is_save:
            content = _clean_command(text, [
                r"^(?:please\s+)?remember\s+that\s*",
                r"^remember:\s*",
                r"^(?:please\s+)?keep\s+in\s+mind\s+that\s*",
                r"^(?:save memory|store this)\s*",
                r"^(?:ممكن\s+|لو\s+سمحت\s+)?(?:افتكر ان|افتكر إن|احفظ ان|احفظ إن|خزن ان|خزن إن|سجل عندك|تحفظ)\s*",
            ])
            if not content:
                return _localized(
                    text,
                    "اكتب المعلومة التي تريد حفظها، مثال: افتكر إن عندي مشروع اسمه Astra AI.",
                    "Please tell me what you'd like me to remember, for example: Remember that I have a project called Astra AI.",
                )
            item = Memory(user_id=user_id, category="general", content=content)
            db.add(item)
            await db.commit()
            return _localized(
                text,
                "حفظت المعلومة في ذاكرة مساحة العمل الحالية.",
                "I saved that information to this workspace’s memory.",
            )

        terms = [w for w in re.findall(r"[\w\u0600-\u06FF]+", text) if len(w) > 2]
        query = select(Memory).where(Memory.user_id == user_id).order_by(Memory.created_at.desc()).limit(30)
        rows = list(await db.scalars(query))
        matches = [
            m for m in rows
            if any(
                term.lower() in m.content.lower()
                or normalize_token(term) in normalize_arabic(m.content.lower())
                for term in terms
            )
        ]
        if not matches:
            return _localized(
                text,
                "لم أجد معلومة محفوظة مرتبطة بسؤالك. يمكنك حفظ معلومة بقول «افتكر إن ...».",
                "I could not find a saved memory related to your question. You can save one by saying “remember that …”.",
            )
        heading = _localized(text, "وجدت المعلومات التالية في الذاكرة:", "I found these matching memories:")
        return heading + "\n" + "\n".join(f"• [{m.category}] {m.content}" for m in matches[:10])

    return None
