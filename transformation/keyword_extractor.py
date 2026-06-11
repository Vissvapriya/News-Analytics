"""
transformation/keyword_extractor.py
-------------------------------------
Keyword extraction using spaCy POS tagging.

Keeps NOUN, PROPN, ADJ tokens.
Removes stopwords, punctuation, numbers, and short tokens.
Returns top-N unique lowercase keywords.

Reuses the same spaCy singleton from entity_extractor to avoid
loading the model twice.
"""

from __future__ import annotations

from typing import Optional
from collections import Counter

from transformation.entity_extractor import _get_nlp
from logging_config import get_logger

log = get_logger(__name__)

# =============================================================================
# CONFIGURATION
# =============================================================================

_KEEP_POS: set[str]     = {"NOUN", "PROPN", "ADJ"}
_MIN_TOKEN_LEN: int     = 3
_TOP_N_KEYWORDS: int    = 10

# Extra noise words not caught by spaCy stopwords
_CUSTOM_STOPWORDS: set[str] = {
    "said", "says", "told", "also", "like", "new", "one", "two",
    "three", "year", "years", "time", "day", "days", "india", "indian",
    "percent", "people", "country", "government", "minister", "state",
    "news", "report", "sources", "officials", "according", "monday",
    "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday",
    "january", "february", "march", "april", "may", "june", "july",
    "august", "september", "october", "november", "december",
}


# =============================================================================
# PUBLIC API
# =============================================================================

def extract_keywords(text: str, top_n: int = _TOP_N_KEYWORDS) -> list[str]:
    """
    Extract top-N keywords from text using spaCy POS tagging.

    Parameters
    ----------
    text  : Article text
    top_n : Maximum number of keywords to return

    Returns
    -------
    List of unique lowercase keyword strings, ordered by frequency.
    """
    if not text or not isinstance(text, str):
        return []

    try:
        nlp = _get_nlp()
        doc = nlp(text[:50_000])   # limit for performance

        token_counts: Counter = Counter()

        for token in doc:
            # Skip if wrong POS, too short, punctuation, digit, space
            if token.pos_ not in _KEEP_POS:
                continue
            if token.is_stop or token.is_punct or token.is_digit or token.is_space:
                continue

            word = token.lemma_.lower().strip()

            if len(word) < _MIN_TOKEN_LEN:
                continue
            if word in _CUSTOM_STOPWORDS:
                continue
            if not word.isalpha():   # skip tokens with numbers/symbols
                continue

            token_counts[word] += 1

        # Return top-N by frequency
        keywords = [word for word, _ in token_counts.most_common(top_n)]
        return keywords

    except Exception as exc:
        log.warning("Keyword extraction failed: %s", exc)
        return []
