import re

_FRANCO_MARKERS = {
 "ana","enta","enti","ehna","e7na","howa","heya","homma","ezay","ezzay","eih","eh",
 "aywa","la2","la2a","tamam","tmam","mesh","msh","3ayez","3aiza","3aiz","3amel","keda","kda",
 "3shan","3ashan","3andi","3andak","momken","mumkin","ya3ni","y3ni","bardo",
 "tab","tayeb","yalla","kwayes","helw","7elw","da","di","dol","elly","elli",
 "fe","fi","ma3","3ala","3arif","3aref","3arfa","3ayza","5alas","khalas",
 "m3aya","m3ak","leh","leeh","meen","emta","fen","fein","gamed","gamda","sah","bas"
}
_TOKEN_RE = re.compile(r"[A-Za-z0-9']+")
_FRANCO_DIGIT_RE = re.compile(r"(?<![A-Za-z])[2356789](?=[A-Za-z])|[A-Za-z][2356789](?=[A-Za-z])")


def _classify_explicit(text: str) -> str | None:
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return None
    arabic = sum("\u0600" <= c <= "\u06FF" for c in letters)
    latin = sum("a" <= c.lower() <= "z" for c in letters)
    if arabic / len(letters) >= 0.20:
        return "Arabic (use Arabic script; preserve Egyptian colloquial tone when present)"
    tokens = [t.lower() for t in _TOKEN_RE.findall(text)]
    if len(tokens) == 1 and tokens[0] in {"ok", "okay", "yes", "no", "yep", "nope"}:
        return None
    markers = sum(t in _FRANCO_MARKERS for t in tokens)
    if latin and (bool(_FRANCO_DIGIT_RE.search(text)) or markers >= 2 or (markers >= 1 and len(tokens) <= 5)):
        return "Franco-Arabic (Egyptian Arabic written in Latin characters and Arabizi digits)"
    return "English" if latin else None


def detect_response_style(message: str, history: list[dict] | None = None) -> str:
    """Detect language and script; inherit the last clear user style for ambiguous follow-ups."""
    current = _classify_explicit(message or "")
    if current:
        return current
    for item in reversed((history or [])[-12:]):
        if str(item.get("role", "")).lower() == "user":
            previous = _classify_explicit(str(item.get("content", "")))
            if previous:
                return previous
    return "English"


def response_language(message: str, history: list[dict] | None = None) -> str:
    return detect_response_style(message, history)
