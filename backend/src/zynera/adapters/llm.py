"""Rationale formatting adapter with deterministic offline fallback."""

from zynera.schemas.actions import GateDecision, GateVerdict


def format_decision_explanation(
    actor: str,
    sku_id: str,
    engine_rationale: str,
    decision: GateDecision,
) -> str:
    reason_summary = "; ".join(r.message for r in decision.reasons)
    verdict_tag = {
        GateVerdict.AUTO: "AUTO",
        GateVerdict.ASK_OWNER: "ASK_OWNER",
        GateVerdict.BLOCK: "BLOCK",
    }[decision.verdict]
    return f"[{verdict_tag}] {actor} on {sku_id}: {engine_rationale} Guardrail: {reason_summary}"