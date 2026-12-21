"""Reproduce a pilot summary and chart without opening a device."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from protocol import LEVELS, ROOT, replay, require


def q(values, p=50):
    return sorted(values)[(len(values)*p-1)//100]


def describe(samples, budget):
    result = {}
    for name in LEVELS:
        group = [s for s in samples if s["profile"] == name]
        x = [s["elapsed_us"] for s in group]
        single, double = (q([s["elapsed_us"] for s in group if s["reads"] == k]) for k in (1, 2))
        result[name] = dict(n=len(x), median_us=q(x), p95_us=q(x, 95),
                            iqr_us=q(x, 75)-q(x, 25), max_us=max(x),
                            over=None if budget is None else sum(v > budget for v in x)/len(x),
                            pre_pct=q([s["before_pct"] for s in group]),
                            during_pct=q([s["diagnostic_pct"] for s in group]),
                            double_minus_single_us=double-single)
    return result


def distinct(summary):
    for key in ("pre_pct", "during_pct"):
        v = {k: row[key] for k, row in summary.items()}
        if v["control"] != 0 or v["constant"] <= 0 or v["high"]-max(v["low1"], v["low2"]) < 10:
            return False
    return True


def render(samples):
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1160" height="700" '
           'viewBox="0 0 1160 700" font-family="Segoe UI,Arial" fill="#15354b">',
           '<rect width="1160" height="700" fill="white"/>']
    def text(x, y, value, size=17, anchor="middle"):
        svg.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}">{value}</text>')
    def line(x, y, x2, y2, color="#d3e2e8"):
        svg.append(f'<path d="M{x} {y} L{x2} {y2}" stroke="{color}"/>')
    text(64, 48, "ESP32   /   Задержка и активность конкурента", 30, "start")
    text(64, 83, "Вверху — время Invoke, мс. Внизу — доля процессорного времени, %.", 19, "start")
    for p, name in enumerate(LEVELS):
        left = 96+p*202
        if p%2 == 0:
            svg.append(f'<rect x="{left}" y="132" width="202" height="470" fill="#f3f8fa"/>')
        line(left, 132, left, 602)
        text(left+101, 122, name, 19)
    line(1106, 132, 1106, 602)
    top = max(s["elapsed_us"] for s in samples)
    limits = [(350, 200, ((top+99999)//100000)*100, 5), (600, 200, 100, 4)]
    for base, height, limit, intervals in limits:
        for i in range(intervals+1):
            y = base-height*i/intervals
            line(96, y, 1106, y)
            text(80, y+5, f"{limit*i/intervals:g}", 16, "end")
    for k, color, panel in (("elapsed_us", "#005974", 0), ("before_pct", "#9d3e13", 1),
                            ("diagnostic_pct", "#5342bc", 1)):
        base, height, limit, _ = limits[panel]
        pts = []
        for j, s in enumerate(samples):
            x = 96+(j+.5)*1010/len(samples)
            v = s[k]/1000 if k == "elapsed_us" else s[k]
            y = base-height*v/limit
            pts.append(f"{x:.2f},{y:.2f}")
            svg.append(f'<circle cx="{x}" cy="{y:.2f}" r="4" fill="{color}">'
                       f'<title>№{s["seq"]} · {k} = {s[k]:.3f}</title></circle>')
            if panel == 0 and j%2 == 0:
                text(x, 626, s["seq"], 15)
        svg.append(f'<polyline points="{" ".join(pts)}" fill="none" stroke="{color}" stroke-width="2"/>')
    text(96, 674, "Номер вызова · прогрев пропущен", 17, "start")
    for x, color, name in [(535, "#9d3e13", "До вызова"), (763, "#5342bc", "Во время · диагностика")]:
        svg.append(f'<rect x="{x}" y="659" width="16" height="16" fill="{color}"/>')
        text(x+24, 674, name, 17, "start")
    return "\n".join(svg+["</svg>", ""])


def publish(folder):
    meta = json.loads((folder/"manifest.json").read_bytes())
    raw = (folder/"serial.log").read_bytes()
    require(meta["status"] == "complete" and meta["sha256"] == sha256(raw).hexdigest(),
            "incomplete or modified")
    require(meta["series"] == folder.name and meta["exp"] == folder.parent.name, "wrong folder")
    samples, costs = replay(raw, meta)
    result = describe(samples, meta["budget_us"])
    summary = dict(series=meta["series"], source=meta["sha256"], budget_us=meta["budget_us"],
                   profiles=result, costs=costs, distinct=distinct(result))
    out = ROOT/"data/derived"/meta["exp"]/meta["series"]
    out.mkdir(exist_ok=True, parents=True)
    for name, body in (("summary.json", json.dumps(summary, indent=2, sort_keys=True)+"\n"),
                       ("activity.svg", render(samples))):
        path = out/name
        if path.exists():
            require(path.read_bytes() == body.encode(), "derived version changed")
        else:
            with path.open("xb") as file:
                file.write(body.encode())
    print(out, "distinct =", summary["distinct"])
    require(summary["distinct"], "activity separation failed")


if __name__ == "__main__":
    publish(Path(sys.argv[1]))
