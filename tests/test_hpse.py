"""
Unit tests for HPSE (Hierarchical Policy Structure Extraction) cue phrase detection.

Per masterplan §4 and §10 Level 1 testing strategy:
  Unit tests against 10+ manually labeled policy sentences (5 with
  conditional edges, 5 without), verifying correct edge type
  classification and negation handling.

Coverage:
  • Cue phrase detection for all defined phrases
  • Edge type classification (AND, OR, SEQUENCE, EXCLUSION)
  • Negation pattern recognition
  • Sentences with no cue phrases return no edges
  • Multiple cue phrases in one sentence
"""

import pytest

from tools.hpse import detect_cue_phrases, EdgeType, extract_flat_policy_rules, load_demo_policy_text


# ──────────────────────────────────────────────────────────────────────────────
# Conditional edge detection — sentences WITH cue phrases
# ──────────────────────────────────────────────────────────────────────────────


class TestConditionalEdges:
    def test_only_if_produces_and_edge(self):
        sentence = "Humira is covered only if the patient has failed methotrexate therapy."
        edges = detect_cue_phrases(sentence)
        assert len(edges) >= 1
        edge = edges[0]
        assert edge["edge_type"] == EdgeType.AND
        assert edge["cue_phrase_evidence"] == "only if"
        assert edge["negated"] is False

    def test_in_addition_to_produces_and_edge(self):
        sentence = "Lab results must be provided in addition to clinical notes for PA approval."
        edges = detect_cue_phrases(sentence)
        assert len(edges) >= 1
        assert edges[0]["edge_type"] == EdgeType.AND
        assert edges[0]["cue_phrase_evidence"] == "in addition to"

    def test_following_failure_of_produces_sequence_edge(self):
        sentence = "Keytruda is authorized following failure of at least two prior biologics."
        edges = detect_cue_phrases(sentence)
        assert len(edges) >= 1
        assert edges[0]["edge_type"] == EdgeType.SEQUENCE
        assert "following failure of" in edges[0]["cue_phrase_evidence"]

    def test_unless_produces_or_edge(self):
        sentence = "PA is required unless the patient has documented step therapy failure."
        edges = detect_cue_phrases(sentence)
        assert len(edges) >= 1
        assert edges[0]["edge_type"] == EdgeType.OR

    def test_except_when_produces_or_edge(self):
        sentence = "Coverage requires PA except when the patient has prior approval within 12 months."
        edges = detect_cue_phrases(sentence)
        assert len(edges) >= 1
        assert edges[0]["edge_type"] == EdgeType.OR
        assert "except when" in edges[0]["cue_phrase_evidence"]

    def test_when_accompanied_by_produces_and_edge(self):
        sentence = "Biologic therapy is covered when accompanied by documented lab results."
        edges = detect_cue_phrases(sentence)
        assert len(edges) >= 1
        assert edges[0]["edge_type"] == EdgeType.AND

    def test_prior_to_produces_sequence_edge(self):
        sentence = "Documentation must be submitted prior to initiation of treatment."
        edges = detect_cue_phrases(sentence)
        assert len(edges) >= 1
        assert edges[0]["edge_type"] == EdgeType.SEQUENCE

    def test_after_produces_sequence_edge(self):
        sentence = "Re-authorization is required after 12 months of therapy."
        edges = detect_cue_phrases(sentence)
        assert len(edges) >= 1
        assert edges[0]["edge_type"] == EdgeType.SEQUENCE

    def test_requires_prior_authorization_when_produces_and_edge(self):
        sentence = "This medication requires prior authorization when prescribed for off-label use."
        edges = detect_cue_phrases(sentence)
        assert len(edges) >= 1
        assert edges[0]["edge_type"] == EdgeType.AND


# ──────────────────────────────────────────────────────────────────────────────
# Negation pattern handling
# ──────────────────────────────────────────────────────────────────────────────


