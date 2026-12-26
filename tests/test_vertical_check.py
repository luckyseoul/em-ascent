from dataclasses import replace

import pytest

from em_ascent.starship_assist import PITCH_H0, STUDY, simulate
from em_ascent.vertical_check import check


@pytest.mark.parametrize(
    "force,stroke,kg,frozen",
    [
        (5e6, 10, 8770.89, 8801.28),
        (5e6, 40, 15651.10, 15719.82),
        (10e6, 100, 40370.38, 40663.60),
    ],
)
def test_vertical_rejoin_and_frozen_estimate(force, stroke, kg, frozen):
    row = check(force, stroke)
    assert row["offload_kg"] == pytest.approx(kg, abs=0.02)
    assert row["frozen_kg"] == pytest.approx(frozen, abs=0.02)
    assert row["frozen_kg"] == pytest.approx(row["offload_kg"], rel=0.008)
    assert 0 < row["throttle"] < 1
    assert row["lead_s"] > 0
    assert abs(row["dm_kg"]) < 0.01
    assert abs(row["dv_mps"]) < 1e-6


def test_binding_power_cap_and_mass_balance_against_time_integrator():
    row = check(10e6, 100, power_w=100e6)
    assert row["frozen_kg"] is None
    assert row["offload_kg"] == pytest.approx(29619.23, abs=0.1)
    baseline = simulate(gate_m=PITCH_H0, stack=STUDY)
    release = simulate(10e6, 100, row["offload_kg"], gate_m=100, stack=STUDY, power_w=100e6)
    trim_s = baseline["t_gate_s"] - row["lead_s"] - release["t_release_s"]
    saved = STUDY.mdot * (row["lead_s"] + trim_s * (1 - row["throttle"]))
    assert saved == pytest.approx(row["offload_kg"], abs=0.01)


def test_reject_invalid_or_unreachable_gate():
    with pytest.raises(ValueError):
        check(5e6, PITCH_H0)
    with pytest.raises(ValueError):
        check(5e6, 40, power_w=0)
    with pytest.raises(ValueError):
        check(5e6, 40, stack=replace(STUDY, reserve_kg=STUDY.booster_prop_kg - 1))
