import os, json, re
from typing import List, Dict
from openai import OpenAI

def _load_prompt():
    here = os.path.dirname(__file__)
    path = os.path.abspath(os.path.join(here, "..", "prompts", "refine_ao_v1.txt"))
    with open(path, "r", encoding="utf-8") as f:
        return f.read()

def _validate_structured(data: dict) -> list[str]:
    errs = []
    if not isinstance(data, dict):
        return ["not a JSON object"]

    quick = data.get("quick_summary", "")
    facts = data.get("facts", [])
    args  = data.get("arguments", [])
    ops   = data.get("opinions", [])

    if not isinstance(quick, str) or not quick.strip():
        errs.append("quick_summary missing/empty")
    if not isinstance(facts, list) or not facts:
        errs.append("facts missing/empty")

    # Fact labels must be A.. sequential
    expected_facts = [chr(ord('A') + i) for i in range(len(facts))]
    fact_labels = [f.get("label") for f in facts]
    if fact_labels != expected_facts:
        errs.append("fact labels not sequential")

    # Arguments labels must continue after last fact
    if args:
        start = ord('A') + len(facts)
        expected_args = [chr(start + i) for i in range(len(args))]
        arg_labels = [a.get("label") for a in args]
        if arg_labels != expected_args:
            errs.append("argument labels not continuous after facts")
        for a in args:
            if not a.get("supports"):
                errs.append("argument missing supports")
            # Encourage non-tautological phrasing
            claim = (a.get("claim") or "").lower()
            if claim and re.fullmatch(r".{0,12}", claim):
                errs.append("argument too short")
    # Opinions must start with Opinion: and cite >=2 facts
    for o in (ops or []):
        stmt = o.get("statement","")
        if not (isinstance(stmt, str) and stmt.startswith("Opinion:")):
            errs.append("opinion must start with 'Opinion:'")
        grounds = o.get("grounded_on", [])
        if not (isinstance(grounds, list) and len(grounds) >= 2):
            errs.append("opinion must cite >=2 fact labels")
    return errs

def refine_ao(topic: str, subtopic: str, items_json: List[Dict], data: dict,
              model: str = "gpt-4o-mini", temperature: float = 0.0) -> dict:
    """
    Refine ONLY arguments/opinions; do not alter facts or quick_summary.
    Returns refined JSON (or original if model/errors).
    """
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        return data
    client = OpenAI(api_key=api_key)

    prompt = _load_prompt()
    sys = "You are a precise editor. Output strictly valid JSON."
    user = (
        f"TOPIC: {topic}\nSUBTOPIC: {subtopic}\n"
        f"ITEMS (1-based):\n{json.dumps(items_json, ensure_ascii=False)}\n\n"
        f"CURRENT_JSON:\n{json.dumps(data, ensure_ascii=False)}\n\n"
        f"INSTRUCTIONS:\n{prompt}"
    )

    try:
        resp = client.chat.completions.create(
            model=model,
            temperature=temperature,
            response_format={"type":"json_object"},
            messages=[{"role":"system","content":sys},{"role":"user","content":user}],
        )
        refined = json.loads(resp.choices[0].message.content)
    except Exception:
        return data

    # Validate and enforce "facts" immutability
    errs = _validate_structured(refined)
    if errs:
        return data

    # Keep the original evidence and summary unchanged.
    refined["facts"] = data.get("facts", [])
    refined["quick_summary"] = data.get("quick_summary", "")
    return refined
