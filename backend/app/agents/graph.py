from langgraph.graph import END, START, StateGraph
from app.agents.state import AstraState
from app.llm import generate_text

AGENTS = ["research", "coding", "rag", "task", "memory", "email", "data_analyst", "browser"]

def route(state: AstraState | str) -> str:
    raw_message = state if isinstance(state, str) else state.get("message", "")
    text = raw_message.lower()
    if "http://" in text or "https://" in text: return "browser"
    if any(k in text for k in ["research", "search web", "search", "latest", "current", "news", "ابحث", "دور على", "اخر اخبار", "آخر أخبار", "مصادر", "بحث عن"]): return "research"
    if any(k in text for k in ["browse", "website", "تصفح", "افتح الموقع", "اقرأ الرابط"]): return "browser"
    if any(k in text for k in ["python", "code", "debug", "error", "program", "كود", "برمجة", "خطأ", "ديباج"]): return "coding"
    if any(k in text for k in ["email", "gmail", "send mail", "ايميل", "إيميل", "بريد"]): return "email"
    if any(k in text for k in ["analyze", "csv", "dataset", "excel", "data", "حلل", "تحليل", "بيانات", "داتا", "جدول"]): return "data_analyst"
    if any(k in text for k in ["pdf", "document", "knowledge base", "file", "مستند", "ملف", "وثيقة"]): return "rag"
    if any(k in text for k in ["remember", "memory", "recall", "افتكر", "احفظ", "ذاكرة", "فاكر"]): return "memory"
    if any(k in text for k in ["task", "remind", "todo", "plan", "مهمة", "مهامي", "تاسك", "ذكرني"]): return "task"
    return "research"

def response_language(message: str) -> str:
    letters = [ch for ch in message if ch.isalpha()]
    if not letters:
        return "English"
    arabic = sum("\u0600" <= ch <= "\u06FF" for ch in letters)
    return "Arabic" if arabic / len(letters) >= 0.25 else "English"


async def agent_node(state: AstraState) -> AstraState:
    agent = state.get("agent", "research")
    target_language = response_language(state.get("message", ""))
    instructions = {
        "research": "You are Astra AI's general-purpose assistant. Answer questions, explain concepts, brainstorm, and help with everyday tasks using your knowledge. Do not claim to have performed live web research or verified current information unless real search results are explicitly supplied.",
        "coding": "Act as a programming assistant. Explain, write, and debug code with practical steps.",
        "rag": "Help with document and knowledge-base questions. Do not claim to have read files that were not provided.",
        "task": "Help break goals into actionable tasks and realistic plans. Do not claim to create reminders or tasks unless a tool confirms it.",
        "memory": "Help the user organize and recall information available in this conversation. Do not claim persistent memory unless stored data is supplied.",
        "email": "Help draft, explain, and improve emails. Do not claim to send email without an email-sending tool.",
        "data_analyst": "Act as a careful data analyst. Use deterministic statistics supplied by the application as the source of truth. Explain the method, distinguish computed facts from interpretation, cite the uploaded filename, and state when the available data is insufficient. Never invent calculations or claim to execute arbitrary code.",
        "browser": "Help with questions about websites and links using information provided in the conversation. Do not claim to have opened a URL, browsed the web, or checked live information. Ask the user to paste page content when it is needed."
    }
    prompt = (
        f"You are Astra AI's {agent} specialist. {instructions.get(agent, instructions['research'])}\n"
        f"The required response language is {target_language}, based on the user's latest message. Write the entire answer only in {target_language}. Do not answer in Arabic when the required language is English. Do not switch languages because of previous conversation context, interface language, or the agent's default. "
        "Format the answer cleanly with short paragraphs and readable numbered lists. "
        "Do not reverse text direction or insert unnecessary escape characters. "
        f"\n\nUser request:\n{state.get('message','')}"
    )
    response = await generate_text(prompt)
    return {"response": response, "agent": agent}

def build_graph():
    builder = StateGraph(AstraState)
    builder.add_node("supervisor", lambda state: {"agent": state.get("selected_agent") if state.get("selected_agent") in AGENTS else route(state)})
    for agent in AGENTS:
        builder.add_node(agent, agent_node)
        builder.add_edge(agent, END)
    builder.add_edge(START, "supervisor")
    builder.add_conditional_edges("supervisor", lambda state: state["agent"], {a:a for a in AGENTS})
    return builder.compile()

graph = build_graph()
