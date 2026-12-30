"""Render campaign plots as self-contained, vector SVG files."""

from argparse import ArgumentParser
from collections import defaultdict
from fractions import Fraction
from html import escape
import json
from math import log10
from pathlib import Path
from statistics import median


def render(path, title, x_label, y_label, points, *, log=False):
    series=defaultdict(list)
    for series_id,x,y in points:
        if y is not None and (not log or y>0):
            series[series_id].append((x,log10(y) if log else y))
    if not series:
        return
    pixels=["<svg xmlns='http://www.w3.org/2000/svg' width='920' height='510' viewBox='0 0 920 510'>",
            "<rect width='920' height='510' fill='white'/>",
            "<g font-family='Arial, sans-serif' fill='#17283a'>"]
    def label(x,y,value,size=13):
        pixels.append(f"<text x='{x}' y='{y}' font-size='{size}'>{escape(str(value))}</text>")
    label(30,36,title,24)
    all_points=[point for group in series.values() for point in group]
    xmin,xmax=min(x for x,y in all_points),max(x for x,y in all_points)
    ymin,ymax=min(y for x,y in all_points),max(y for x,y in all_points)
    sx=lambda x: 95+575*(x-xmin)/(xmax-xmin or 1)
    sy=lambda y: 420-345*(y-ymin)/(ymax-ymin or 1)
    for i in range(6):
        y=ymin+(ymax-ymin)*i/5
        position=sy(y)
        pixels.append(f"<path d='M95 {position:.2f}H670' stroke='#dbe3eb'/>")
        label(12,position+4,f"{10**y if log else y:.3g}")
    for x in sorted({x for x,y in all_points}):
        label(sx(x)-7,444,x)
    label(280,478,x_label,15)
    label(95,64,y_label,15)
    palette=["#175497","#b43d2b","#1b7752","#8247a4","#a06713","#375c71","#ce3481","#536d18","#333333","#637ab0"]
    for i,(name,group) in enumerate(sorted(series.items())):
        color=palette[i%len(palette)]
        by_x=defaultdict(list)
        for x,y in group:
            by_x[x].append(y)
        line=[(sx(x),sy(median(ys))) for x,ys in sorted(by_x.items())]
        coordinates=" ".join(f"{x:.2f},{y:.2f}" for x,y in line)
        pixels.append(f"<polyline points='{coordinates}' fill='none' stroke='{color}' stroke-width='2'/>")
        for x,y in line:
            pixels.append(f"<circle cx='{x:.2f}' cy='{y:.2f}' r='4' fill='{color}'/>")
        pixels.append(f"<circle cx='705' cy='{76+i*24}' r='4' fill='{color}'/>")
        label(718,80+i*24,name)
    pixels.append("</g></svg>")
    path.write_text("\n".join(pixels),encoding="utf-8")


def main():
    args=ArgumentParser(description=__doc__)
    args.add_argument("results",type=Path)
    folder=args.parse_args().results
    rows=[json.loads(line) for line in (folder/"rows.jsonl").read_text().splitlines()]
    graphs=folder/"figures"
    graphs.mkdir(exist_ok=True)
    algebra=[r for r in rows if r["instance"].startswith("algebraic") and "bits" in r]
    for key,title,unit,log in (
        ("bits","Logical qubits across compiler ablations","Logical qubits",False),
        ("zz","Ising couplings across compiler ablations","ZZ terms",False),
        ("median_seconds","Compiler latency across ablations","Seconds (log scale)",True),
        ("peak_python_bytes","Python allocator peak across ablations","Bytes (log scale)",True),
    ):
        render(graphs/f"{key}.svg",title,"Spacecraft (plan counts co-vary)",unit,
               [(r["variant"],r["spacecraft"],r[key]) for r in algebra],log=log)
    shared=[r for r in rows if r["instance"]=="example-shared-fuel-fleet"]
    render(graphs/"precision.svg","Shared-fuel quantization sensitivity","Signed coefficient bits",
           "Fraction of tied minima that are invalid",
           [(r["variant"],p["width"],p["invalid_minimizers"]/p["minimizers"])
            for r in shared for p in r.get("precision",[])])
    detail=folder.parent/"shared-precision.json"
    if detail.exists():
        scores=json.loads(detail.read_text())
        render(graphs/"precision_order.svg","Shared-fuel feasible score ordering",
               "Signed coefficient bits","Strict ordering preserved (0 or 1)",
               [(name,row["width"],int(row["strict_order_preserved"]))
                for name,results in scores.items() for row in results])
    for key in ("feasible_rate","optimal_rate","gap"):
        values=[(r["variant"]+" "+h["method"],i+1,float(Fraction(h[key])))
                for r in shared for i,h in enumerate(r.get("heuristics",[])) if h[key] is not None]
        render(graphs/f"heuristic_{key}.svg",f"Shared-fuel heuristic {key.replace('_',' ')}",
               "Run index within variant",key.replace("_"," "),values)
    render(graphs/"logical_cost_circuit.svg","Analytical shared-fuel cost circuit",
           "QAOA layers","Logical ZZ rotations",
           [(r["variant"],d["p"],d["zz_rotations"]) for r in shared
            for d in r.get("circuits",{}).get("logical",[])])
    render(graphs/"tradeoff.svg","Couplers versus compiler time","ZZ terms", "Seconds (log scale)",
           [(r["variant"],r["zz"],r["median_seconds"]) for r in algebra],log=True)


if __name__=="__main__":
    main()
