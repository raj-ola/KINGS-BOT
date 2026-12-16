import inspect

from kings.consensus import evaluate_cross_provider_consensus


def vote(adjustment, status):
    return {"score_adjustment": adjustment, "status": status}


def test_only_two_directional_domains_are_supported():
    assert set(inspect.signature(evaluate_cross_provider_consensus).parameters) == {
        "side", "funding", "liquidation"
    }


def test_both_domains_support_candidate():
    result = evaluate_cross_provider_consensus(
        "LONG",
        funding=vote(3, "NEGATIVE_FUNDING_CROWDING"),
        liquidation=vote(2, "LIQUIDATION_IMBALANCE_CORROBORATION"),
    )
    assert result["status"] == "PROVIDER_EVIDENCE_SUPPORTS_SETUP"
    assert result["strength"] == "STRONG"
    assert result["independent_domains_available"] == 2
    assert result["ranking_adjustment"] == 3.2
    assert result["policy"] == "ADVISORY_ONLY_NO_TECHNICAL_VETO"


def test_single_provider_is_limited():
    result = evaluate_cross_provider_consensus(
        "SHORT", funding=vote(3, "POSITIVE_FUNDING_CROWDING")
    )
    assert result["strength"] == "LIMITED"
    assert result["ranking_adjustment"] == 1.6
    assert result["independent_domains_available"] == 1


def test_conflicting_domains_are_mixed():
    result = evaluate_cross_provider_consensus(
        "LONG",
        funding=vote(3, "NEGATIVE_FUNDING_CROWDING"),
        liquidation=vote(-2, "LIQUIDATION_IMBALANCE_CORROBORATION"),
    )
    assert result["status"] == "MIXED_PROVIDER_EVIDENCE"
    assert result["strength"] == "MIXED"
    assert result["support_weight"] == 1.0
    assert result["oppose_weight"] == 1.0
    assert result["agreement_ratio"] == 0.5
    assert result["ranking_adjustment"] == 0.0


def test_stale_provider_is_excluded_not_a_veto():
    result = evaluate_cross_provider_consensus(
        "LONG",
        funding={"score_adjustment": 3, "status": "STALE_SOURCE_DATA"},
        liquidation=vote(2, "LIQUIDATION_IMBALANCE_CORROBORATION"),
    )
    assert result["strength"] == "LIMITED"
    assert result["independent_domains_available"] == 1
    assert set(result["excluded_or_non_directional_domains"]) == {"funding"}
    assert result["ranking_adjustment"] == 1.6


def test_no_evidence_keeps_technical_candidate_neutral():
    result = evaluate_cross_provider_consensus(
        "SHORT",
        funding={"score_adjustment": 0, "status": "DISABLED"},
        liquidation={"score_adjustment": 0, "status": "MISSING_API_KEY"},
    )
    assert result["status"] == "NO_DIRECTIONAL_CONSENSUS"
    assert result["ranking_adjustment"] == 0
    assert result["strength"] == "NONE"
    assert result["domain_statuses"] == {
        "funding": "DISABLED", "liquidation": "MISSING_API_KEY",
    }


def test_invalid_side_is_rejected():
    try:
        evaluate_cross_provider_consensus("FLAT")
    except ValueError as exc:
        assert "side" in str(exc)
    else:
        raise AssertionError("Invalid side should be rejected")


def test_non_finite_and_boolean_adjustments_are_excluded():
    result = evaluate_cross_provider_consensus(
        "LONG",
        funding=vote(float("nan"), "NEGATIVE_FUNDING_CROWDING"),
        liquidation=vote(True, "LIQUIDATION_IMBALANCE_CORROBORATION"),
    )
    assert result["strength"] == "NONE"
    assert result["ranking_adjustment"] == 0.0
    assert set(result["excluded_or_non_directional_domains"]) == {
        "funding", "liquidation"
    }
