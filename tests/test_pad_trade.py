from dataclasses import replace

import pytest

from em_ascent.ascent import atmosphere
from em_ascent.starship_assist import STUDY, propellant_to_match, simulate
from em_ascent.trade import PADS, match

P = {p.name: p for p in PADS}


def test_gate_comparisons_require_a_real_match():
    assert not propellant_to_match(5e6, 40, gate_m=200)["matched"]
    late = propellant_to_match(5e6, 40, gate_m=10000)
    assert late["matched"] and late["event"] == "gate"
    assert late["speed_mps"] == pytest.approx(late["baseline_speed_mps"], abs=1e-4)
    assert late["prop_offload_kg"] == pytest.approx(13800, abs=2)
    with pytest.raises(ValueError):
        propellant_to_match(5e6, 40, gate_m=300000)


def test_release_is_a_boundary_and_cutoff_does_not_burn_reserve():
    full = simulate(5e6, 40, stack=STUDY)
    part = simulate(5e6, 40, gate_m=20, stack=STUDY)
    at = simulate(5e6, 40, gate_m=40, stack=STUDY)
    assert part["t_release_s"] is None
    assert part["work_j"] == pytest.approx(1e8, rel=1e-9)
    assert at["t_release_s"] == pytest.approx(full["t_release_s"], abs=1e-8)
    assert full["impulse_ns"] == pytest.approx(5e6 * full["t_release_s"], rel=1e-9)
    assert full["work_j"] == pytest.approx(2e8, rel=1e-9)
    assert full["prop_burned_kg"] == pytest.approx(3_475_000)
    assert full["mass_kg"] == pytest.approx(2_275_000)
    assert full["peak_w"] == pytest.approx(5e6 * full["v_release_mps"])


def test_atmosphere_decays_and_pressure_does_not_jump_to_zero():
    assert 0 < atmosphere(80000)[1] < atmosphere(40000)[1] / 100
    assert atmosphere(20000)[0] == pytest.approx(atmosphere(19999.99)[0], rel=1e-5)


@pytest.mark.parametrize(
    "name, tonnes", [("ring", 12.661), ("strong", 23.490), ("long", 21.357), ("taper", 31.689)]
)
def test_replay_at_finer_steps(name, tonnes):
    p = P[name]
    out = match(p)
    assert out["offload_kg"] == pytest.approx(tonnes * 1000, abs=1)
    assert out["gross_change_kg"] < 0
    assert out["reserve_added_kg"] == pytest.approx(1000 * 175 / 275)
    assert out["bus_mw"] <= 150.000001
    assert out["work_mj"] <= p.force_mn * p.stroke_m + 1e-6
    assert out["grid_kwh"] * 3.6 * 0.9 * 0.7 == pytest.approx(out["work_mj"])
    flown = simulate(
        p.force_mn * 1e6,
        p.stroke_m,
        out["offload_kg"],
        stack=STUDY,
        hardware_kg=1000,
        extra_reserve_kg=out["reserve_added_kg"],
        power_w=p.limit_w,
        trim_deg=(out["trim1_deg"], out["trim2_deg"]),
        max_step_s=0.4,
        rtol=1e-12,
    )
    base = simulate(stack=STUDY, max_step_s=0.4, rtol=1e-12)
    for key, tol in (("vx_mps", 0.0002), ("vy_mps", 0.0002), ("altitude_m", 0.02)):
        assert flown[key] == pytest.approx(base[key], abs=tol)
    assert flown["downrange_m"] - base["downrange_m"] == pytest.approx(out["dx_m"], abs=0.02)
    assert flown["mass_kg"] - base["mass_kg"] == pytest.approx(1000 + out["reserve_added_kg"])


def test_crossover_and_hardware_infeasibility():
    ring = P["ring"]
    assert match(ring, None, fixed_gross=True)["hardware_kg"] == pytest.approx(2390, abs=1)
    assert match(ring, None)["hardware_kg"] == pytest.approx(2700, abs=1)
    with pytest.raises(ValueError):
        match(ring, 3000)
    with pytest.raises(ValueError):
        replace(ring, drive_eff=0)
    with pytest.raises(ValueError):
        simulate(5e6, 201, stack=STUDY)


def test_flight_hardware_is_charged_for_extra_drag_and_reserve():
    ring = P["ring"]
    nominal = match(ring)
    drag = match(ring, extra_cda_m2=1)
    no_extra_reserve = match(ring, reserve_ratio=0.0)
    assert drag["offload_kg"] < nominal["offload_kg"] < no_extra_reserve["offload_kg"]
    assert drag["offload_kg"] == pytest.approx(10845, abs=1)


def test_negligible_force_cannot_create_tonnes_through_trim():
    one_newton = replace(P["ring"], force_mn=1e-6)
    row = match(one_newton, hardware_kg=0)
    assert row["offload_kg"] < 0.02
    assert max(abs(row["trim1_deg"]), abs(row["trim2_deg"])) < 1e-4
