"""Independent candidate assessment engines and General Manager arbitration.

The 4H trend, countertrend and reversal managers assess 4H candidates.
The Swing manager assesses only candidates independently generated from
completed daily structure. Higher-timeframe alignment is context, not a
mechanism for relabelling a 4H trade as a swing trade. No engine suppresses
an otherwise validated countertrend candidate solely because HTF bias differs.
"""
from __future__ import annotations

from dataclasses import dataclass
import math


@dataclass(frozen=True)
class EngineAssessment:
    engine: str
    score: float
    rationale: str


class TrendFollowingManager:
    METHODS = {
        "4H_DEMAND_FIRST_TOUCH", "4H_SUPPLY_FIRST_TOUCH",
        "4H_BREAKOUT_RETEST", "4H_BREAKDOWN_RETEST",
    }

    def assess(self, candidate, timeframe_context=None):
        if getattr(candidate, "method", "") not in self.METHODS:
            return None
        return EngineAssessment("TREND_FOLLOWING", 0.0,
                                "4H structural demand/supply or break-retest candidate.")


class CountertrendRecoveryManager:
    def assess(self, candidate, timeframe_context=None):
        if "COUNTERTREND" not in getattr(candidate, "method", ""):
            return None
        return EngineAssessment("COUNTERTREND_RECOVERY", 2.0,
                                "Independent 4H sweep/reclaim or sweep/rejection; prevailing trend is not a veto.")


class TrendReversalManager:
    def assess(self, candidate, timeframe_context=None):
        if "TREND_REVERSAL" not in getattr(candidate, "method", ""):
            return None
        return EngineAssessment("TREND_REVERSAL", 1.0,
                                "Initial 4H EMA20 reclaim/loss; HTF confirmation is still required.")


class SwingManager:
    HIGHER_TIMEFRAMES = ("1d", "3d", "1w", "1M")

    def assess(self, candidate, timeframe_context=None):
        if getattr(candidate, "method", "").startswith("SWING_"):
            context = (timeframe_context or {}).get("timeframes", {})
            expected = "BULLISH" if getattr(candidate, "side", None) == "LONG" else "BEARISH"
            aligned = [tf for tf in self.HIGHER_TIMEFRAMES
                       if context.get(tf, {}).get("status") == "OK"
                       and context.get(tf, {}).get("bias") == expected]
            return EngineAssessment("SWING", 3.0 + min(len(aligned), 4) * 0.5,
                                    "Independent completed-1D multi-day setup; aligned higher timeframes: "
                                    + (", ".join(aligned) if aligned else "none") + ".")
        # Higher-timeframe alignment is context for a 4H candidate, not a
        # second engine identity. Only independently generated SWING_* setups
        # belong to this manager; otherwise a 4H signal could be mislabeled as
        # a swing trade merely because several HTFs happen to agree.
        return None


class GeneralManager:
    """Compare independent engine views and retain opposing opportunities."""
    def __init__(self):
        self.engines = (
            TrendFollowingManager(), CountertrendRecoveryManager(),
            TrendReversalManager(), SwingManager(),
        )

    def assess(self, candidates, timeframe_context=None, funding_context=None):
        ranked = []
        funding_context = funding_context or {}
        for candidate in candidates:
            assessments = [
                result for engine in self.engines
                if (result := engine.assess(candidate, timeframe_context)) is not None
            ]
            if not assessments:
                continue
            base = 50.0 + min(max(float(getattr(candidate, "rr_to_tp1", 0.0)), 0.0), 5.0) * 5.0
            # Prefer evidence attached to this exact candidate. Side-level
            # fallback is retained only for older callers; it must not be used
            # by the live scan because several same-side candidates can have
            # materially different provider evidence.
            funding = getattr(candidate, "_provider_context", None)
            if not isinstance(funding, dict):
                funding = funding_context.get(id(candidate))
            if not isinstance(funding, dict):
                funding = funding_context.get(getattr(candidate, "side", ""), {})
            try:
                raw_adjustment = funding.get("score_adjustment", 0)
                adjustment = float(raw_adjustment)
                if isinstance(raw_adjustment, bool) or not math.isfinite(adjustment):
                    adjustment = 0.0
            except (TypeError, ValueError):
                adjustment = 0.0
            engine_bonus = max(item.score for item in assessments)
            score = round(max(0.0, min(100.0, base + engine_bonus + adjustment)), 2)
            candidate.engine = "+".join(item.engine for item in assessments)
            candidate.manager_score = score
            candidate.cross_provider_consensus = funding.get("consensus", {
                "status": "NO_DIRECTIONAL_CONSENSUS", "strength": "NONE",
                "ranking_adjustment": 0.0,
                "policy": "ADVISORY_ONLY_NO_TECHNICAL_VETO",
            })
            ranked.append({
                "candidate": candidate,
                "symbol": candidate.symbol,
                "side": candidate.side,
                "method": candidate.method,
                "engine": candidate.engine,
                "score": score,
                "technical_rr": candidate.rr_to_tp1,
                "intelligence_adjustment": adjustment,
                "funding_adjustment": adjustment,  # backwards-compatible response field
                "cross_provider_consensus": funding.get("consensus", {
                    "status": "NO_DIRECTIONAL_CONSENSUS",
                    "strength": "NONE",
                    "ranking_adjustment": 0.0,
                    "policy": "ADVISORY_ONLY_NO_TECHNICAL_VETO",
                }),
                "engine_rationale": [item.rationale for item in assessments],
            })
        ranked.sort(key=lambda item: (item["score"], item["technical_rr"]), reverse=True)
        # Do not silently discard opposing setups. Surface them as conflicts
        # for the operator; the top score is a ranking, not an order command.
        conflicts = []
        for i, left in enumerate(ranked):
            for right in ranked[i + 1:]:
                if left["symbol"] == right["symbol"] and left["side"] != right["side"]:
                    conflicts.append({
                        "symbol": left["symbol"],
                        "preferred_by_score": left["side"],
                        "alternative_side": right["side"],
                        "status": "OPPOSING_SETUP_REQUIRES_MANUAL_REVIEW",
                    })
                    break
        return {
            "ranked": [
                {key: value for key, value in item.items() if key != "candidate"}
                for item in ranked
            ],
            "top_candidate": (
                (
                    ranked[0]["candidate"].to_dict()
                    if callable(getattr(ranked[0]["candidate"], "to_dict", None))
                    else {
                        key: value
                        for key, value in vars(ranked[0]["candidate"]).items()
                        if not key.startswith("_")
                    }
                )
                if ranked else None
            ),
            "conflicts": conflicts,
            "decision": "RANKED_FOR_MANUAL_REVIEW" if ranked else "NO_QUALIFIED_CANDIDATES",
            "execution": "MANUAL_ONLY",
        }
