from lingua import Language, LanguageDetectorBuilder
_LANGS = [Language.ENGLISH, Language.SPANISH, Language.FRENCH, Language.GERMAN,
          Language.PORTUGUESE, Language.ITALIAN, Language.DUTCH, Language.RUSSIAN,
          Language.JAPANESE, Language.KOREAN, Language.CHINESE]
_DETECTOR = LanguageDetectorBuilder.from_languages(*_LANGS).build()
_ISO = {Language.ENGLISH:"en", Language.SPANISH:"es", Language.FRENCH:"fr",
        Language.GERMAN:"de", Language.PORTUGUESE:"pt", Language.ITALIAN:"it",
        Language.DUTCH:"nl", Language.RUSSIAN:"ru", Language.JAPANESE:"ja",
        Language.KOREAN:"ko", Language.CHINESE:"zh"}
def detect_lang(text: str) -> str:
    if not text or not text.strip(): return ""
    lang = _DETECTOR.detect_language_of(text)
    return _ISO.get(lang, "")
