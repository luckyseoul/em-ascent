"""Planar booster model with a separate, event-terminated assist phase.

The historical API defaults to the original 5,300 t comparison. The decision
study passes STUDY explicitly. All simulation inputs use SI units.
"""

from __future__ import annotations

import json
import math
import multiprocessing as mp
import os
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import brentq

from em_ascent.ascent import atmosphere
from em_ascent.constants import G0, P0
from em_ascent.economics import OF

GLOW_KG = 5_300_000.0  # legacy comparison only
BOOSTER_PROP_KG = 3_650_000.0
THRUST_SL_N = 80.8e6
ISP_SL_S = 327.0
ISP_VAC_S = 350.0
DIAMETER_M = 9.0
CD = 0.45
GATE_M = 10_000.0
PITCH_H0 = 200.0
PITCH_H1 = 8_000.0
PITCH_END_DEG = 65.0
MDOT = THRUST_SL_N / (ISP_SL_S * G0)
AREA = math.pi * 0.25 * DIAMETER_M * DIAMETER_M


@dataclass(frozen=True)
class Stack:
    """Full propellant, no assist hardware. Defaults are study assumptions."""

    booster_dry_kg: float = 275_000
    ship_dry_kg: float = 125_000
    payload_kg: float = 100_000
    ship_prop_kg: float = 1_600_000
    booster_prop_kg: float = BOOSTER_PROP_KG
    reserve_kg: float = 175_000
    thrust_n: float = THRUST_SL_N
    isp_sl_s: float = ISP_SL_S
    isp_vac_s: float = ISP_VAC_S
    pitch_end_deg: float = PITCH_END_DEG
    cd: float = CD

    def __post_init__(self):
        if not all(math.isfinite(v) and v >= 0 for v in vars(self).values()):
            raise ValueError("stack inputs must be finite and nonnegative")
        if not (
            self.booster_dry_kg
            and self.reserve_kg < self.booster_prop_kg
            and self.thrust_n > self.mass_kg * G0
            and self.isp_sl_s > 0
            and self.isp_vac_s >= self.isp_sl_s
            and 0 < self.pitch_end_deg <= 90
        ):
            raise ValueError("invalid stack, propulsion or pitch")

    @property
    def mass_kg(self):
        return (
            self.booster_dry_kg
            + self.ship_dry_kg
            + self.payload_kg
            + self.ship_prop_kg
            + self.booster_prop_kg
        )

    @property
    def mdot(self):
        return self.thrust_n / (self.isp_sl_s * G0)


STUDY = Stack()
# Only the aggregate matters here. Leave the old 50 t remainder unallocated.
LEGACY = Stack(booster_dry_kg=50_000, ship_dry_kg=0, payload_kg=0, reserve_kg=0)


def pitch_deg(height_m: float, end_deg: float = PITCH_END_DEG) -> float:
    """Commanded thrust elevation, distinct from velocity direction."""
    frac = (height_m - PITCH_H0) / (PITCH_H1 - PITCH_H0)
    return 90.0 + min(1.0, max(0.0, frac)) * (end_deg - 90.0)


