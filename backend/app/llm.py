from app.core.config import settings

async def generate_text(prompt: str) -> str:
    if not settings.google_api_key:
        return "Astra AI is running, but no LLM provider key is configured. Add GOOGLE_API_KEY to enable AI responses."
    from langchain_google_genai import ChatGoogleGenerativeAI
    model = ChatGoogleGenerativeAI(model=settings.gemini_model, google_api_key=settings.google_api_key, temperature=0.2)
    response = await model.ainvoke(prompt)
    content = response.content
    if isinstance(content, list):
        content = "".join(b if isinstance(b, str) else b.get("text", "") for b in content)
    return str(content)
