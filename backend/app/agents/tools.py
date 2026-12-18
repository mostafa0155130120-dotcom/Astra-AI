import re
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import Task, Memory
from app.agents.tool_registry import can_execute_automatically, can_execute_with_explicit_intent
from app.agents.language import detect_response_style


def _localized(message: str, arabic: str, english: str) -> str:
    style = detect_response_style(message)
    if style.startswith("Arabic"):
        return arabic
    if style.startswith("Franco-Arabic"):
        franco = {
            "مفيش مهام مطابقة لطلبك.": "Mafeesh maham motab2a le talabak.",
            "مهامك:": "Maham-ak:",
            "لسه مفيش معلومات محفوظة.": "Lessa mafesh ma3lomat mahfoza.",
            "المعلومات المحفوظة:": "El ma3lomat el mahfoza:",
        }
        if english.startswith("I could not find task #"):
            return english.replace("I could not find task #", "Mala2etsh task #").replace(" in this workspace.", " fel workspace da.")
        if english.startswith("Task #") and " completed: " in english:
            return english.replace(" completed: ", " et3amal: ")
        if english.startswith("Task #") and " was deleted." in english:
            return english.replace(" was deleted.", " etmasa7.")
        if english.startswith("Task created. ID #"):
            return english.replace("Task created. ID #", "El task et3amal! ID #").replace(" (priority ", " (el awlaweya ")
        if english.startswith("Please add a description"):
            return "Ektb wasf el task ba3d 'add task'."
        if english.startswith("I could not find saved memory #"):
            return english.replace("I could not find saved memory #", "Mala2etsh memory #")
        if english.startswith("Memory #") and " was deleted " in english:
            return english.replace(" was deleted from this workspace.", " etmasa7et men el workspace.")
        if english.startswith("Saved this memory in your workspace"):
            return english.replace("Saved this memory in your workspace as", "7afezt el memory fel workspace b raqam")
        if english.startswith("I could not find a saved memory"):
            return "Mala2etsh memory mahfoza related be so2alak. Momken te2olly 'eftaker en ...' 3ashan a7fazha."
        if english.startswith("Please provide the information"):
            return "Ektb el ma3loma elli 3ayezni a7fazha."
        return franco.get(arabic, english)
    return english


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
            if not can_execute_automatically("task.list"):
                raise PermissionError("Task listing is not permitted by the tool policy.")
            query = select(Task).where(Task.user_id == user_id).order_by(Task.created_at.desc()).limit(50)
            if any(k in lowered for k in ["pending", "incomplete", "غير المنجزة", "المعلقة"]):
                query = query.where(Task.status != "completed")
            elif any(k in lowered for k in ["completed", "finished", "المنجزة", "المكتملة"]):
                query = query.where(Task.status == "completed")
            tasks = list(await db.scalars(query))
            record("task.list", "list", "completed", True)
            if not tasks:
                return _localized(text, "مفيش مهام مطابقة لطلبك.", "There are no tasks matching that request.")
            heading = _localized(text, "مهامك:", "Your tasks:")
            return heading + "\n" + "\n".join(
                f"{'✓' if task.status == 'completed' else '○'} #{task.id} — {task.description} (priority {task.priority}/5)"
                for task in tasks
            )

        complete = re.match(r"^(?:please\s+)?(?:complete|finish|mark\s+done)\s+(?:task\s+)?#?\s*(\d+)\s*$|^(?:اكمل|خلص|انهِ|انهي)\s+(?:المهمة|مهمة)?\s*#?\s*(\d+)\s*$", text, re.IGNORECASE)
        if complete:
            if not can_execute_automatically("task.update"):
                raise PermissionError("Task updates are not permitted by the tool policy.")
            task_id = int(complete.group(1) or complete.group(2))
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

        delete_match = re.match(r"^(?:please\s+)?(?:delete|remove|cancel)\s+task\s+#?\s*(\d+)|^(?:احذف|امسح|الغِ|الغي)\s+(?:المهمة|مهمة)\s*#?\s*(\d+)", lowered)
        if delete_match:
            if not can_execute_with_explicit_intent("task.delete", explicit_intent=True):
                raise PermissionError("Task deletion is not permitted by the tool policy.")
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

        is_create = bool(re.match(r"^(?:please\s+)?(?:add|create|new)\s+task\b|^(?:ضيف|اضف|أضف|اعمل|سجل)\s+(?:لي\s+)?(?:مهمة|تاسك)\b|^عايز\s+اعمل\s+(?:مهمة|تاسك)\b", text, re.IGNORECASE))
        if is_create:
            if not can_execute_automatically("task.create"):
                raise PermissionError("Task creation is not permitted by the tool policy.")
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
            if not can_execute_automatically("memory.read"):
                raise PermissionError("Memory reading is not permitted by the tool policy.")
            rows = await db.scalars(select(Memory).where(Memory.user_id == user_id).order_by(Memory.created_at.desc()).limit(50))
            memories = list(rows)
            record("memory.list", "list", "completed", True)
            if not memories:
                return _localized(text, "لسه مفيش معلومات محفوظة.", "There are no saved memories yet.")
            heading = _localized(text, "المعلومات المحفوظة:", "Saved information:")
            return heading + "\n" + "\n".join(f"• #{item.id} [{item.category}] {item.content}" for item in memories)

        delete_match = re.match(r"^(?:please\s+)?(?:delete|remove|forget)\s+memory\s+#?\s*(\d+)|^(?:احذف|امسح|انسى|انسَ)\s+(?:الذاكرة|المعلومة|ذكرى)\s*#?\s*(\d+)", lowered)
        if delete_match:
            if not can_execute_with_explicit_intent("memory.delete", explicit_intent=True):
                raise PermissionError("Memory deletion is not permitted by the tool policy.")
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

        is_save = bool(re.match(r"^(?:please\s+)?(?:remember\s+that|remember:|save\s+memory|store\s+this)\b|^(?:افتكر\s+ان|احفظ\s+ان|خزن\s+ان|سجل\s+عندك)\b", text, re.IGNORECASE))
        if is_save:
            if not can_execute_automatically("memory.create"):
                raise PermissionError("Memory creation is not permitted by the tool policy.")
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

        if not can_execute_automatically("memory.read"):
            raise PermissionError("Memory reading is not permitted by the tool policy.")
        terms = [word for word in re.findall(r"[\w\u0600-\u06FF]+", text) if len(word) > 2]
        query = select(Memory).where(Memory.user_id == user_id).order_by(Memory.created_at.desc()).limit(50)
        rows = list(await db.scalars(query))
        record("memory.read", "search", "completed", True)
        matches = [item for item in rows if any(term.lower() in item.content.lower() for term in terms)]
        if not matches:
            return _localized(text, "ملقتش معلومة محفوظة مرتبطة بسؤالك. تقدر تحفظ معلومة بقول «افتكر إن ...».", "I could not find a saved memory related to your question. Say “remember that …” to save one.")
        heading = _localized(text, "لقيت المعلومات دي في الذاكرة:", "I found these matching memories:")
        return heading + "\n" + "\n".join(f"• #{item.id} [{item.category}] {item.content}" for item in matches[:10])

    return None


