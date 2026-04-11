"""Field-level confidence score calibration for PA form fills.

Per masterplan §3, each field filled by the Form Filler Agent carries a
confidence score derived from a weighted composite of three signals:

  1. LLM Self-Reported Certainty (weight: 0.5)
  2. Semantic Match Distance     (weight: 0.3)
  3. Historical Fill Accuracy    (weight: 0.2)

When logprobs are unavailable the weights fall back to 0.6/0.4
(LLM self-reported / semantic match distance).
"""

from typing import Optional

# Standard 3-signal weights
_W_LLM = 0.5
_W_SEMANTIC = 0.3
_W_HISTORICAL = 0.2

# Fallback 2-signal weights (logprob unavailable)
_W_LLM_FALLBACK = 0.6
_W_SEMANTIC_FALLBACK = 0.4

# Logprob divergence threshold
_LOGPROB_DIVERGENCE_THRESHOLD = 0.2

# Default HITL escalation threshold
DEFAULT_HITL_THRESHOLD = 0.8


def _clamp(value: float) -> float:
    return max(0.0, min(1.0, value))


def compute_confidence(
    llm_certainty: float,
    semantic_similarity: float,
    historical_accuracy: float = 0.5,
    logprob_certainty: Optional[float] = None,
    logprob_fallback: bool = False,
) -> float:
    """Compute the composite confidence score for a form field fill.

    Args:
        llm_certainty: LLM self-reported certainty (0.0–1.0).
        semantic_similarity: Cosine similarity between form field label
            embedding and matched EMR schema field embedding (0.0–1.0).
        historical_accuracy: Historical fill accuracy for this
            (payer, form_type, field_label) tuple. Defaults to 0.5 for
            new/unseen fields.
        logprob_certainty: Optional logprob-derived certainty. When
            provided and divergence from *llm_certainty* exceeds 0.2,
            the lower value is used.
        logprob_fallback: If ``True``, logprobs are unavailable and
            weights are re-normalized to 0.6 LLM + 0.4 semantic
            (historical signal is dropped).

    Returns:
        A float in [0.0, 1.0] representing the composite confidence.
    """
    llm = _clamp(llm_certainty)
    sem = _clamp(semantic_similarity)
    hist = _clamp(historical_accuracy)

    # Logprob divergence override
    if logprob_certainty is not None:
        divergence = abs(llm - _clamp(logprob_certainty))
        if divergence > _LOGPROB_DIVERGENCE_THRESHOLD + 1e-9:
            llm = min(llm, _clamp(logprob_certainty))

    if logprob_fallback:
        score = _W_LLM_FALLBACK * llm + _W_SEMANTIC_FALLBACK * sem
    else:
        score = _W_LLM * llm + _W_SEMANTIC * sem + _W_HISTORICAL * hist

    return _clamp(score)


def classify_hitl(
    confidence: float, threshold: float = DEFAULT_HITL_THRESHOLD
) -> bool:
    """Return ``True`` if the confidence score requires HITL review.

    Fields at or above *threshold* are considered safe for autonomous
    submission; fields below require human review.
    """
    return confidence < threshold