def simulate(
    assist_n: float = 0.0,
    stroke_m: float = 0.0,
    prop_offload_kg: float = 0.0,
    gate_m: float | None = None,
    sample_s: float | None = None,
    *,
    stack: Stack = LEGACY,
    hardware_kg: float = 0.0,
    extra_reserve_kg: float = 0.0,
    extra_cda_m2: float = 0.0,
    power_w: float | None = None,
    trim_deg: tuple[float, float] = (0.0, 0.0),
    max_step_s: float = 2.0,
    rtol: float = 2e-10,
) -> dict:
    """Stop at ascent cutoff or the requested rising gate, whichever comes first.

    power_w limits *mechanical* output. Offload is total propellant left on
    the ground. Additional reserve stays aboard at cutoff. No engine ramp.
    """
    if not all(
        math.isfinite(v) and v >= 0
        for v in (assist_n, stroke_m, hardware_kg, extra_reserve_kg, extra_cda_m2, prop_offload_kg)
    ):
        raise ValueError("distances, forces and masses must be finite and nonnegative")
    positive = [max_step_s, rtol]
    positive.extend(x for x in (power_w, sample_s, gate_m) if x is not None)
    if not all(math.isfinite(v) and v > 0 for v in positive):
        raise ValueError("power limit, gate, time steps and tolerance must be positive")
    if stroke_m > PITCH_H0 or bool(assist_n) != bool(stroke_m):
        raise ValueError("use force and stroke together, within the vertical segment")
    if len(trim_deg) != 2 or not all(math.isfinite(a) for a in trim_deg):
        raise ValueError("supply two finite steering corrections")
    mdot = stack.mdot
    burn = stack.booster_prop_kg - stack.reserve_kg - extra_reserve_kg - prop_offload_kg
    m0 = stack.mass_kg + hardware_kg - prop_offload_kg
    if burn <= 0 or m0 * G0 >= stack.thrust_n:
        raise ValueError("insufficient ascent propellant or unassisted thrust")
    cutoff_s = burn / mdot
    thrust_gain = mdot * G0 * (stack.isp_vac_s - stack.isp_sl_s)
    drag_coeff = 0.5 * (stack.cd * AREA + extra_cda_m2)

    def rhs(t, y, pushing):
        _, h, vx, vy, _, _ = y
        mass = m0 - mdot * t
        pressure, rho = atmosphere(h)
        thrust = stack.thrust_n + thrust_gain * (1 - pressure / P0)
        elevation = pitch_deg(h, stack.pitch_end_deg)
        # Trim after the original turn. Both lobes and their slopes vanish
        # at the band edges. Zero trim recovers the fixed command schedule.
        if PITCH_H1 < h < 80_000:
            if h < 35_000:
                u, amplitude = (h - PITCH_H1) / (35_000 - PITCH_H1), trim_deg[0]
            else:
                u, amplitude = (h - 35_000) / 45_000, trim_deg[1]
            elevation += amplitude * math.sin(math.pi * u) ** 2
        angle = math.radians(elevation)
        drag = drag_coeff * rho * math.hypot(vx, vy)
        push = assist_n if pushing else 0.0
        if power_w is not None and vy > 0:
            push = min(push, power_w / vy)
        ax = (thrust * math.cos(angle) - drag * vx) / mass
        ay = (thrust * math.sin(angle) + push - drag * vy) / mass - G0
        return vx, vy, ax, ay, push, push * vy

    def crossing(height):
        def event(t, y):
            return y[1] - height

        event.terminal = True
        event.direction = 1
        return event

    def integrate(t, state, pushing, target):
        sol = solve_ivp(
            lambda t, y: rhs(t, y, pushing),
            (t, cutoff_s),
            state,
            events=crossing(target) if target is not None else None,
            method="DOP853",
            rtol=rtol,
            atol=rtol,
            max_step=max_step_s,
            dense_output=sample_s is not None,
        )
        if not sol.success:
            raise RuntimeError(sol.message)
        return sol

    pieces = []
    t, state = 0.0, np.zeros(6)
    release_s = release_speed = None
    reached_gate = False
    if assist_n:
        early_gate = gate_m is not None and gate_m < stroke_m
        sol = integrate(t, state, True, gate_m if early_gate else stroke_m)
        pieces.append(sol)
        t, state = sol.t[-1], sol.y[:, -1]
        if sol.status == 1:
            reached_gate = early_gate or gate_m == stroke_m
            if not early_gate:
                release_s, release_speed = float(t), float(state[3])
    if t < cutoff_s and not reached_gate:
        sol = integrate(t, state, False, gate_m)
        pieces.append(sol)
        reached_gate = sol.status == 1
        t, state = sol.t[-1], sol.y[:, -1]

    x, h, vx, vy, impulse, work = map(float, state)
    peak = assist_n * (release_speed if release_speed is not None else vy)
    trace = None
    if sample_s is not None:
        ts = np.arange(0.0, t, sample_s)
        st = np.empty((6, len(ts)))
        for sol in pieces:
            mask = (ts >= sol.t[0]) & (ts <= sol.t[-1])
            st[:, mask] = sol.sol(ts[mask])
        trace = {"t": ts, "h": st[1], "v": np.hypot(st[2], st[3])}
    return {
        "event": "gate" if reached_gate else "cutoff",
        "t_gate_s": float(t),
        "speed_mps": math.hypot(vx, vy),
        "altitude_m": h,
        "downrange_m": x,
        "vx_mps": vx,
        "vy_mps": vy,
        "mass_kg": float(m0 - mdot * t),
        "prop_burned_kg": float(mdot * t),
        "prop_offload_kg": prop_offload_kg,
        "t_release_s": release_s,
        "v_release_mps": release_speed,
        "impulse_ns": impulse,
        "work_j": work,
        "peak_w": min(peak, power_w) if power_w is not None else peak,
        "liftoff_tw": (stack.thrust_n + assist_n) / (m0 * G0),
        "trace": trace,
    }