def should_persist_task_plan(message: str) -> bool:
    """Persist generated tasks only for affirmative, explicit user requests."""
    text = " ".join((message or "").lower().split())
    text = re.sub(r"[ًٌٍَُِّْٰ]", "", text)
    if not text:
        return False

    # A phrase match alone is not consent: reject negations and deliberative questions.
    negative_patterns = (
        r"\b(?:do not|don't|dont|never|should not|shouldn't|must not|mustn't|avoid|without|no need to|not to)\b.{0,80}\b(?:creat(?:e|ing)|add(?:ing)?|mak(?:e|ing)|sav(?:e|ing)|turn(?:ing)?|convert(?:ing)?)\b.{0,40}\b(?:tasks?|to-?dos?)\b",
        r"\b(?:should|could|would)\s+i\b.{0,50}\b(?:create|add|make|save)\b.{0,30}\b(?:tasks?|to-?dos?)\b",
        r"(?:متعملش|ماتعملش|ما تعملش|لا تعمل|لا تضف|متضيفش|ماتضيفش|مش عايزك?|مش محتاج|بدون).{0,60}(?:مهام|المهام|تاسك|تاسكات)",
        r"هل.{0,35}(?:اعمل|أعمل|اضيف|أضيف|اسجل|أسجل).{0,25}(?:مهام|المهام|تاسك|تاسكات)",
    )
    if any(re.search(pattern, text, re.IGNORECASE) for pattern in negative_patterns):
        return False

    explicit_patterns = (
        r"\bcreate\s+tasks?\b",
        r"\badd\s+tasks?\b",
        r"\bturn\s+(?:the\s+)?findings\s+into\s+tasks?\b",
        r"\bconvert\s+(?:the\s+)?findings\s+into\s+tasks?\b",
        r"\bsave\s+these\s+tasks?\b",
        r"\badd\s+them\s+to\s+my\s+tasks?\b",
        r"\bmake\s+tasks?\s+from\b",
        r"(?:حول|حوّل|حولوا|حوّلوا)\s+(?:النتائج|النتايج|ها)\s+(?:(?:إلى|الى)\s+|ل)?(?:المهام|مهام|تاسكات)",
        r"(?:سجل|ضيف|أضف|اضف|اعمل)\s+(?:لي\s+)?(?:المهام|مهام|تاسكات)",
    )
    return any(re.search(pattern, text, re.IGNORECASE) for pattern in explicit_patterns)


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

