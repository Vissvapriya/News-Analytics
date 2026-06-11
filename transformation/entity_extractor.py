"""
transformation/entity_extractor.py
------------------------------------
Named Entity Recognition using spaCy en_core_web_sm.

Extracts people, organizations, and locations from article text.
spaCy model is loaded once as a module-level singleton.
"""

from __future__ import annotations

import threading
from typing import Optional

import spacy
from spacy.language import Language

from logging_config import get_logger

log = get_logger(__name__)

# =============================================================================
# MODEL SINGLETON
# =============================================================================

_nlp: Optional[Language] = None
_nlp_lock = threading.Lock()
SPACY_MODEL = "en_core_web_sm"

# spaCy label → output key mapping
_LABEL_MAP: dict[str, str] = {
    "PERSON" : "people",
    "ORG"    : "organizations",
    "GPE"    : "locations",   # Geo-political entity (countries, cities, states)
    "LOC"    : "locations",   # Non-GPE locations (mountains, rivers)
    "FAC"    : "locations",   # Facilities
    "NORP"   : "organizations",  # Nationalities, political groups
}


def _get_nlp() -> Language:
    """Return the singleton spaCy model, loading it on first call."""
    global _nlp
    if _nlp is not None:
        return _nlp
    with _nlp_lock:
        if _nlp is not None:
            return _nlp
        log.info("Loading spaCy model: %s", SPACY_MODEL)
        try:
            _nlp = spacy.load(SPACY_MODEL, disable=["parser", "lemmatizer"])
            log.info("spaCy model loaded successfully.")
        except OSError as exc:
            log.error("spaCy model '%s' not found. Run: python -m spacy download %s",
                      SPACY_MODEL, SPACY_MODEL)
            raise RuntimeError(f"spaCy model not found: {exc}") from exc
    return _nlp


# =============================================================================
# PUBLIC API
# =============================================================================

def extract_entities(text: str) -> dict[str, list[str]]:
    """
    Extract named entities from text using spaCy NER.

    Parameters
    ----------
    text : Article text (title + description + content)

    Returns
    -------
    dict with keys:
        entities      : all unique named entities (any type)
        people        : PERSON entities
        organizations : ORG + NORP entities
        locations     : GPE + LOC + FAC entities
    """
    result: dict[str, list[str]] = {
        "entities"      : [],
        "people"        : [],
        "organizations" : [],
        "locations"     : [],
    }

    if not text or not isinstance(text, str):
        return result

    try:
        nlp = _get_nlp()
        # Truncate to spaCy's default max length to avoid memory issues
        doc = nlp(text[:100_000])

        seen: set[str] = set()

        for ent in doc.ents:
            label     = ent.label_
            ent_text  = ent.text.strip()

            # Skip empty, single-char, or already-seen entities
            if not ent_text or len(ent_text) < 2 or ent_text.lower() in seen:
                continue

            seen.add(ent_text.lower())
            result["entities"].append(ent_text)

            target_key = _LABEL_MAP.get(label)
            if target_key:
                result[target_key].append(ent_text)

        # Deduplicate preserving order (seen set already did this)
        # but remove any cross-list dupes inside each category
        for key in ("people", "organizations", "locations"):
            result[key] = list(dict.fromkeys(result[key]))
        result["entities"] = list(dict.fromkeys(result["entities"]))

    except Exception as exc:
        log.warning("Entity extraction failed: %s", exc)

    return result
