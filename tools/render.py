"""Build the README plots and an offline, self-contained decision calculator."""

import csv
import json
from html import escape
from pathlib import Path

from em_ascent.starship_assist import STUDY, simulate
from em_ascent.trade import PADS

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "pad"
FIG = ROOT / "docs" / "figures"
INK, PAPER, MUTED, RULE = "#112e3a", "#f7f7f1", "#476370", "#cfdad9"
TEAL, ORANGE, GREY = "#00766e", "#b84b23", "#7e969e"


def rows(name):
    def parse(x):
        try:
            return float(x)
        except ValueError:
            return x

    with (DATA / (name + ".csv")).open() as f:
        return [{k: parse(v) for k, v in r.items()} for r in csv.DictReader(f)]


def label(x, y, s, size=19, color=INK, weight=400, align="start"):
    return (
        f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" '
        f'font-weight="{weight}" text-anchor="{align}">{escape(s)}</text>'
    )


def line(x, y, x2, y2, color=RULE, width=1):
    return f'<path d="M{x} {y} L{x2} {y2}" stroke="{color}" stroke-width="{width}"/>'


def canvas(height, title, body, path):
    markup = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1120 {height}" '
        f'font-family="Arial, Helvetica, sans-serif" role="img">\n'
        f"<title>{escape(title)}</title>\n"
        f'<rect width="1120" height="{height}" fill="{PAPER}"/>\n' + "\n".join(body) + "\n</svg>\n"
    )
    (FIG / path).write_text(markup, encoding="utf-8")


def comparison(flights):
    title = "What a 150 MW limit buys"
    body = [
        label(42, 45, "EM ASCENT    /    BOOSTER CUTOFF", 16, TEAL, 700),
        label(42, 98, title, 40, INK, 700),
        label(
            42,
            135,
            "Same payload, cutoff altitude and velocity vector. Each booster carries 1 t of added hardware.",
            21,
            MUTED,
        ),
        label(42, 194, "PEAK FORCE × STROKE", 15, MUTED, 700),
        label(314, 194, "PROPELLANT LEFT ON THE GROUND", 15, MUTED, 700),
        label(916, 194, "GRID ENERGY", 15, MUTED, 700, "end"),
        label(1078, 194, "MAX. PREMIUM", 15, MUTED, 700, "end"),
        line(42, 208, 1078, 208),
    ]
    costs = {r["pad"]: r for r in rows("economics") if r["flights_year"] == 100}
    for i, (key, name, color) in enumerate(
        [
            ("short", "5 MN × 10 m", GREY),
            ("ring", "5 MN × 40 m", ORANGE),
            ("long", "5 MN × 100 m", GREY),
            ("strong", "10 MN × 40 m", TEAL),
            ("taper", "10 MN × 100 m", TEAL),
        ]
    ):
        y = 250 + 60 * i
        f = flights[key]
        tonnes = f["offload_kg"] / 1000
        width = tonnes * 11.95
        body.extend(
            [
                label(42, y, name, 23, INK, 600),
                f'<rect x="314" y="{y - 19}" width="{width:.2f}" height="21" fill="{color}"/>',
                label(round(328 + width), y, f"{tonnes:.1f} t", 21, INK, 700),
                label(916, y, f"{f['grid_kwh']:.0f} kWh", 21, MUTED, 400, "end"),
                label(1078, y, f"${costs[key]['max_capex_usd'] / 1e6:.2f}M", 22, INK, 700, "end"),
            ]
        )
    body.extend(
        [
            line(42, 521, 1078, 521),
            label(
                42,
                558,
                "Maximum premium assumes 100 assists per year for 15 years at 8% real discount.",
                19,
                INK,
                600,
            ),
            label(
                42,
                589,
                "Illustrative propellant prices. Includes charging energy. Excludes upkeep, outages and added drag.",
                19,
                MUTED,
            ),
        ]
    )
    canvas(620, title, body, "pad-trade.svg")


def pulse(flights):
    title = "Force falls as speed rises"
    body = [
        label(42, 59, title, 34, INK, 700),
        label(
            42,
            98,
            "The 10 MN drive reaches its 150 MW bus limit at 10.5 m/s. After that, force decreases as 1 / speed.",
            20,
            MUTED,
        ),
    ]
    for j, (name, limit) in enumerate([("Delivered force  /  MN", 10), ("Pulse bus  /  MW", 150)]):
        x0 = 94 + 545 * j
        body.append(label(x0, 156, name, 20, INK, 700))
        for tick in (0, 0.5, 1):
            y = 390 - int(200 * tick)
            body += [
                line(x0, y, x0 + 420, y),
                label(x0 - 12, y + 6, f"{limit * tick:g}", 17, MUTED, 400, "end"),
            ]
        for h in range(0, 101, 20):
            body.append(label(x0 + 4.2 * h, 420, str(h), 17, MUTED, 400, "middle"))
        for key, color in [("taper", TEAL), ("ring", ORANGE)]:
            p = next(p for p in PADS if p.name == key)
            r = flights[key]
            run = simulate(
                p.force_mn * 1e6,
                p.stroke_m,
                r["offload_kg"],
                gate_m=p.stroke_m,
                stack=STUDY,
                hardware_kg=r["hardware_kg"],
                power_w=p.limit_w,
                extra_reserve_kg=r["reserve_added_kg"],
                sample_s=0.05,
            )
            pts = []
            for h, v in [
                *zip(run["trace"]["h"], run["trace"]["v"]),
                (p.stroke_m, r["release_mps"]),
            ]:
                force = min(p.force_mn, p.limit_w / 1e6 / v) if v else p.force_mn
                value = force * v / p.drive_eff if j else force
                pts.append(f"{x0 + 4.2 * h:.2f},{390 - 200 * value / limit:.2f}")
            body += [
                f'<polyline points="{" ".join(pts)}" fill="none" stroke="{color}" stroke-width="4"/>',
                f'<circle cx="{pts[-1].split(",")[0]}" cy="{pts[-1].split(",")[1]}" r="6" fill="{color}"/>',
            ]
    body += [
        label(570, 458, "Height above the mount (m)", 19, MUTED, 400, "middle"),
        line(95, 500, 130, 500, ORANGE, 5),
        label(145, 506, "40 m retrofit", 19, INK, 600),
        line(365, 500, 400, 500, TEAL, 5),
        label(415, 506, "100 m new pad", 19, INK, 600),
        label(1060, 506, "Dots mark release  ·  70% drive efficiency", 17, MUTED, 400, "end"),
    ]
    canvas(540, title, body, "pad-pulse.svg")


if __name__ == "__main__":
    FIG.mkdir(exist_ok=True, parents=True)
    table = rows("flights")
    main = {r["pad"]: r for r in table if r["hardware_kg"] == 1000}
    comparison(main)
    pulse(main)
    payload = {
        "flights": table,
        "limits": rows("limits"),
        "inputs": json.loads((DATA / "inputs.json").read_text()),
    }
    template = (ROOT / "tools" / "review.html.in").read_text(encoding="utf-8")
    out = ROOT / "outputs" / "EM-Ascent.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text(
        template.replace("__MODEL__", json.dumps(payload, separators=(",", ":"))), encoding="utf-8"
    )
    print(out)
