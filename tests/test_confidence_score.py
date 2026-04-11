"""
Parametric unit tests for the confidence score composite calculation.

Per masterplan §3 and §10 Level 1 testing strategy:
  Parametric tests verifying that the 0.5/0.3/0.2 weighted formula produces
  expected outputs for known input combinations, including edge cases
  (all signals = 1.0, all signals = 0.0, mixed, logprob fallback mode).

Coverage:
  • Standard 3-signal composite (0.5 LLM + 0.3 semantic + 0.2 historical)
  • Logprob divergence override (use lower value when |self - logprob| > 0.2)
  • Logprob fallback mode (0.6 LLM + 0.4 semantic when logprobs unavailable)
  • HITL threshold classification at 0.8
  • Edge cases: all max, all min, boundary values
"""

import pytest

from tools.confidence_score import (
    compute_confidence,
    classify_hitl,
    DEFAULT_HITL_THRESHOLD,
)


# ──────────────────────────────────────────────────────────────────────────────
# Standard 3-signal composite: 0.5 * llm + 0.3 * semantic + 0.2 * historical
# ──────────────────────────────────────────────────────────────────────────────


class TestStandardComposite:
    def test_all_signals_max(self):
        result = compute_confidence(
            llm_certainty=1.0, semantic_similarity=1.0, historical_accuracy=1.0
        )
        assert result == pytest.approx(1.0)

    def test_all_signals_min(self):
        result = compute_confidence(
            llm_certainty=0.0, semantic_similarity=0.0, historical_accuracy=0.0
        )
        assert result == pytest.approx(0.0)

    def test_all_signals_half(self):
        result = compute_confidence(
            llm_certainty=0.5, semantic_similarity=0.5, historical_accuracy=0.5
        )
        assert result == pytest.approx(0.5)

    def test_high_confidence_demographic_field(self):
        """DOB/member ID fields: high LLM certainty, high semantic match, moderate historical."""
        result = compute_confidence(
            llm_certainty=0.95, semantic_similarity=0.98, historical_accuracy=0.85
        )
        # 0.5*0.95 + 0.3*0.98 + 0.2*0.85 = 0.475 + 0.294 + 0.170 = 0.939
        assert result == pytest.approx(0.939)

    def test_low_confidence_clinical_narrative(self):
        """Synthesized narrative: low LLM certainty, low semantic match, unknown historical."""
        result = compute_confidence(
            llm_certainty=0.6, semantic_similarity=0.45, historical_accuracy=0.5
        )
        # 0.5*0.6 + 0.3*0.45 + 0.2*0.5 = 0.30 + 0.135 + 0.10 = 0.535
        assert result == pytest.approx(0.535)

    def test_new_field_defaults_historical_to_half(self):
        """Per masterplan: new/unseen fields default to 0.5 for historical signal."""
        result = compute_confidence(
            llm_certainty=0.9, semantic_similarity=0.8, historical_accuracy=0.5
        )
        # 0.5*0.9 + 0.3*0.8 + 0.2*0.5 = 0.45 + 0.24 + 0.10 = 0.79
        assert result == pytest.approx(0.79)


# ──────────────────────────────────────────────────────────────────────────────
# Logprob divergence override
# ──────────────────────────────────────────────────────────────────────────────


class TestLogprobDivergence:
    def test_no_divergence_uses_self_reported(self):
        """When |self - logprob| <= 0.2, use self-reported value."""
        result = compute_confidence(
            llm_certainty=0.9,
            semantic_similarity=0.95,
            historical_accuracy=0.8,
            logprob_certainty=0.85,  # divergence = 0.05, within threshold
        )
        # Uses llm_certainty=0.9: 0.5*0.9 + 0.3*0.95 + 0.2*0.8 = 0.45 + 0.285 + 0.16 = 0.895
        assert result == pytest.approx(0.895)

    def test_divergence_uses_lower_value(self):
        """When |self - logprob| > 0.2, use the lower of the two values."""
        result = compute_confidence(
            llm_certainty=0.9,
            semantic_similarity=0.95,
            historical_accuracy=0.8,
            logprob_certainty=0.6,  # divergence = 0.3, exceeds threshold
        )
        # Uses min(0.9, 0.6) = 0.6: 0.5*0.6 + 0.3*0.95 + 0.2*0.8 = 0.30 + 0.285 + 0.16 = 0.745
        assert result == pytest.approx(0.745)

    def test_logprob_higher_uses_self_reported_on_divergence(self):
        """When logprob is higher and divergence > 0.2, use lower (self-reported)."""
        result = compute_confidence(
            llm_certainty=0.5,
            semantic_similarity=0.95,
            historical_accuracy=0.8,
            logprob_certainty=0.9,  # divergence = 0.4
        )
        # Uses min(0.5, 0.9) = 0.5: 0.5*0.5 + 0.3*0.95 + 0.2*0.8 = 0.25 + 0.285 + 0.16 = 0.695
        assert result == pytest.approx(0.695)

    def test_exact_threshold_no_override(self):
        """Divergence of exactly 0.2 does NOT trigger override."""
        result = compute_confidence(
            llm_certainty=0.8,
            semantic_similarity=0.8,
            historical_accuracy=0.7,
            logprob_certainty=0.6,  # divergence = 0.2 exactly
        )
        # Uses llm_certainty=0.8: 0.5*0.8 + 0.3*0.8 + 0.2*0.7 = 0.40 + 0.24 + 0.14 = 0.78
        assert result == pytest.approx(0.78)


