from dataclasses import replace

import pytest

from em_ascent.economics import Costs, evaluate


def test_discounted_cash_flows_against_hand_calculation():
    costs = Costs(
        flights_per_year=2,
        capex_usd=1000,
        downtime_usd=100,
        fixed_usd_year=20,
        variable_usd=4,
        usd_kwh=0.1,
        lox_usd_kg=1,
        ch4_usd_kg=2,
        discount=0.1,
        years=2,
    )
    row = evaluate(462, 50, costs)
    assert row["propellant_usd"] == pytest.approx(362 + 2 * 100)
    assert row["electricity_usd"] == 5
    assert row["margin_usd"] == pytest.approx(553)
    assert row["annual_net_usd"] == pytest.approx(1086)
    pv = 1086 / 1.1 + 1086 / 1.1**2
    assert row["max_capex_usd"] == pytest.approx(pv - 100)
    assert row["npv_usd"] == pytest.approx(pv - 1100)
    assert row["required_extra_usd"] == 0


def test_both_thresholds_recover_zero_npv():
    costs = Costs(downtime_usd=5e5, fixed_usd_year=25000, variable_usd=300)
    row = evaluate(15000, 80, costs)
    assert row["npv_usd"] < 0
    breakeven = replace(costs, flights_per_year=row["breakeven_flights_year"])
    assert evaluate(15000, 80, breakeven)["npv_usd"] == pytest.approx(0, abs=1e-7)
    extra_pv = row["required_extra_usd"] * costs.flights_per_year * row["pv_factor"]
    assert extra_pv == pytest.approx(-row["npv_usd"])


def test_zero_cadence_and_zero_discount():
    row = evaluate(
        15000, 80, Costs(flights_per_year=0, fixed_usd_year=1e4, discount=0, downtime_usd=25000)
    )
    assert row["pv_factor"] == 15
    assert row["max_capex_usd"] == -175000
    assert row["required_extra_usd"] is None
    assert row["breakeven_flights_year"] > 0


@pytest.mark.parametrize("offload", [0, -100])
def test_no_finite_cadence_recovers_capital(offload):
    row = evaluate(offload, 0)
    assert row["breakeven_flights_year"] is None
    assert row["required_extra_usd"] > 0


@pytest.mark.parametrize(
    "inputs",
    [
        {"years": 0},
        {"years": 2.5},
        {"discount": -0.1},
        {"lox_usd_kg": float("nan")},
        {"flights_per_year": -1},
    ],
)
def test_invalid_costs(inputs):
    with pytest.raises(ValueError):
        Costs(**inputs)


def test_invalid_usage():
    with pytest.raises(ValueError):
        evaluate(float("inf"), 100)
    with pytest.raises(ValueError):
        evaluate(100, -1)
