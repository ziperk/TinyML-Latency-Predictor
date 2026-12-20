"""Generate standalone SVG figures from complete, validated TML1 series."""
from collections import Counter
from math import ceil, floor
from xml.sax.saxutils import escape

from control import EXP, RAW
from summary import evaluate, stats

OUT = RAW.parents[1]/"derived"/("us4-"+EXP)
INK, GRID, MUTED = "#122c42", "#dce6ee", "#486477"
COLORS = ("#006e74", "#4759b2", "#b7471c")
LEFT, RIGHT, TOP, BASE = 132, 1128, 152, 526


def label(x, y, value, size=19, color=INK, anchor="middle", bold=False):
    return (f'<text x="{x:.2f}" y="{y:.2f}" font-size="{size}" fill="{color}" '
            f'text-anchor="{anchor}" font-weight="{700 if bold else 400}">'
            f'{escape(str(value))}</text>')


def line(x, y, xx, yy, color=GRID, width=1):
    return (f'<path d="M{x:.2f} {y:.2f}L{xx:.2f} {yy:.2f}" '
            f'stroke="{color}" stroke-width="{width}"/>')


def dot(x, y, color, value, size=6):
    return (f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{size}" fill="{color}">'
            f'<title>{escape(str(value))}</title></circle>')


def frame(number, title, note):
    return ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 660" '
            'width="1200" height="660" font-family="Segoe UI,Arial,sans-serif">',
            f'<title>{escape(title)}</title><rect width="1200" height="660" fill="white"/>',
            label(56, 44, f'ESP32   /   MICRO SPEECH INT8     •     {EXP}', 18, COLORS[0], "start", True),
            label(1140, 44, f'{number:02} / 05', 18, MUTED, "end"),
            label(56, 94, title, 34, INK, "start", True),
            line(56, 592, 1140, 592),
            label(56, 631, note, 18, MUTED, "start")]


def axes(svg, low, high, unit="мкс", count=5):
    step = max(1, ceil((high-low)/count))
    def y(v):
        return BASE-(BASE-TOP)*(v-low)/(step*count)
    for i in range(count+1):
        v = low+i*step
        svg += [line(LEFT, y(v), RIGHT, y(v)), label(LEFT-16, y(v)+6, v, 17, MUTED, "end")]
    svg.append(label(LEFT-16, TOP-23, unit, 16, MUTED, "end"))
    return y


def save(folder, name, svg):
    (folder/(name+".svg")).write_bytes(("\n".join(svg)+"\n</svg>\n").encode())


