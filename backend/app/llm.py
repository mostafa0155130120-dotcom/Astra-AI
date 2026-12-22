import asyncio
import logging

from app.core.config import settings

logger = logging.getLogger(__name__)

LLM_TIMEOUT_SECONDS = 45


def _missing_key_message(target_language: str) -> str:
    if target_language == "Arabic":
        return (
            "تطبيق Astra AI يعمل حالياً، لكن مفتاح مزوّد الذكاء الاصطناعي غير مضبوط. "
            "أضف GOOGLE_API_KEY في إعدادات الخادم لتفعيل الردود الذكية. "
            "يمكنك الاستمرار في استخدام إدارة المهام والذاكرة ورفع الملفات."
        )
    return (
        "Astra AI is running, but no LLM provider key is configured. "
        "Add GOOGLE_API_KEY to enable AI responses. "
        "You can still manage tasks, save memories, and upload documents."
    )


def _friendly_llm_error(exc: Exception, target_language: str) -> str:
    text = str(exc).lower()
    if isinstance(exc, asyncio.TimeoutError) or "timeout" in text or "timed out" in text:
        return (
            "استغرق نموذج الذكاء الاصطناعي وقتاً أطول من المتوقع للرد. حاول مرة أخرى أو اختصر الطلب."
            if target_language == "Arabic"
            else "The AI model took too long to respond. Please try again or shorten your request."
        )
    if "429" in text or "quota" in text or "rate limit" in text or "resource_exhausted" in text:
        return (
            "تم بلوغ حد الاستخدام المؤقت لمزوّد الذكاء الاصطناعي. انتظر لحظة ثم أعد المحاولة."
            if target_language == "Arabic"
            else "The AI provider rate limit or quota was reached temporarily. Please wait a moment and try again."
        )
    if "401" in text or "403" in text or "api key" in text or "unauthenticated" in text or "permission" in text:
        return (
            "تعذّر التحقق من مفتاح GOOGLE_API_KEY. تحقق من صحة المفتاح وصلاحياته على الخادم."
            if target_language == "Arabic"
            else "Could not authenticate with the AI provider. Please verify GOOGLE_API_KEY on the server."
        )
    return (
        "حدث خطأ مؤقت أثناء توليد الرد من نموذج الذكاء الاصطناعي. حاول مرة أخرى بعد لحظة."
        if target_language == "Arabic"
        else "A temporary error occurred while generating the AI response. Please try again shortly."
    )


async def generate_text_with_meta(prompt: str, target_language: str = "English") -> dict:
    """Invoke Gemini safely with a bounded timeout and actionable, localized error messages."""
    if not settings.google_api_key:
        return {
            "text": _missing_key_message(target_language),
            "ok": False,
            "warning": "GOOGLE_API_KEY is not configured on the backend.",
        }
    try:
        from langchain_google_genai import ChatGoogleGenerativeAI

        model = ChatGoogleGenerativeAI(
            model=settings.gemini_model,
            google_api_key=settings.google_api_key,
            temperature=0.2,
        )
        response = await asyncio.wait_for(model.ainvoke(prompt), timeout=LLM_TIMEOUT_SECONDS)
        content = response.content
        if isinstance(content, list):
            parts = []
            for block in content:
                if isinstance(block, dict) and block.get("text"):
                    parts.append(str(block["text"]))
                elif isinstance(block, str):
                    parts.append(block)
            text = "\n".join(parts).strip()
        else:
            text = str(content).strip()
        if not text:
            return {
                "text": (
                    "لم يرجع النموذج نصاً للرد. حاول إعادة صياغة سؤالك."
                    if target_language == "Arabic"
                    else "The AI model returned an empty response. Please try rephrasing your question."
                ),
                "ok": False,
                "warning": "Empty response from LLM provider.",
            }
        return {"text": text, "ok": True, "warning": None}
    except Exception as exc:
        logger.warning("LLM invocation failed: %s", type(exc).__name__)
        return {
            "text": _friendly_llm_error(exc, target_language),
            "ok": False,
            "warning": "The AI provider could not complete this request.",
        }


async def generate_text(prompt: str) -> str:
    result = await generate_text_with_meta(prompt)
    return result["text"]
