"""Compare delivered pad impulses at equal cutoff height and velocity vector."""

from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from scipy.optimize import root

from em_ascent.constants import G0
from em_ascent.starship_assist import STUDY, Stack, simulate


@dataclass(frozen=True)
class Pad:
    name: str
    force_mn: float
    stroke_m: float
    bus_limit_mw: float | None = None
    drive_eff: float = 0.70
    charger_eff: float = 0.90

    def __post_init__(self):
        if not (0 < self.drive_eff <= 1 and 0 < self.charger_eff <= 1):
            raise ValueError("efficiencies must be in (0,1]")
        if not (0 < self.stroke_m <= 200 and 0 < self.force_mn < math.inf):
            raise ValueError("positive force and vertical stroke required")
        if self.bus_limit_mw is not None and not 0 < self.bus_limit_mw < math.inf:
            raise ValueError("invalid pulse bus limit")

    @property
    def limit_w(self):
        if self.bus_limit_mw is not None:
            return self.bus_limit_mw * self.drive_eff * 1e6
        return None


PADS = (
    Pad("short", 5, 10, 150),
    Pad("ring", 5, 40, 150),
    Pad("strong", 10, 40, 150),
    Pad("long", 5, 100, 150),
    Pad("flat", 3.2, 100),
    Pad("taper", 10, 100, 150),
    Pad("full", 10, 100),
)


@lru_cache(maxsize=32)
def _baseline(stack, step, rtol):
    return simulate(stack=stack, max_step_s=step, rtol=rtol)


def match(
    pad: Pad,
    hardware_kg: float | None = 1000.0,
    *,
    stack: Stack = STUDY,
    fixed_gross: bool = False,
    reserve_ratio: float | None = None,
    extra_cda_m2: float = 0.0,
    max_step_s: float = 2.0,
    rtol: float = 2e-10,
) -> dict:
    """Solve for offload and two angular corrections. Leave downrange free.

    With hardware_kg=None solve for carried mass at zero offload, or at
    unchanged liftoff mass if fixed_gross=True. These are local crossovers
    on the reported solution branch, not global load limits.
    """
    if hardware_kg is not None and (
        hardware_kg < 0 or not math.isfinite(hardware_kg) or fixed_gross
    ):
        raise ValueError("choose a nonnegative flight mass or solve for a crossover")
    k = stack.reserve_kg / stack.booster_dry_kg if reserve_ratio is None else reserve_ratio
    if not (0 <= k < math.inf):
        raise ValueError("invalid recovery allowance")
    plain = _baseline(stack, max_step_s, rtol)
    force = 1e6 * pad.force_mn

    def masses(z):
        if hardware_kg is None:
            return z * 1000.0, z * 1000.0 if fixed_gross else 0.0
        return hardware_kg, z * 1000.0

    def fly(z, a, b):
        hw, saved = masses(z)
        return simulate(
            force,
            pad.stroke_m,
            saved,
            stack=stack,
            hardware_kg=hw,
            extra_cda_m2=extra_cda_m2,
            extra_reserve_kg=k * hw,
            power_w=pad.limit_w,
            trim_deg=(a, b),
            max_step_s=max_step_s,
            rtol=rtol,
        )

    def errors(row):
        return np.array(
            [
                (row["altitude_m"] - plain["altitude_m"]) / 100,
                row["vx_mps"] - plain["vx_mps"],
                row["vy_mps"] - plain["vy_mps"],
            ]
        )

    def loss(par):
        # Extend the residual locally to help the solver find a boundary.
        # Negative trial masses are never flown or accepted.
        z, a, b = par
        if z < 0:
            low = errors(fly(0, a, b))
            return low + z * (errors(fly(0.1, a, b)) - low) / 0.1
        return errors(fly(z, a, b))

    # Scale unknowns in tonnes and degrees. Only the initial guess uses
    # this impulse approximation. Test the actual residual after re-flying.
    start = fly(0, 0, 0)
    gross_t = start["impulse_ns"] * stack.mdot / (stack.thrust_n - stack.mass_kg * G0) / 1000
    guess = gross_t / 7 if hardware_kg is None else max(0.0, gross_t - 0.007 * hardware_kg)
    hw0 = masses(guess)[0] / 1000
    sol = root(loss, (guess, -0.5 * hw0, 0.5 * hw0), options={"eps": 1e-6, "xtol": 1e-7})
    z, a, b = map(float, sol.x)
    if not np.isfinite(sol.x).all() or z < 0 or max(abs(a), abs(b)) > 6:
        raise ValueError("no accepted nonnegative solution within the steering screen")
    hw, saved = masses(z)
    row = fly(z, a, b)
    dh, dvx, dvy = errors(row)
    if (
        not row["t_release_s"]
        or row["event"] != "cutoff"
        or abs(dh * 100) > 0.02
        or math.hypot(dvx, dvy) > 0.0002
    ):
        raise ValueError("cutoff residual or release check failed")
    bus_mj = row["work_j"] / pad.drive_eff / 1e6
    return {
        "pad": pad.name,
        "hardware_kg": hw,
        "reserve_added_kg": k * hw,
        "offload_kg": saved,
        "gross_change_kg": hw - saved,
        "lead_s": plain["t_gate_s"] - row["t_gate_s"],
        "dx_m": row["downrange_m"] - plain["downrange_m"],
        "dh_m": float(dh * 100),
        "dvx_mps": float(dvx),
        "dvy_mps": float(dvy),
        "trim1_deg": a,
        "trim2_deg": b,
        "release_s": row["t_release_s"],
        "release_mps": row["v_release_mps"],
        "impulse_mns": row["impulse_ns"] / 1e6,
        "work_mj": row["work_j"] / 1e6,
        "peak_mw": row["peak_w"] / 1e6,
        "bus_mw": row["peak_w"] / pad.drive_eff / 1e6,
        "bus_mj": bus_mj,
        "grid_kwh": bus_mj / (3.6 * pad.charger_eff),
    }
