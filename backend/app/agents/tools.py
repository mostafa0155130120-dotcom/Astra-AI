import re
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import Task, Memory


def _uses_arabic(message: str) -> bool:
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


async def execute_native_agent(
    agent: str,
    message: str,
    user_id: int,
    db: AsyncSession,
    trace: list[dict] | None = None,
) -> str | None:
    """Execute database-backed Task and Memory actions in the authenticated user's workspace.

    Mutations are flushed and verified here, but committed by the enclosing chat transaction.
    """
    def record(tool: str, operation: str, status: str, verified: bool = False) -> None:
        if trace is not None:
            trace.append({
                "tool": tool,
                "operation": operation,
                "status": status,
                "verified": verified,
                "attempts": 1,
            })
    text = message.strip()
    lowered = text.lower()

    if agent == "task":
        if ("task" in lowered and any(k in lowered for k in ["list", "show", "display", "my", "pending", "completed", "all"])) or any(k in lowered for k in ["مهامي", "اعرض المهام", "كل المهام", "قائمة المهام"]):
            query = select(Task).where(Task.user_id == user_id).order_by(Task.created_at.desc()).limit(50)
            if any(k in lowered for k in ["pending", "incomplete", "غير المنجزة", "المعلقة"]):
                query = query.where(Task.status != "completed")
            elif any(k in lowered for k in ["completed", "finished", "المنجزة", "المكتملة"]):
                query = query.where(Task.status == "completed")
            tasks = list(await db.scalars(query))
            if not tasks:
                return _localized(text, "مفيش مهام مطابقة لطلبك.", "There are no tasks matching that request.")
            heading = _localized(text, "مهامك:", "Your tasks:")
            return heading + "\n" + "\n".join(
                f"{'✓' if task.status == 'completed' else '○'} #{task.id} — {task.description} (priority {task.priority}/5)"
                for task in tasks
            )

        complete = re.search(r"(?:complete|finish|done|mark\s+done|اكمل|خلص|انهِ|انهي).*?#?\s*(\d+)", lowered)
        if complete:
            task_id = int(complete.group(1))
            task = await db.scalar(select(Task).where(Task.id == task_id, Task.user_id == user_id))
            if task is None:
                record("task.complete", "update", "not_found", True)
                return _localized(text, f"مش لاقي مهمة بالرقم #{task_id} في مساحة العمل دي.", f"I could not find task #{task_id} in this workspace.")
            task.status = "completed"
            await db.flush()
            await db.refresh(task)
            verified = task.status == "completed"
            record("task.complete", "update", "completed" if verified else "failed", verified)
            if not verified:
                raise RuntimeError("Task completion could not be verified after flush.")
            return _localized(text, f"تم إنجاز المهمة #{task.id}: {task.description}", f"Task #{task.id} completed: {task.description}")

        delete_match = re.search(r"(?:delete|remove|cancel)\s+task\s+#?\s*(\d+)|(?:احذف|امسح|الغِ|الغي)\s+(?:المهمة|مهمة)\s*#?\s*(\d+)", lowered)
        if delete_match:
            task_id = int(delete_match.group(1) or delete_match.group(2))
            task = await db.scalar(select(Task).where(Task.id == task_id, Task.user_id == user_id))
            if task is None:
                record("task.delete", "delete", "not_found", True)
                return _localized(text, f"مش لاقي مهمة بالرقم #{task_id} في مساحة العمل دي.", f"I could not find task #{task_id} in this workspace.")
            await db.delete(task)
            await db.flush()
            remaining = await db.scalar(select(Task.id).where(Task.id == task_id, Task.user_id == user_id))
            verified = remaining is None
            record("task.delete", "delete", "completed" if verified else "failed", verified)
            if not verified:
                raise RuntimeError("Task deletion could not be verified after flush.")
            return _localized(text, f"تم حذف المهمة #{task_id}.", f"Task #{task_id} was deleted.")

        is_create = any(k in lowered for k in ["add task", "create task", "new task", "ضيف مهمة", "اضف مهمة", "أضف مهمة", "اعمل مهمة", "سجل مهمة", "عايز اعمل تاسك"])
        if is_create:
            description = _clean_command(text, [
                r"^(?:please\s+)?(?:add|create|new)\s+task\s*",
                r"^(?:ضيف|اضف|أضف|اعمل|سجل)\s+(?:لي\s+)?(?:مهمة|تاسك)\s*",
                r"^عايز\s+اعمل\s+(?:مهمة|تاسك)\s*",
            ])
            if not description:
                record("task.create", "create", "needs_input", True)
                return _localized(text, "اكتب وصف المهمة بعد «ضيف مهمة».", "Please add a description after “add task”.")
            priority_match = re.search(r"(?:priority|أولوية|اولوية)\s*([1-5])", description, re.IGNORECASE)
            priority = int(priority_match.group(1)) if priority_match else 3
            if priority_match:
                description = (description[:priority_match.start()] + description[priority_match.end():]).strip(" ,؛")
            task = Task(user_id=user_id, description=description, priority=priority)
            db.add(task)
            await db.flush()
            await db.refresh(task)
            verified = task.id is not None and task.user_id == user_id and task.description == description
            record("task.create", "create", "completed" if verified else "failed", verified)
            if not verified:
                raise RuntimeError("Task creation could not be verified after flush.")
            return _localized(text, f"اتضافت المهمة بنجاح. رقمها #{task.id}: {task.description} (الأولوية {priority}/5)", f"Task created. ID #{task.id}: {task.description} (priority {priority}/5)")

        # Non-CRUD requests (especially planning) should reach the Task LLM agent.
        return None

    if agent == "memory":
        if (("memori" in lowered or "memory" in lowered) and any(k in lowered for k in ["list", "show", "display", "all", "saved"])) or any(k in lowered for k in ["what do you remember", "اعرض ذكرياتي", "ايه فاكر", "ماذا تتذكر", "الذكريات المحفوظة"]):
            rows = await db.scalars(select(Memory).where(Memory.user_id == user_id).order_by(Memory.created_at.desc()).limit(50))
            memories = list(rows)
            if not memories:
                return _localized(text, "لسه مفيش معلومات محفوظة.", "There are no saved memories yet.")
            heading = _localized(text, "المعلومات المحفوظة:", "Saved information:")
            return heading + "\n" + "\n".join(f"• #{item.id} [{item.category}] {item.content}" for item in memories)

        delete_match = re.search(r"(?:delete|remove|forget)\s+memory\s+#?\s*(\d+)|(?:احذف|امسح|انسى|انسَ)\s+(?:الذاكرة|المعلومة|ذكرى)\s*#?\s*(\d+)", lowered)
        if delete_match:
            memory_id = int(delete_match.group(1) or delete_match.group(2))
            item = await db.scalar(select(Memory).where(Memory.id == memory_id, Memory.user_id == user_id))
            if item is None:
                record("memory.delete", "delete", "not_found", True)
                return _localized(text, f"مش لاقي معلومة محفوظة بالرقم #{memory_id}.", f"I could not find saved memory #{memory_id}.")
            await db.delete(item)
            await db.flush()
            remaining = await db.scalar(select(Memory.id).where(Memory.id == memory_id, Memory.user_id == user_id))
            verified = remaining is None
            record("memory.delete", "delete", "completed" if verified else "failed", verified)
            if not verified:
                raise RuntimeError("Memory deletion could not be verified after flush.")
            return _localized(text, f"تم حذف المعلومة #{memory_id} من ذاكرة مساحة العمل.", f"Memory #{memory_id} was deleted from this workspace.")

        is_save = any(k in lowered for k in ["remember that", "remember:", "save memory", "store this", "افتكر ان", "افتكر إن", "احفظ ان", "احفظ إن", "خزن ان", "خزن إن", "سجل عندك"])
        if is_save:
            content = _clean_command(text, [
                r"^(?:please\s+)?remember\s+that\s*",
                r"^remember:\s*",
                r"^(?:save memory|store this)\s*",
                r"^(?:افتكر ان|افتكر إن|احفظ ان|احفظ إن|خزن ان|خزن إن|سجل عندك)\s*",
            ])
            if not content:
                return _localized(text, "اكتب المعلومة اللي عايزني أحفظها.", "Please provide the information you want me to remember.")
            item = Memory(user_id=user_id, category="general", content=content)
            db.add(item)
            await db.flush()
            await db.refresh(item)
            verified = item.id is not None and item.user_id == user_id and item.content == content
            record("memory.create", "create", "completed" if verified else "failed", verified)
            if not verified:
                raise RuntimeError("Memory creation could not be verified after flush.")
            return _localized(text, f"حفظت المعلومة في مساحة العمل برقم #{item.id}.", f"Saved this memory in your workspace as #{item.id}.")

        terms = [word for word in re.findall(r"[\w\u0600-\u06FF]+", text) if len(word) > 2]
        query = select(Memory).where(Memory.user_id == user_id).order_by(Memory.created_at.desc()).limit(50)
        rows = list(await db.scalars(query))
        matches = [item for item in rows if any(term.lower() in item.content.lower() for term in terms)]
        if not matches:
            return _localized(text, "ملقتش معلومة محفوظة مرتبطة بسؤالك. تقدر تحفظ معلومة بقول «افتكر إن ...».", "I could not find a saved memory related to your question. Say “remember that …” to save one.")
        heading = _localized(text, "لقيت المعلومات دي في الذاكرة:", "I found these matching memories:")
        return heading + "\n" + "\n".join(f"• #{item.id} [{item.category}] {item.content}" for item in matches[:10])

    return None