# ──────────────────────────────────────────────────────────────────────────────
# Logprob fallback mode: weights re-normalized to 0.6/0.4 (no historical)
# ──────────────────────────────────────────────────────────────────────────────


class TestLogprobFallback:
    def test_fallback_mode_two_signal(self):
        """When logprob_fallback=True, weights become 0.6 LLM + 0.4 semantic."""
        result = compute_confidence(
            llm_certainty=0.9,
            semantic_similarity=0.8,
            historical_accuracy=0.7,  # ignored in fallback mode
            logprob_fallback=True,
        )
        # 0.6*0.9 + 0.4*0.8 = 0.54 + 0.32 = 0.86
        assert result == pytest.approx(0.86)

    def test_fallback_all_max(self):
        result = compute_confidence(
            llm_certainty=1.0,
            semantic_similarity=1.0,
            historical_accuracy=1.0,
            logprob_fallback=True,
        )
        assert result == pytest.approx(1.0)

    def test_fallback_all_min(self):
        result = compute_confidence(
            llm_certainty=0.0,
            semantic_similarity=0.0,
            historical_accuracy=0.0,
            logprob_fallback=True,
        )
        assert result == pytest.approx(0.0)

    def test_fallback_ignores_historical(self):
        """Historical accuracy should have no effect in fallback mode."""
        r1 = compute_confidence(
            llm_certainty=0.8, semantic_similarity=0.7, historical_accuracy=0.0, logprob_fallback=True
        )
        r2 = compute_confidence(
            llm_certainty=0.8, semantic_similarity=0.7, historical_accuracy=1.0, logprob_fallback=True
        )
        assert r1 == pytest.approx(r2)


# ──────────────────────────────────────────────────────────────────────────────
# HITL threshold classification
# ──────────────────────────────────────────────────────────────────────────────


class TestHITLClassification:
    def test_above_threshold_no_hitl(self):
        assert classify_hitl(0.85) is False

    def test_below_threshold_needs_hitl(self):
        assert classify_hitl(0.75) is True

    def test_exactly_at_threshold_no_hitl(self):
        assert classify_hitl(0.8) is False

    def test_just_below_threshold_needs_hitl(self):
        assert classify_hitl(0.799) is True

    def test_custom_threshold(self):
        assert classify_hitl(0.85, threshold=0.9) is True
        assert classify_hitl(0.95, threshold=0.9) is False

    def test_default_threshold_is_0_8(self):
        assert DEFAULT_HITL_THRESHOLD == 0.8


# ──────────────────────────────────────────────────────────────────────────────
# Parametric sweep
# ──────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "llm, semantic, historical, expected",
    [
        (1.0, 1.0, 1.0, 1.0),
        (0.0, 0.0, 0.0, 0.0),
        (0.5, 0.5, 0.5, 0.5),
        (1.0, 0.0, 0.0, 0.5),    # Only LLM signal
        (0.0, 1.0, 0.0, 0.3),    # Only semantic signal
        (0.0, 0.0, 1.0, 0.2),    # Only historical signal
        (0.8, 0.9, 0.7, 0.81),   # 0.5*0.8 + 0.3*0.9 + 0.2*0.7
        (0.95, 0.6, 0.5, 0.755), # 0.5*0.95 + 0.3*0.6 + 0.2*0.5
    ],
)
def test_parametric_standard_composite(llm, semantic, historical, expected):
    result = compute_confidence(
        llm_certainty=llm,
        semantic_similarity=semantic,
        historical_accuracy=historical,
    )
    assert result == pytest.approx(expected, abs=1e-6)


@pytest.mark.parametrize(
    "llm, semantic, expected",
    [
        (1.0, 1.0, 1.0),
        (0.0, 0.0, 0.0),
        (0.5, 0.5, 0.5),
        (1.0, 0.0, 0.6),    # Only LLM in fallback
        (0.0, 1.0, 0.4),    # Only semantic in fallback
        (0.8, 0.6, 0.72),   # 0.6*0.8 + 0.4*0.6
    ],
)
def test_parametric_fallback_composite(llm, semantic, expected):
    result = compute_confidence(
        llm_certainty=llm,
        semantic_similarity=semantic,
        historical_accuracy=0.0,  # ignored
        logprob_fallback=True,
    )
    assert result == pytest.approx(expected, abs=1e-6)


# ──────────────────────────────────────────────────────────────────────────────
# Input validation
# ──────────────────────────────────────────────────────────────────────────────


class TestInputValidation:
    def test_clamps_llm_above_1(self):
        result = compute_confidence(llm_certainty=1.5, semantic_similarity=1.0, historical_accuracy=1.0)
        assert result <= 1.0

    def test_clamps_llm_below_0(self):
        result = compute_confidence(llm_certainty=-0.5, semantic_similarity=0.0, historical_accuracy=0.0)
        assert result >= 0.0

    def test_result_always_between_0_and_1(self):
        """Exhaustive check: output is always in [0, 1]."""
        for llm in [0.0, 0.25, 0.5, 0.75, 1.0]:
            for sem in [0.0, 0.25, 0.5, 0.75, 1.0]:
                for hist in [0.0, 0.25, 0.5, 0.75, 1.0]:
                    score = compute_confidence(
                        llm_certainty=llm,
                        semantic_similarity=sem,
                        historical_accuracy=hist,
                    )
                    assert 0.0 <= score <= 1.0, f"Out of range: {score} for ({llm}, {sem}, {hist})"
