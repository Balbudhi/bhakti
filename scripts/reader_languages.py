"""Shared labels and line codes for readers, private handoffs and dictionary queries.

Resolving a language identifies a search route, never a register or an attested sense.
"""
from __future__ import annotations

import unicodedata

CODES = {
    "Hindi": "hi", "Marathi": "mr", "Punjabi": "pa", "Braj": "bra", "Kannada": "kn",
    "Sanskrit": "sa", "Telugu": "te", "Tamil": "ta", "Odia": "or", "Gujarati": "gu",
    "Awadhi": "awa", "Bengali": "bn", "Rajasthani": "raj", "Urdu": "ur", "Maithili": "mai",
    "Pāli": "pi", "Prakrit": "pra", "Dogri": "doi", "Malvi": "mup", "English": "en",
    "Malayalam": "ml", "Marwari": "mwr", "Sahaskritī": "inc-x-sahaskri",
    "Braj Bhasha": "bra", "Hindustani": "hi",
    "Haryanvi": "bgc", "Bhojpuri": "bho", "Hindavi": "hi", "Persian": "fa",
}

# Hindavi requires an explicit historical identification. A bare hi still means Hindi.
LABELS = {code: name for name, code in CODES.items()}
LABELS["hi"] = "Hindi"
LABELS["bra"] = "Braj"

# Lookup aliases are not new display labels. Preserve supplied names in the reader.
ALIASES = {
    **{name.casefold(): code for name, code in CODES.items()},
    "classical hindi": "hi", "avadhi": "awa", "bangla": "bn", "panjabi": "pa",
    "oriya": "or", "pali": "pi", "sahaskriti": "inc-x-sahaskri",
    "hin": "hi", "mar": "mr", "san": "sa", "pan": "pa", "kan": "kn",
    "tam": "ta", "tel": "te", "ori": "or", "ben": "bn", "mal": "ml",
    "fas": "fa", "per": "fa", "urd": "ur",
}


def language(value: object) -> str | None:
    """Resolve a known language name or code. A script isn't a language."""
    if not isinstance(value, str):
        return None
    key = unicodedata.normalize("NFC", value.strip()).casefold()
    return key if key in LABELS else ALIASES.get(key)


def line_language(line: dict, languages: list) -> str:
    """Only an absent or blank line code may inherit an unambiguous song language."""
    explicit = line.get("sourceLanguage")
    if explicit is not None and (not isinstance(explicit, str) or explicit.strip()):
        return language(explicit) or ""
    if not isinstance(languages, list):
        return ""
    codes = {language(item) for item in languages}
    return codes.pop() if len(codes) == 1 and None not in codes else ""
