import httpx
from app.core.config import settings


class LLMConfigurationError(RuntimeError):
    """Raised when the selected inference provider is not configured or reachable."""

async def generate_text(prompt: str) -> str:
    provider = settings.llm_provider.strip().lower()
    if provider in {"ollama", "local"}:
        endpoint = settings.ollama_base_url.rstrip("/") + "/api/chat"
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(180.0, connect=5.0)) as client:
                response = await client.post(
                    endpoint,
                    json={
                        "model": settings.ollama_model,
                        "messages": [{"role": "user", "content": prompt}],
                        "stream": False,
                        "think": False,
                        "options": {"temperature": 0.2, "num_predict": 512},
                    },
                )
                response.raise_for_status()
        except httpx.ConnectError as error:
            raise LLMConfigurationError(
                f"Local Ollama is not reachable at {settings.ollama_base_url}. Start Ollama and load {settings.ollama_model}."
            ) from error
        except httpx.HTTPStatusError as error:
            raise LLMConfigurationError(
                f"Ollama returned HTTP {error.response.status_code}. Check that model {settings.ollama_model} is installed."
            ) from error
        data = response.json()
        content = data.get("message", {}).get("content", "")
        if not isinstance(content, str) or not content.strip():
            raise LLMConfigurationError("Ollama returned an empty response.")
        return content.strip()

    if provider != "gemini":
        raise LLMConfigurationError(f"Unsupported LLM_PROVIDER: {provider}")
    if not settings.google_api_key:
        raise LLMConfigurationError(
            "No AI model is configured. Set LLM_PROVIDER=ollama for local inference, or configure GOOGLE_API_KEY for Gemini."
        )
    from langchain_google_genai import ChatGoogleGenerativeAI
    model = ChatGoogleGenerativeAI(model=settings.gemini_model, google_api_key=settings.google_api_key, temperature=0.2)
    response = await model.ainvoke(prompt)
    return str(response.content)