def render(folder, rows, series):
    folder.mkdir(parents=True, exist_ok=True)
    names = ["№"+r["run"].split("-")[-1] for r in rows]
    low, high = min(map(min, series)), max(map(max, series))
    pad = max(5, ceil((high-low)*.10))
    n = len(series[0])
    svg = frame(1, "Задержка каждого вызова после прогрева",
                "По горизонтали — номер рабочего вызова. Каждая точка соответствует одному Invoke.")
    for i, values in enumerate(series):
        top = TOP+i*142
        svg.append(label(50, top+48, names[i], 20, COLORS[i], "start", True))
        for value, pos in [(high, top), (low, top+92)]:
            svg += [line(206, pos, RIGHT, pos), label(190, pos+6, f"{value} мкс", 15, MUTED, "end")]
        def x(j):
            return 206+(RIGHT-206)*(j-1)/(n-1)
        for j, v in enumerate(values, 1):
            svg.append(dot(x(j), top+92*(high-v)/max(1, high-low), COLORS[i], f"{j} · {v} мкс", 1.4))
    svg += [label(x(j), 565, j, 17) for j in (1, n//4, n//2, 3*n//4, n)]
    save(folder, "sequence", svg)

    width = max(1, ceil((high-low+1)/24))
    origin = floor(low/width)*width
    bins = (high-origin)//width+1
    counts = [Counter((v-origin)//width for v in values) for values in series]
    svg = frame(2, "Распределение задержек внутри серий",
                f"Ширина интервала {width} мкс. Левая граница входит в интервал. По вертикали — число вызовов.")
    y = axes(svg, 0, max(max(c.values()) for c in counts), "вызовы")
    dx = (RIGHT-LEFT)/bins
    for i, c in enumerate(counts):
        svg.append(label(820+i*120, 132, "■ "+names[i], 18, COLORS[i]))
        for j, freq in c.items():
            left = origin+j*width
            svg.append(f'<rect x="{LEFT+(j+i/3)*dx:.2f}" y="{y(freq):.2f}" '
                       f'width="{dx/3:.2f}" height="{BASE-y(freq):.2f}" fill="{COLORS[i]}">'
                       f'<title>{names[i]} · [{left}, {left+width}) мкс · {freq}</title></rect>')
    svg += [label(LEFT+j*dx, 560, origin+j*width, 16) for j in range(0, bins+1, max(1, ceil(bins/7)))]
    save(folder, "histogram", svg)

    figures = [
        ("boxplot", "Разброс задержек после каждого сброса",
         "Прямоугольник — Q25–Q75, тёмная линия — медиана. Усы показывают минимум и максимум."),
        ("quantiles", "Медиана и p95 после каждого сброса",
         "Круг — медиана, ромб — p95. Подписи показывают значения в мкс по рангам 800 и 1520."),
        ("position", "Медиана на первой и второй позициях блока",
         "Слева — первый вызов, справа — второй. По 800 блоков на серию. Δ = первая медиана − вторая."),
    ]
    for number, (filename, title, note) in enumerate(figures, 3):
        svg = frame(number, title, note)
        y = axes(svg, low-pad, high+pad)
        for i, (row, values) in enumerate(zip(rows, series)):
            cx, color = 298+332*i, COLORS[i]
            svg.append(label(cx, 566, names[i], 21, color, bold=True))
            if filename == "boxplot":
                a, b = y(row["q3"]), y(row["q1"])
                svg += [line(cx, y(min(values)), cx, y(max(values)), color, 3),
                        f'<rect x="{cx-68}" y="{a:.2f}" width="136" height="{b-a:.2f}" '
                        f'fill="white" stroke="{color}" stroke-width="3"/>',
                        f'<rect x="{cx-68}" y="{a:.2f}" width="136" height="{b-a:.2f}" '
                        f'fill="{color}" opacity=".18"/>',
                        line(cx-68, y(row["median"]), cx+68, y(row["median"]), INK, 5)]
                for v in (min(values), max(values)):
                    svg.append(line(cx-25, y(v), cx+25, y(v), color, 3))
                svg.append(label(cx, (a+b)/2+6, f'IQR {row["iqr"]}', 17, color))
            elif filename == "quantiles":
                a, b = row["median"], row["p95"]
                svg += [line(cx, y(a), cx, y(b), color, 2),
                        dot(cx, y(a), color, a, 9),
                        f'<path transform="translate({cx} {y(b):.2f})" d="M0 -12L12 0L0 12L-12 0Z" fill="{color}"/>',
                        label(cx+22, y(a)+6, a, 19, INK, "start"),
                        label(cx+22, y(b)+6, b, 19, INK, "start")]
            else:
                a, b = (stats(values[j::2])["median"] for j in (0, 1))
                svg += [line(cx-86, y(a), cx+86, y(b), color, 3),
                        dot(cx-86, y(a), color, a, 8), dot(cx+86, y(b), color, b, 8),
                        label(cx-86, y(a)-16, a), label(cx+86, y(b)+26, b),
                        label(cx, 135, f"Δ {a-b:+} мкс", 18, color, bold=True)]
        save(folder, filename, svg)


if __name__ == "__main__":
    report, values = evaluate()
    if len(values) != 3 or report["failed"] or len(report["attempts"]) != 3 or any(
            error not in ("median spread", "p95 spread") for error in report["errors"]):
        raise SystemExit("Incomplete or invalid control experiment")
    render(OUT, report["series"], values)
    print(OUT)