def propellant_to_match(
    assist_n: float,
    stroke_m: float,
    gate_m: float | None = None,
    *,
    stack: Stack = LEGACY,
    **kwargs,
) -> dict:
    """Speed-only comparison. Require a bracket and the same terminal event."""
    baseline = simulate(gate_m=gate_m, stack=stack)
    target = baseline["speed_mps"]
    expected = "cutoff" if gate_m is None else "gate"
    if baseline["event"] != expected:
        raise ValueError("unassisted flight did not reach the gate")

    def fly(kg):
        return simulate(assist_n, stroke_m, kg, gate_m, stack=stack, **kwargs)

    def residual(kg):
        row = fly(kg)
        if row["event"] != expected:
            raise ValueError("comparison did not reach the same event")
        return row["speed_mps"] - target

    full = fly(0.0)
    found = None
    if full["event"] == expected:
        f0 = full["speed_mps"] - target
        if abs(f0) <= 1e-8:
            found = 0.0
        else:
            usable = stack.booster_prop_kg - stack.reserve_kg - kwargs.get("extra_reserve_kg", 0.0)
            for upper in (200_000.0, 800_000.0):
                hi = min(upper, 0.999 * usable)
                trial = fly(hi)
                if trial["event"] != expected:
                    break
                if f0 * (trial["speed_mps"] - target) <= 0.0:
                    found = brentq(residual, 0.0, hi, xtol=0.001)
                    break
    flown = fly(found) if found is not None else full
    matched = found is not None and abs(flown["speed_mps"] - target) < 1e-4
    return {
        **flown,
        "assist_n": assist_n,
        "stroke_m": stroke_m,
        "baseline_speed_mps": target,
        "baseline_t_gate_s": baseline["t_gate_s"],
        "matched": matched,
        "lox_t": (found or 0.0) / 1000 * OF / (1 + OF),
        "ch4_t": (found or 0.0) / 1000 / (1 + OF),
    }


def _worker(job: tuple[float, float]) -> dict:
    force, stroke = job
    row = propellant_to_match(force, stroke)
    row["assist_mn"] = force / 1e6
    return row


def default_workers() -> int:
    n = os.cpu_count() or 2
    return max(1, n - 2)


def run_grid(workers: int | None = None) -> list[dict]:
    """Independent liftoff cases. One trajectory each, so this is a process pool."""
    forces = (2.5e6, 5.0e6, 8.0e6, 10.0e6, 15.0e6)
    strokes = (10.0, 20.0, 40.0, 60.0, 100.0)
    jobs = [(f, s) for f in forces for s in strokes]
    n = default_workers() if workers is None else workers
    # Each integration is one ODE. The grid is independent, so fan out.
    # Fork, not forkserver: the jobs are functions in this module, and a
    # forkserver has nothing to import when the driver is stdin.
    ctx = mp.get_context("fork")
    with ProcessPoolExecutor(max_workers=min(n, len(jobs)), mp_context=ctx) as pool:
        rows = list(pool.map(_worker, jobs))
    rows.sort(key=lambda r: (r["assist_mn"], r["stroke_m"]))
    return rows


def write_grid(path: Path | None = None, workers: int | None = None) -> list[dict]:
    rows = run_grid(workers)
    slim = []
    for row in rows:
        slim.append(
            {
                "assist_mn": row["assist_mn"],
                "stroke_m": row["stroke_m"],
                "offload_t": round(row["prop_offload_kg"] / 1000.0, 2),
                "lox_t": round(row.get("lox_t", 0.0), 2),
                "ch4_t": round(row.get("ch4_t", 0.0), 2),
                "v_release_mps": None
                if row["v_release_mps"] is None
                else round(row["v_release_mps"], 2),
                "t_release_s": None if row["t_release_s"] is None else round(row["t_release_s"], 2),
                "meco_mps": round(row["speed_mps"], 1),
                "matched": row["matched"],
            }
        )
    dest = path or Path(__file__).resolve().parents[2] / "data" / "starship_assist_grid.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(slim, indent=2) + "\n")
    return slim


if __name__ == "__main__":
    found = write_grid()
    for row in found:
        print(
            f"{row['assist_mn']:5.1f} MN  {row['stroke_m']:5.0f} m  "
            f"{row['offload_t']:6.2f} t  release {row['v_release_mps']} m/s"
        )
