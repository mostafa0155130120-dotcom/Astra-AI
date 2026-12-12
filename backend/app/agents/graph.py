from langgraph.graph import END, START, StateGraph
from app.agents.state import AstraState
from app.llm import generate_text

AGENTS = ["research", "coding", "rag", "task", "memory", "email", "data_analyst", "browser"]

def route(state: AstraState) -> str:
    text = state.get("message", "").lower()
    if any(k in text for k in ["python", "code", "debug", "error", "program"]): return "coding"
    if any(k in text for k in ["email", "gmail", "send mail"]): return "email"
    if any(k in text for k in ["pdf", "document", "knowledge base", "file"]): return "rag"
    if any(k in text for k in ["analyze", "csv", "dataset", "excel", "data"]): return "data_analyst"
    if any(k in text for k in ["remember", "memory", "recall"]): return "memory"
    if any(k in text for k in ["search web", "browse", "website", "latest"]): return "browser"
    if any(k in text for k in ["task", "remind", "todo", "plan"]): return "task"
    return "research"

async def agent_node(state: AstraState) -> AstraState:
    agent = state.get("agent", "research")
    prompt = f"You are Astra AI's {agent} assistant. Help the user clearly and safely.\n\nUser request: {state.get('message','')}"
    response = await generate_text(prompt)
    return {"response": response}

def build_graph():
    builder = StateGraph(AstraState)
    builder.add_node("supervisor", lambda state: {"agent": route(state)})
    for agent in AGENTS:
        builder.add_node(agent, agent_node)
        builder.add_edge(agent, END)
    builder.add_edge(START, "supervisor")
    builder.add_conditional_edges("supervisor", lambda state: state["agent"], {a:a for a in AGENTS})
    return builder.compile()

graph = build_graph()
