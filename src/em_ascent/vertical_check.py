"""Independent equal-state check before pitch, with no added flight hardware."""

import math

from scipy.integrate import solve_ivp
from scipy.optimize import root

from em_ascent.ascent import atmosphere
from em_ascent.constants import G0, P0
from em_ascent.starship_assist import AREA, PITCH_H0, STUDY, Stack


def _frozen(force, stroke, stack):
    """Constant mass in the dynamics, no drag. Equal work fixes the throttle."""
    a = stack.thrust_n / stack.mass_kg - G0
    remaining = PITCH_H0 - stroke
    v_gate = math.sqrt(2 * PITCH_H0 * a)
    v_exit = math.sqrt(2 * stroke * (a + force / stack.mass_kg))
    u = 1 - force * stroke / (stack.thrust_n * remaining)
    seconds = 2 * PITCH_H0 / v_gate - 2 * stroke / v_exit - u * 2 * remaining / (v_exit + v_gate)
    return stack.mdot * seconds, u


def check(
    assist_n: float, stroke_m: float, power_w: float | None = None, stack: Stack = STUDY
) -> dict:
    """Match baseline mass and speed at 200 m, before any horizontal motion.

    Full thrust through release, then scale thrust and mass flow together
    until the gate. Both flights resume full thrust there. The remaining
    autonomous trajectories agree up to a time shift. This presumes ideal
    throttle response and no change to the airborne vehicle.
    """
    if not (math.isfinite(assist_n) and assist_n > 0 and 0 < stroke_m < PITCH_H0):
        raise ValueError("positive force and stroke below the pitch gate required")
    if power_w is not None and not (math.isfinite(power_w) and power_w > 0):
        raise ValueError("mechanical power limit must be finite and positive")

    gain = stack.mdot * G0 * (stack.isp_vac_s - stack.isp_sl_s)
    floor = stack.mass_kg - stack.booster_prop_kg + stack.reserve_kg

    def phase(state, start, end, force, throttle):
        # Use z = sqrt(height) instead of time. At rest h ~ a*t²/2.
        def derivative(z, y):
            v, mass, _ = y
            pressure, rho = atmosphere(z * z)
            thrust = stack.thrust_n + gain * (1 - pressure / P0)
            push = min(force, power_w / v) if power_w is not None and v > 0 else force
            drag = 0.5 * stack.cd * AREA * rho * v * v
            a = (throttle * thrust + push - drag) / mass - G0
            dt = 2 * z / v if z else math.sqrt(2 / a)
            return a * dt, -throttle * stack.mdot * dt, dt

        sol = solve_ivp(
            derivative,
            (math.sqrt(start), math.sqrt(end)),
            state,
            method="DOP853",
            rtol=1e-11,
            atol=1e-11,
        )
        if not sol.success or sol.y[0, -1] <= 0 or sol.y[1, -1] <= floor:
            raise ValueError("vertical gate unreachable before cutoff")
        return sol.y[:, -1]

    baseline = phase((0.0, stack.mass_kg, 0.0), 0.0, PITCH_H0, 0.0, 1.0)
    frozen_kg, u = _frozen(assist_n, stroke_m, stack)

    def fly(tonnes, reduction_pct):
        initial = (0.0, stack.mass_kg - 1000 * tonnes, 0.0)
        release = phase(initial, 0.0, stroke_m, assist_n, 1.0)
        return phase(release, stroke_m, PITCH_H0, 0.0, 1 - reduction_pct / 100)

    def residual(x):
        dv, dm, _ = fly(*x) - baseline
        return dv, dm / 1000

    fit = root(residual, [frozen_kg / 1000, 100 * (1 - u)], options={"eps": 1e-9})
    kg, throttle = float(fit.x[0] * 1000), float(1 - fit.x[1] / 100)
    dv, dm, dt = map(float, fly(*fit.x) - baseline)
    if not (fit.success and 0 < throttle <= 1 and kg > 0 and abs(dv) < 1e-6 and abs(dm) < 0.01):
        raise RuntimeError("no converged, physical equal-state solution")
    return {
        "offload_kg": kg,
        "throttle": throttle,
        "lead_s": -dt,
        "dv_mps": dv,
        "dm_kg": dm,
        "frozen_kg": frozen_kg if power_w is None else None,
    }
