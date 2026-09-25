import os
from typing import Tuple
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY","").strip()
ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-6").strip()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY","").strip()

def translate_to_en(title: str, snippet: str) -> Tuple[str,str]:
    text = (title or "").strip() + "\n\n" + (snippet or "").strip()
    if not text.strip():
        return title, snippet
    prompt = ("Translate the following into accurate, natural English. "
              "Preserve factual meaning; no embellishment. Return only the translation.\n\n"+text)

    if ANTHROPIC_API_KEY:
        try:
            from anthropic import Anthropic
            client = Anthropic(api_key=ANTHROPIC_API_KEY)
            resp = client.messages.create(model=ANTHROPIC_MODEL,
                                          max_tokens=800,
                                          messages=[{"role":"user","content":prompt}])
            out = resp.content[0].text.strip()
            parts = [p.strip() for p in out.split("\n\n", 1)]
            return (parts[0], parts[1]) if len(parts)==2 else (out, "")
        except Exception:
            pass

    if OPENAI_API_KEY:
        from openai import OpenAI
        client = OpenAI(api_key=OPENAI_API_KEY)
        r = client.chat.completions.create(model="gpt-4o-mini",
                                           temperature=0,
                                           messages=[{"role":"user","content":prompt}])
        out = r.choices[0].message.content.strip()
        parts = [p.strip() for p in out.split("\n\n", 1)]
        return (parts[0], parts[1]) if len(parts)==2 else (out, "")
    return title, snippet
