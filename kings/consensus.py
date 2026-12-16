"""Cross-provider corroboration for KINGS candidate ranking.

Consensus is advisory only. It never creates, invalidates, or vetoes a
technical candidate. Each independent intelligence provider contributes
at most one directional vote.
"""
from __future__ import annotations

from typing import Any
import math

# Funding crowding from BingX and liquidation imbalance from Blockmetric.
# Open interest is participation context, not a directional vote.
_DOMAIN_WEIGHTS = {
    "funding": 1.0,
    "liquidation": 1.0,
}


def evaluate_cross_provider_consensus(
    side: str,
    *,
    funding: dict[str, Any] | None = None,
    liquidation: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Return bounded corroboration, coverage and disagreement diagnostics."""
    if side not in {"LONG", "SHORT"}:
        raise ValueError("side must be LONG or SHORT")

    inputs = {"funding": funding or {}, "liquidation": liquidation or {}}
    valid_statuses = {
        "funding": {"POSITIVE_FUNDING_CROWDING", "NEGATIVE_FUNDING_CROWDING"},
        "liquidation": {"LIQUIDATION_IMBALANCE_CORROBORATION"},
    }

    votes = []
    unavailable = []
    support_weight = 0.0
    oppose_weight = 0.0

    for domain, result in inputs.items():
        if not isinstance(result, dict):
            unavailable.append(domain)
            continue

        raw = result.get("score_adjustment", 0)
        try:
            adjustment = float(raw)
        except (TypeError, ValueError):
            unavailable.append(domain)
            continue

        if isinstance(raw, bool) or not math.isfinite(adjustment):
            unavailable.append(domain)
            continue

        status = str(result.get("status", ""))
        if status not in valid_statuses[domain] or adjustment == 0:
            unavailable.append(domain)
            continue

        direction = "SUPPORTS" if adjustment > 0 else "OPPOSES"
        weight = _DOMAIN_WEIGHTS[domain]
        if adjustment > 0:
            support_weight += weight
        else:
            oppose_weight += weight

        votes.append({
            "domain": domain,
            "direction": direction,
            "weight": weight,
            "status": status,
        })

    total = support_weight + oppose_weight
    net = support_weight - oppose_weight

    if total == 0:
        label, agreement = "NO_DIRECTIONAL_CONSENSUS", 0.0
    elif support_weight and oppose_weight:
        label = "MIXED_PROVIDER_EVIDENCE"
        agreement = round(max(support_weight, oppose_weight) / total, 3)
    elif support_weight:
        label, agreement = "PROVIDER_EVIDENCE_SUPPORTS_SETUP", 1.0
    else:
        label, agreement = "PROVIDER_EVIDENCE_OPPOSES_SETUP", 1.0

    ranking_adjustment = (
        round(max(-3.2, min(3.2, 1.6 * net)), 2) if total else 0.0
    )
    coverage = len(votes)

    strength = (
        "STRONG" if coverage == 2 and abs(net) == 2
        else "LIMITED" if coverage == 1
        else "MIXED" if coverage == 2
        else "NONE"
    )
    if support_weight and oppose_weight:
        strength = "MIXED"

    return {
        "status": label,
        "strength": strength,
        "side_assessed": side,
        "independent_domains_available": coverage,
        "support_weight": round(support_weight, 2),
        "oppose_weight": round(oppose_weight, 2),
        "agreement_ratio": agreement,
        "ranking_adjustment": ranking_adjustment,
        "votes": votes,
        "domain_statuses": {
            domain: str(result.get("status", "UNAVAILABLE"))
            if isinstance(result, dict) else "UNAVAILABLE"
            for domain, result in inputs.items()
        },
        "excluded_or_non_directional_domains": unavailable,
        "policy": "ADVISORY_ONLY_NO_TECHNICAL_VETO",
    }
