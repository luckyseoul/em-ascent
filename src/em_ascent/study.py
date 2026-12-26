"""Regenerate the pad comparison from the repository root, with no network calls."""

from __future__ import annotations

import csv
import itertools
import json
from dataclasses import asdict, replace
from pathlib import Path

from em_ascent.economics import Costs, evaluate
from em_ascent.starship_assist import STUDY, simulate
from em_ascent.trade import PADS, match
from em_ascent.vertical_check import check

PRICES = Costs(usd_kwh=0.0635)
MAIN = ("ring", "taper")


def save(path, rows):
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {key: format(v, ".9g") if isinstance(v, float) else v for key, v in row.items()}
            )


def sensitivity(pad):
    """Sixteen paired stress points, without probability weights."""
    for dry, thrust, reserve, angle in itertools.product(
        (225, 325), (0.95, 1.05), (100, 250), (55, 75)
    ):
        stack = replace(
            STUDY,
            booster_dry_kg=dry * 1000,
            reserve_kg=reserve * 1000,
            thrust_n=STUDY.thrust_n * thrust,
            pitch_end_deg=angle,
        )
        inputs = {
            "pad": pad.name,
            "dry_t": dry,
            "thrust_scale": thrust,
            "reserve_t": reserve,
            "end_deg": angle,
        }
        try:
            result = match(pad, stack=stack)
        except ValueError as exc:
            yield dict(**inputs, status=str(exc), offload_kg=None, dx_m=None)
        else:
            yield dict(
                **inputs, status="matched", offload_kg=result["offload_kg"], dx_m=result["dx_m"]
            )


def costs_and_power(directory):
    """Expose downtime and recurring costs independently of commodity prices."""
    scenarios = []
    for p in PADS:
        if p.name not in MAIN:
            continue
        for efficiency in (0.5, 0.7, 0.85):
            flight = match(replace(p, drive_eff=efficiency))
            for scale in (0.5, 1.0, 2.0):
                for service in (False, True):
                    costs = replace(
                        PRICES,
                        flights_per_year=100,
                        lox_usd_kg=PRICES.lox_usd_kg * scale,
                        ch4_usd_kg=PRICES.ch4_usd_kg * scale,
                        fixed_usd_year=100000 if service else 0,
                        variable_usd=500 if service else 0,
                        downtime_usd=500000 if service and p.name == "ring" else 0,
                    )
                    money = evaluate(flight["offload_kg"], flight["grid_kwh"], costs)
                    scenarios.append(
                        dict(
                            pad=p.name,
                            drive_eff=efficiency,
                            price_scale=scale,
                            service=service,
                            offload_kg=flight["offload_kg"],
                            grid_kwh=flight["grid_kwh"],
                            **asdict(costs),
                            **money,
                        )
                    )
    save(directory / "cost_cases.csv", scenarios)


def paired(directory, flights):
    """Compare adding a short or long guide to otherwise required facilities."""
    from scipy.optimize import brentq

    def primary(name):
        return next(r for r in flights if r["pad"] == name and r["hardware_kg"] == 1000)

    def margin(r):
        return evaluate(r["offload_kg"], r["grid_kwh"], PRICES)["margin_usd"]

    ring = primary("ring")
    new = primary("taper")
    taper = next(p for p in PADS if p.name == "taper")
    equal_power = match(replace(taper, bus_limit_mw=ring["bus_mw"]))
    upper = max(r["hardware_kg"] for r in flights if r["pad"] == "taper")
    equal_value = brentq(lambda hw: margin(match(taper, hw)) - margin(ring), 0, upper, xtol=0.05)
    compact = primary("strong")
    equal_compact = brentq(
        lambda hw: margin(match(taper, hw)) - margin(compact), 0, upper, xtol=0.05
    )
    extra = margin(new) - margin(ring)
    rows = []
    for n in (25, 100, 456):
        pv = evaluate(0, 0, PRICES)["pv_factor"]
        rows.append(
            {
                "flights_year": n,
                "extra_margin_usd": extra,
                "extra_capital_usd": extra * n * pv,
                "extension_capital_usd": (margin(new) - margin(compact)) * n * pv,
                "new_hardware_at_compact_margin_kg": equal_compact,
                "equal_power_mw": ring["bus_mw"],
                "equal_power_new_kg": equal_power["offload_kg"],
                "new_hardware_at_equal_margin_kg": equal_value,
            }
        )
    save(directory / "paired.csv", rows)


def run(directory=Path("data/pad")):
    directory.mkdir(parents=True, exist_ok=True)
    inputs = {
        "stack": asdict(STUDY),
        "pads": [asdict(p) for p in PADS],
        "prices": asdict(PRICES),
        "baseline": simulate(stack=STUDY),
    }
    (directory / "inputs.json").write_text(json.dumps(inputs, indent=2) + "\n")
    flights, limits, checks, stresses, values = [], [], [], [], []
    for pad in PADS:
        print("Solving", pad.name, flush=True)
        zero = match(pad, None)
        gross = match(pad, None, fixed_gross=True)
        limits.append(
            {
                "pad": pad.name,
                "zero_offload_kg": zero["hardware_kg"],
                "same_gross_kg": gross["hardware_kg"],
            }
        )
        # No extrapolation past the local zero-offload crossing.
        masses = [0, 500, 1000]
        if pad.name in (*MAIN, "strong"):
            masses += list(range(1500, int(zero["hardware_kg"]), 500))
        for hw in masses:
            row = match(pad, hw)
            flights.append(row)
            if hw != 1000:
                continue
            for n in (25, 100, 456):
                costs = replace(PRICES, flights_per_year=n)
                values.append(
                    dict(
                        pad=pad.name,
                        flights_year=n,
                        **evaluate(row["offload_kg"], row["grid_kwh"], costs),
                    )
                )
            tighter = match(pad, hw, max_step_s=0.5, rtol=2e-12)
            # The vertical check is a different, zero-hardware flight policy.
            vertical = check(pad.force_mn * 1e6, pad.stroke_m, pad.limit_w)
            checks.append(
                dict(
                    pad=pad.name,
                    refinement_delta_kg=tighter["offload_kg"] - row["offload_kg"],
                    **{"vertical_" + k: v for k, v in vertical.items()},
                )
            )
        if pad.name in MAIN:
            stresses.extend(sensitivity(pad))
    drag = [
        dict(extra_cda_m2=area, **match(p, extra_cda_m2=area))
        for p in PADS
        if p.name in (*MAIN, "strong")
        for area in (0.5, 1.0, 2.0, 4.0)
    ]
    save(directory / "drag.csv", drag)
    paired(directory, flights)
    costs_and_power(directory)
    for stem, rows in (
        ("flights", flights),
        ("limits", limits),
        ("checks", checks),
        ("sensitivity", stresses),
        ("economics", values),
    ):
        save(directory / (stem + ".csv"), rows)


if __name__ == "__main__":
    run()
