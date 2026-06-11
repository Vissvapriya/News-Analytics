"""
transformation/sentiment.py
-----------------------------
Sentiment analysis using HuggingFace Transformers.

Model : cardiffnlp/twitter-roberta-base-sentiment-latest
Labels: positive / negative / neutral

Model pipeline is loaded once as a module-level singleton.
Input text is truncated to 512 tokens before inference.
"""

from __future__ import annotations

import threading
from typing import Optional

from logging_config import get_logger

log = get_logger(__name__)

# =============================================================================
# CONFIGURATION
# =============================================================================

SENTIMENT_MODEL   = "cardiffnlp/twitter-roberta-base-sentiment-latest"
_MAX_CHARS        = 512 * 4   # ~512 tokens at ~4 chars/token — safe truncation

# Model label → canonical label
_LABEL_NORMALISE: dict[str, str] = {
    # cardiffnlp model outputs
    "positive"  : "positive",
    "negative"  : "negative",
    "neutral"   : "neutral",
    "label_0"   : "negative",
    "label_1"   : "neutral",
    "label_2"   : "positive",
    # Some model variants use these
    "pos"       : "positive",
    "neg"       : "negative",
    "neu"       : "neutral",
}

_FALLBACK_RESULT: dict[str, object] = {
    "sentiment": "neutral",
    "score"    : 0.0,
}

# =============================================================================
# MODEL SINGLETON
# =============================================================================

_pipeline      = None
_pipeline_lock = threading.Lock()


def _get_pipeline():
    """Return the singleton HuggingFace sentiment pipeline."""
    global _pipeline
    if _pipeline is not None:
        return _pipeline

    with _pipeline_lock:
        if _pipeline is not None:
            return _pipeline

        log.info("Loading sentiment model: %s", SENTIMENT_MODEL)
        try:
            from transformers import pipeline as hf_pipeline
            _pipeline = hf_pipeline(
                "sentiment-analysis",
                model=SENTIMENT_MODEL,
                tokenizer=SENTIMENT_MODEL,
                truncation=True,
                max_length=512,
            )
            log.info("Sentiment model loaded successfully.")
        except Exception as exc:
            log.error("Failed to load sentiment model: %s", exc)
            raise RuntimeError(f"Sentiment model load failed: {exc}") from exc

    return _pipeline


# =============================================================================
# PUBLIC API
# =============================================================================

def analyze_sentiment(text: str) -> dict[str, object]:
    """
    Analyse sentiment of the given text.

    Parameters
    ----------
    text : Article text (title + description)

    Returns
    -------
    dict:
        sentiment : "positive" | "negative" | "neutral"
        score     : float confidence score 0.0 – 1.0
    """
    if not text or not isinstance(text, str) or not text.strip():
        return dict(_FALLBACK_RESULT)

    try:
        pipe = _get_pipeline()

        # Truncate input — transformer models have 512-token hard limit
        truncated = text.strip()[:_MAX_CHARS]

        output = pipe(truncated)[0]   # returns list[dict], take first item

        raw_label = str(output.get("label", "neutral")).lower().strip()
        canonical = _LABEL_NORMALISE.get(raw_label, "neutral")
        score     = round(float(output.get("score", 0.0)), 4)

        return {"sentiment": canonical, "score": score}

    except Exception as exc:
        log.warning("Sentiment analysis failed (returning neutral): %s", exc)
        return dict(_FALLBACK_RESULT)