def should_persist_task_plan(message: str) -> bool:
    """Persist generated workflow tasks only when the user explicitly asks to create/save tasks."""
    text = " ".join((message or "").lower().split())
    explicit_phrases = (
        "create tasks", "add tasks", "turn findings into tasks",
        "turn the findings into tasks", "convert findings into tasks",
        "save these tasks", "add them to my tasks", "make tasks from",
        "حول النتائج لمهام", "حوّل النتائج لمهام", "حوّلها لمهام",
        "سجل المهام", "ضيف المهام", "أضف المهام", "اعمل مهام",
    )
    return any(phrase in text for phrase in explicit_phrases)


def extract_task_items(text: str, limit: int = 10) -> list[str]:
    """Extract concise numbered or bulleted action items from a specialist plan."""
    items = []
    seen = set()
    for line in (text or "").splitlines():
        candidate = re.sub(r"^\s*(?:(?:\d{1,2}[.)])|[-*•])\s+", "", line).strip()
        if candidate == line.strip():
            candidate = re.sub(r"^\s*task\s+\d+\s*[:.)-]\s*", "", line, flags=re.IGNORECASE).strip()
        candidate = re.sub(r"^\*\*(.+?)\*\*$", r"\1", candidate).strip(" \t-*•")
        candidate = re.sub(r"\s+", " ", candidate)
        if not 5 <= len(candidate) <= 240:
            continue
        if candidate.endswith(":") or candidate.startswith("#"):
            continue
        key = candidate.casefold()
        if key not in seen:
            seen.add(key)
            items.append(candidate)
        if len(items) >= limit:
            break
    return items



def filter_new_task_items(items: list[str], existing_descriptions: list[str]) -> list[str]:
    """Skip tasks already present for this user, independent of status or letter case."""
    def normalize(value: str) -> str:
        return re.sub(r"[^\w\u0600-\u06FF]+", " ", (value or "").casefold()).strip()

    existing = {normalize(value) for value in existing_descriptions if normalize(value)}
    unique_new = []
    seen = set()
    for item in items:
        key = normalize(item)
        if key and key not in existing and key not in seen:
            seen.add(key)
            unique_new.append(item)
    return unique_new
