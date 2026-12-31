"""Deterministic wholesaler ranking. Pure math: no LLM, no I/O.

Hard filters first (stock, deadline), then weighted scoring of the survivors.
Tier-1 / Tier-2 policy belongs to the caller: call this with approved quotes first,
and only fall back to other quotes if `best` is None.
"""

from zynera.schemas.supplier import (
    ExcludedSupplier,
    ScoreBreakdown,
    ScoredSupplier,
    SupplierQuote,
    SupplierRanking,
    SupplierScoringConfig,
)

# Numerical hygiene only: stable ordering when scores differ by float noise.
_PRECISION = 9


def rank_suppliers(
    quotes: list[SupplierQuote],
    quantity: int,
    config: SupplierScoringConfig,
    needed_within_days: float | None = None,
) -> SupplierRanking:
    if quantity <= 0:
        raise ValueError("quantity must be positive")
    ids = [quote.supplier_id for quote in quotes]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate supplier_id in quotes")

    feasible: list[SupplierQuote] = []
    excluded: list[ExcludedSupplier] = []
    for quote in quotes:
        if quote.available_qty < quantity:
            excluded.append(
                ExcludedSupplier(
                    supplier_id=quote.supplier_id,
                    code="INSUFFICIENT_STOCK",
                    message=(
                        f"Has {quote.available_qty} units available, "
                        f"{quantity} needed."
                    ),
                )
            )
        elif needed_within_days is not None and quote.lead_time_days > needed_within_days:
            excluded.append(
                ExcludedSupplier(
                    supplier_id=quote.supplier_id,
                    code="TOO_SLOW",
                    message=(
                        f"Delivers in {quote.lead_time_days:g} days, "
                        f"needed within {needed_within_days:g}."
                    ),
                )
            )
        else:
            feasible.append(quote)

    if not feasible:
        return SupplierRanking(ranked=[], excluded=excluded)

    weights = config.weights
    cheapest = min(quote.unit_price for quote in feasible)

    scored: list[ScoredSupplier] = []
    for quote in feasible:
        breakdown = ScoreBreakdown(
            price=cheapest / quote.unit_price,
            defect=max(0.0, 1 - quote.defect_rate_pct / config.defect_zero_score_pct),
            on_time=quote.on_time_rate_pct / 100,
            speed=max(0.0, 1 - quote.lead_time_days / config.lead_time_zero_score_days),
        )
        total = (
            weights.price * breakdown.price
            + weights.defect * breakdown.defect
            + weights.on_time * breakdown.on_time
            + weights.speed * breakdown.speed
        )
        scored.append(ScoredSupplier(quote=quote, total_score=total, breakdown=breakdown))

    # Best score first; ties broken by lower price, then supplier_id (fully deterministic).
    scored.sort(
        key=lambda item: (
            -round(item.total_score, _PRECISION),
            item.quote.unit_price,
            item.quote.supplier_id,
        )
    )
    return SupplierRanking(ranked=scored, excluded=excluded)