"""Pricing agent: wraps the deterministic pricing engine and guardrail gate."""

from pydantic import BaseModel, ConfigDict

from zynera.adapters.llm import format_decision_explanation
from zynera.engines.pricing import PricingInputs, PricingPolicyConfig, propose_price
from zynera.guardrails.gate import evaluate_price_action
from zynera.schemas.actions import GateDecision, PriceAction
from zynera.schemas.guardrails import GuardrailConfig


class PricingProposal(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    action: PriceAction
    strategy: str
    decision: GateDecision
    explanation: str


def run_pricing_agent(
    inputs: PricingInputs,
    policy: PricingPolicyConfig,
    guardrails: GuardrailConfig,
) -> PricingProposal:
    result = propose_price(inputs, policy)
    decision = evaluate_price_action(result.action, guardrails)
    explanation = format_decision_explanation(
        actor="PricingAgent",
        sku_id=inputs.sku_id,
        engine_rationale=result.rationale,
        decision=decision,
    )
    return PricingProposal(
        action=result.action,
        strategy=result.strategy,
        decision=decision,
        explanation=explanation,
    )