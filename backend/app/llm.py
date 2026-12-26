"""Provider gateway. Local Ollama is optional. No automatic provider switching."""

import asyncio
from contextvars import ContextVar
import httpx
import json
from app.core.config import settings

on_delta = ContextVar("on_delta", default=None)


class ModelUnavailable(Exception):
    pass


async def _tokens(prompt: str):
    if settings.local_model:
        async with httpx.AsyncClient(timeout=90, trust_env=False) as client:
            async with client.stream(
                "POST",
                "http://127.0.0.1:11434/api/generate",
                json={"model": settings.local_model, "prompt": prompt, "stream": True},
            ) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if line:
                        item = json.loads(line)
                        if item.get("error"):
                            raise ModelUnavailable()
                        yield item.get("response", "")
        return
    if not settings.allow_remote_ai or not settings.google_api_key:
        raise ModelUnavailable()
    from langchain_google_genai import ChatGoogleGenerativeAI

    model = ChatGoogleGenerativeAI(
        model=settings.gemini_model,
        google_api_key=settings.google_api_key,
        temperature=0.2,
        max_retries=1,
    )
    async for chunk in model.astream(prompt):
        content = chunk.content
        if isinstance(content, list):
            content = "".join(
                b if isinstance(b, str) else b.get("text", "") for b in content
            )
        if content:
            yield str(content)


async def generate_text(prompt: str) -> str:
    result = []
    try:
        async with asyncio.timeout(90):
            async for token in _tokens(prompt):
                result.append(token)
                if on_delta.get():
                    await on_delta.get()(token)
    except (httpx.HTTPError, TimeoutError) as exc:
        raise ModelUnavailable() from exc
    answer = "".join(result).strip()
    if not answer:
        raise ModelUnavailable()
    return answer
