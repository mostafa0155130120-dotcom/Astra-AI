from app.agents.language import detect_response_style
from app.agents.tool_registry import can_execute_automatically, get_tool_policy
import re
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import Task, Memory
from app.agents import commands as cmd


def _uses_arabic(message: str) -> bool:
    """Use Arabic only when the user's current request is primarily Arabic."""
    letters = [ch for ch in message if ch.isalpha()]
    if not letters:
        return False
    arabic = sum("\u0600" <= ch <= "\u06FF" for ch in letters)
    return arabic / len(letters) >= 0.25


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
        delete_match = re.match(r"^\s*(?:delete|remove)\s+task\s+#?(\d+)\s*$", text, re.IGNORECASE)
        delete_without_id = re.match(r"^\s*(?:delete|remove)\s+task\s*$", text, re.IGNORECASE)
        if delete_without_id:
            record("task.delete", "delete", "needs_input", True)
            return _localized(text, "اكتب رقم المهمة اللي عايز تحذفها.", "Please provide the task ID to delete.")
        if delete_match:
            policy = get_tool_policy("task.delete")
            if not policy or not policy.enabled or policy.requires_approval:
                raise PermissionError("Task deletion is not permitted by the tool policy.")
            task_id = int(delete_match.group(1))
            task = await db.scalar(select(Task).where(Task.id == task_id, Task.user_id == user_id))
            if task is None:
                record("task.delete", "delete", "not_found", True)
                return _localized(text, f"مش لاقي مهمة بالرقم #{task_id} في مساحة العمل دي.", f"I could not find task #{task_id} in this workspace.")
            await db.delete(task)
            await db.flush()
            record("task.delete", "delete", "completed", True)
            return _localized(text, f"تم حذف المهمة #{task_id}.", f"Task #{task_id} was deleted.")
        if cmd.TASK_LIST.search(text):
            rows = await db.scalars(select(Task).where(Task.user_id == user_id).order_by(Task.created_at.desc()).limit(30))
            tasks = list(rows)
            if not tasks:
                return _localized(text, "مفيش مهام مطابقة لطلبك.", "There are no tasks matching that request.")
            heading = _localized(text, "مهامك:", "Your tasks:")
            return heading + "\n" + "\n".join(
                f"{'✓' if task.status == 'completed' else '○'} #{task.id} — {task.description} (priority {task.priority}/5)"
                for task in tasks
            )

        complete = cmd.TASK_COMPLETE.search(text)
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

        created = cmd.TASK_CREATE.search(text) or re.match(r"^\s*(?:add|create)\s+task\b", text, re.IGNORECASE)
        if created:
            description = text[created.end():].strip(" \t\n:：-—،,.")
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
            return _localized(text, f"اتضافت المهمة بنجاح. رقمها #{task.id}: {task.description}", f"Task created. ID #{task.id}: {task.description}")
        return None

    if agent == "memory":
        delete_match = re.match(r"^\s*(?:delete|remove|forget)\s+memory\s+#?(\d+)\s*$", text, re.IGNORECASE)
        delete_without_id = re.match(r"^\s*(?:delete|remove|forget)\s+memory\s*$", text, re.IGNORECASE)
        if delete_without_id:
            record("memory.delete", "delete", "needs_input", True)
            return _localized(text, "اكتب رقم المعلومة اللي عايز تحذفها.", "Please provide the memory ID to delete.")
        if delete_match:
            policy = get_tool_policy("memory.delete")
            if not policy or not policy.enabled or policy.requires_approval:
                raise PermissionError("Memory deletion is not permitted by the tool policy.")
            memory_id = int(delete_match.group(1))
            memory = await db.scalar(select(Memory).where(Memory.id == memory_id, Memory.user_id == user_id))
            if memory is None:
                record("memory.delete", "delete", "not_found", True)
                return _localized(text, f"مش لاقي معلومة محفوظة بالرقم #{memory_id}.", f"I could not find memory #{memory_id} in this workspace.")
            await db.delete(memory)
            await db.flush()
            record("memory.delete", "delete", "completed", True)
            return _localized(text, f"تم حذف المعلومة #{memory_id}.", f"Memory #{memory_id} was deleted from this workspace.")
        if cmd.MEMORY_LIST.search(text):
            rows = await db.scalars(select(Memory).where(Memory.user_id == user_id).order_by(Memory.created_at.desc()).limit(30))
            memories = list(rows)
            record("memory.list", "list", "completed", True)
            if not memories:
                return _localized(text, "لسه مفيش معلومات محفوظة.", "There are no saved memories yet.")
            heading = _localized(text, "المعلومات المحفوظة:", "Saved information:")
            return heading + "\n" + "\n".join(f"• #{item.id} [{item.category}] {item.content}" for item in memories)

        saved = cmd.MEMORY_SAVE.search(text)
        if saved:
            content = text[saved.end():].strip(" \t\n:：-—،,.")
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
    """Persist action items when the user asks for a plan or clearly requests reminders/tasks."""
    text = " ".join((message or "").lower().split())
    text = re.sub(r"[ًٌٍَُِّْٰ]", "", text)
    if not text:
        return False

    negative_patterns = (
        r"\b(?:do not|don't|dont|never|should not|shouldn't|must not|mustn't|avoid|without|no need to|not to)\b.{0,80}\b(?:creat(?:e|ing)|add(?:ing)?|mak(?:e|ing)|sav(?:e|ing)|turn(?:ing)?|convert(?:ing)?)\b.{0,40}\b(?:tasks?|to-?dos?)\b",
        r"\b(?:should|could|would)\s+i\b.{0,50}\b(?:create|add|make|save)\b.{0,30}\b(?:tasks?|to-?dos?)\b",
        r"(?:متعملش|ماتعملش|ما تعملش|لا تعمل|لا تضف|متضيفش|ماتضيفش|مش عايزك?|مش محتاج|بدون).{0,60}(?:مهام|المهام|تاسك|تاسكات)",
        r"هل.{0,35}(?:اعمل|أعمل|اضيف|أضيف|اسجل|أسجل).{0,25}(?:مهام|المهام|تاسك|تاسكات)",
    )
    if any(re.search(pattern, text, re.IGNORECASE) for pattern in negative_patterns):
        return False

    explicit_patterns = (
        r"\b(?:create|add|make|save)\s+tasks?\b",
        r"\b(?:remind me to|don't let me forget to|i need to remember to|todo\s*:)",
        r"\b(?:make(?:\s+me)?|prepare|give me)\s+(?:a\s+)?(?:study\s+|project\s+|work\s+|weekly\s+|daily\s+)?plan\b|\bcreate\s+(?:a\s+)?(?:study|project|weekly|daily)\s+plan\b|\bplan\s+(?:my|our|the)\s+(?:study|week|day|project|work|schedule)\b",
        r"\b(?:turn|convert)\s+(?:the\s+)?(?:findings|results|this)\s+into\s+(?:actionable\s+)?(?:tasks?|steps)\b",
        r"\b(?:make|create)\s+(?:a\s+)?to-?do\s+list\b",
        r"(?:حول|حوّل|حولوا|حوّلوا)\s+(?:النتائج|النتايج|ها|ده|دا)\s+(?:(?:إلى|الى)\s+|ل)?(?:المهام|مهام|تاسكات)",
        r"(?:سجل|ضيف|أضف|اضف|اعمل)\s+(?:لي\s+)?(?:المهام|مهام|تاسكات)",
        r"(?:فكرني|فكّرني|ذكرني|ذكّرني)",
        r"(?:اعمل|اعملي|جهز|جهزلي|حطلي|اكتبلي)\s+(?:لي\s+)?(?:خطة|جدول مهام)",
    )
    return any(re.search(pattern, text, re.IGNORECASE) for pattern in explicit_patterns)


def extract_task_items(text: str, limit: int = 10) -> list[str]:
    """Extract only explicitly numbered or bulleted action items from a specialist plan."""
    items = []
    seen = set()
    for line in (text or "").splitlines():
        candidate = line.strip()
        marker = re.match(r"^(?:(?:\d{1,2}[.)])|[-*•])\s+", candidate)
        if marker:
            candidate = candidate[marker.end():].strip()
        else:
            task_marker = re.match(r"^task\s+\d+\s*[:.)-]\s*", candidate, flags=re.IGNORECASE)
            if not task_marker:
                continue
            candidate = candidate[task_marker.end():].strip()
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