class TestNegationPatterns:
    def test_does_not_require_authorization_if(self):
        sentence = "This procedure does not require authorization if the patient is under 18."
        edges = detect_cue_phrases(sentence)
        assert len(edges) >= 1
        assert edges[0]["negated"] is True
        assert edges[0]["edge_type"] == EdgeType.EXCLUSION

    def test_authorization_is_not_required_when(self):
        sentence = "Authorization is not required when the prescriber is a specialist."
        edges = detect_cue_phrases(sentence)
        assert len(edges) >= 1
        assert edges[0]["negated"] is True
        assert edges[0]["edge_type"] == EdgeType.EXCLUSION

    def test_no_prior_authorization_needed_for(self):
        sentence = "No prior authorization needed for generic alternatives."
        edges = detect_cue_phrases(sentence)
        assert len(edges) >= 1
        assert edges[0]["negated"] is True
        assert edges[0]["edge_type"] == EdgeType.EXCLUSION

    def test_exempt_from_pa_requirements_when(self):
        sentence = "Patients are exempt from PA requirements when transitioning from hospital care."
        edges = detect_cue_phrases(sentence)
        assert len(edges) >= 1
        assert edges[0]["negated"] is True
        assert edges[0]["edge_type"] == EdgeType.EXCLUSION

    def test_waived_if(self):
        sentence = "PA is waived if the patient has a terminal diagnosis."
        edges = detect_cue_phrases(sentence)
        assert len(edges) >= 1
        assert edges[0]["negated"] is True
        assert edges[0]["edge_type"] == EdgeType.EXCLUSION


# ──────────────────────────────────────────────────────────────────────────────
# Sentences WITHOUT cue phrases — should return empty
# ──────────────────────────────────────────────────────────────────────────────


class TestNonConditional:
    def test_plain_coverage_statement(self):
        sentence = "Humira is covered under this plan."
        edges = detect_cue_phrases(sentence)
        assert edges == []

    def test_dosage_information(self):
        sentence = "The recommended dose is 40mg administered subcutaneously every two weeks."
        edges = detect_cue_phrases(sentence)
        assert edges == []

    def test_generic_policy_header(self):
        sentence = "Section 4: Coverage Criteria for Biologic Medications."
        edges = detect_cue_phrases(sentence)
        assert edges == []

    def test_contact_information(self):
        sentence = "For questions, call the pharmacy benefits helpline at 1-800-555-0199."
        edges = detect_cue_phrases(sentence)
        assert edges == []

    def test_empty_string(self):
        assert detect_cue_phrases("") == []


# ──────────────────────────────────────────────────────────────────────────────
# Edge structure validation
# ──────────────────────────────────────────────────────────────────────────────


class TestEdgeStructure:
    def test_edge_has_required_keys(self):
        sentence = "Humira is covered only if the patient has failed methotrexate."
        edges = detect_cue_phrases(sentence)
        assert len(edges) >= 1
        edge = edges[0]
        assert "edge_type" in edge
        assert "cue_phrase_evidence" in edge
        assert "negated" in edge
        assert "source_text" in edge

    def test_edge_type_is_valid_enum(self):
        sentence = "PA required following failure of two DMARDs."
        edges = detect_cue_phrases(sentence)
        for edge in edges:
            assert isinstance(edge["edge_type"], EdgeType)

    def test_multiple_cue_phrases_in_one_sentence(self):
        sentence = (
            "Humira is covered only if the patient has failed methotrexate "
            "and in addition to documented lab results."
        )
        edges = detect_cue_phrases(sentence)
        assert len(edges) >= 2

    def test_case_insensitive_detection(self):
        sentence = "This drug is covered ONLY IF the patient meets criteria."
        edges = detect_cue_phrases(sentence)
        assert len(edges) >= 1
        assert edges[0]["edge_type"] == EdgeType.AND


class TestFlatPolicyExtraction:
    def test_loads_curated_demo_policy_fixture(self):
        policy_text = load_demo_policy_text("Aetna", "Humira")
        assert policy_text is not None
        assert "Humira" in policy_text

    def test_extracts_flat_policy_rules(self):
        policy_text = load_demo_policy_text("Aetna", "Humira")
        assert policy_text is not None

        payload = extract_flat_policy_rules(
            policy_text,
            payer="Aetna",
            medication="Humira",
        )

        assert payload["payer"] == "Aetna"
        assert payload["medication"] == "Humira"
        assert payload["policy_version_hash"]
        assert len(payload["criteria"]) >= 3
        assert any(item["cue_phrases"] for item in payload["criteria"])
