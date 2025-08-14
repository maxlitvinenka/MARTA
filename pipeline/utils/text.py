import re
_WHITESPACE = re.compile(r"\s+")
def normalize_text(s: str) -> str:
    if not s:
        return ""
    s = s.strip().lower()
    s = _WHITESPACE.sub(" ", s)
    return s
