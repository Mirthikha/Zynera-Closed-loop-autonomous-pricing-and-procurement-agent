import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from zynera.config_loader import load_config
from zynera.engines.supplier_scoring import rank_suppliers
from zynera.schemas.supplier import (
    ScoreWeights,
    SupplierQuote,
    SupplierScoringConfig,
)

CFG = SupplierScoringConfig(
    weights=ScoreWeights(price=0.40, defect=0.25, on_time=0.20, speed=0.15),
    defect_zero_score_pct=10,
    lead_time_zero_score_days=7,
)


def quote(**overrides) -> SupplierQuote:
    values = dict(
        supplier_id="a",
        unit_price=3.30,
        lead_time_days=1,
        defect_rate_pct=0.4,
        on_time_rate_pct=98,
        available_qty=1000,
        approved=True,
    )
    values.update(overrides)
    return SupplierQuote(**values)


FAST_RELIABLE = quote(supplier_id="fast")
CHEAP_SLOW = quote(
    supplier_id="cheap", unit_price=3.10, lead_time_days=5,
    defect_rate_pct=5, on_time_rate_pct=90,
)


def test_fast_reliable_supplier_beats_cheap_slow_risky_one():
    ranking = rank_suppliers([CHEAP_SLOW, FAST_RELIABLE], 100, CFG)
    assert ranking.best.quote.supplier_id == "fast"
    assert ranking.ranked[0].total_score > ranking.ranked[1].total_score


def test_deadline_excludes_slow_supplier():
    ranking = rank_suppliers([CHEAP_SLOW, FAST_RELIABLE], 100, CFG, needed_within_days=2)
    assert [s.quote.supplier_id for s in ranking.ranked] == ["fast"]
    assert ranking.excluded[0].supplier_id == "cheap"
    assert ranking.excluded[0].code == "TOO_SLOW"


def test_insufficient_stock_is_excluded():
    short = quote(supplier_id="short", available_qty=50)
    ranking = rank_suppliers([short, FAST_RELIABLE], 100, CFG)
    assert [s.quote.supplier_id for s in ranking.ranked] == ["fast"]
    assert ranking.excluded[0].code == "INSUFFICIENT_STOCK"


def test_no_feasible_supplier_means_no_best():
    ranking = rank_suppliers([CHEAP_SLOW], 100, CFG, needed_within_days=1)
    assert ranking.best is None
    assert ranking.ranked == []
    assert len(ranking.excluded) == 1


def test_single_supplier_gets_full_price_score():
    ranking = rank_suppliers([FAST_RELIABLE], 100, CFG)
    assert ranking.best.breakdown.price == pytest.approx(1.0)


def test_ties_are_broken_deterministically():
    first = quote(supplier_id="b")
    second = quote(supplier_id="a")
    ranking = rank_suppliers([first, second], 100, CFG)
    assert [s.quote.supplier_id for s in ranking.ranked] == ["a", "b"]


def test_duplicate_supplier_ids_are_rejected():
    with pytest.raises(ValueError):
        rank_suppliers([FAST_RELIABLE, quote(supplier_id="fast")], 100, CFG)


def test_non_positive_quantity_is_rejected():
    with pytest.raises(ValueError):
        rank_suppliers([FAST_RELIABLE], 0, CFG)


def test_weights_must_sum_to_one():
    with pytest.raises(ValidationError):
        ScoreWeights(price=0.5, defect=0.5, on_time=0.5, speed=0.5)


def test_default_scoring_config_loads():
    config = load_config("supplier_scoring.yaml", SupplierScoringConfig)
    assert config.defect_zero_score_pct > 0


_quotes = st.lists(
    st.builds(
        SupplierQuote,
        supplier_id=st.text(alphabet="abcdef", min_size=1, max_size=3),
        unit_price=st.floats(min_value=0.01, max_value=1000, allow_nan=False, allow_infinity=False),
        lead_time_days=st.floats(min_value=0, max_value=30, allow_nan=False, allow_infinity=False),
        defect_rate_pct=st.floats(min_value=0, max_value=100, allow_nan=False, allow_infinity=False),
        on_time_rate_pct=st.floats(min_value=0, max_value=100, allow_nan=False, allow_infinity=False),
        available_qty=st.integers(min_value=0, max_value=1000),
        approved=st.booleans(),
    ),
    max_size=6,
    unique_by=lambda item: item.supplier_id,
)


@given(
    quotes=_quotes,
    quantity=st.integers(min_value=1, max_value=500),
    needed=st.one_of(
        st.none(),
        st.floats(min_value=0, max_value=30, allow_nan=False, allow_infinity=False),
    ),
)
def test_ranking_is_sorted_bounded_and_accounts_for_every_supplier(quotes, quantity, needed):
    ranking = rank_suppliers(quotes, quantity, CFG, needed_within_days=needed)

    scores = [item.total_score for item in ranking.ranked]
    assert all(0 <= score <= 1 + 1e-9 for score in scores)
    assert all(a >= b - 1e-9 for a, b in zip(scores, scores[1:]))

    accounted = [s.quote.supplier_id for s in ranking.ranked] + [
        e.supplier_id for e in ranking.excluded
    ]
    assert sorted(accounted) == sorted(q.supplier_id for q in quotes)