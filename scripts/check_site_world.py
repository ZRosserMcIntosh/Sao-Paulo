#!/usr/bin/env python3
"""Fail (exit 1) when the São Paulo page's tile numbers disagree with each other:
tile jpgs on disk, the explorer's tile lists, the mosaic extent and size, the counters (world_tot, blocks, the Rodoanel line).
Missing lanes/streets files are reported as warnings (a tile can be shown without them).
usage: python3 scripts/check_site_world.py
"""
import os, sys, json
from PIL import Image

SITE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "sao-paulo")
P = lambda *a: os.path.join(SITE, *a)
D = json.load(open(P("site_data.json"), encoding="utf-8"))
err, warn = [], []

rows = D["tiles"] + D["north"]["tiles"]
ids = [t["t"] for t in rows]; S = set(ids)
if len(ids) != len(S): err.append("duplicate tile rows: %d" % (len(ids) - len(S)))
jpg = {f[:-4] for f in os.listdir(P("tiles")) if f.endswith(".jpg")}
noimg = {t["t"] for t in rows if t.get("img", 1) == 0}          # rows that say they have no picture (empty tiles) need no jpg
if jpg != S - noimg or jpg & noimg: err.append("tile jpgs %d vs tile rows %d (rows without jpg: %s; jpgs without row: %s)" % (len(jpg), len(S), sorted(S - jpg)[:10], sorted(jpg - S)[:10]))
for t in rows:
    if t["t"] != "T_%s%d_%s%d" % ("m" if t["i"] < 0 else "p", abs(t["i"]), "m" if t["j"] < 0 else "p", abs(t["j"])): err.append("id/i,j mismatch " + t["t"]); break

I = [t["i"] for t in rows]; J = [t["j"] for t in rows]
ext = [min(I), max(I), min(J), max(J)]
if D["world"] != ext: err.append("world extent %s vs tiles %s" % (D["world"], ext))
wI0, wI1, wJ0, wJ1 = D["world"]; cols, rws = wI1 - wI0 + 1, wJ1 - wJ0 + 1
M = Image.open(P("img", "mosaic_world.jpg")).size; Ms = Image.open(P("img", "mosaic_world_sm.jpg")).size
if M[0] % cols or M[1] % rws or M[0] // cols != M[1] // rws: err.append("mosaic %s is not a whole cell grid over %dx%d tiles" % (M, cols, rws))
if abs(Ms[0] * 2 - M[0]) > 2 or abs(Ms[1] * 2 - M[1]) > 2: err.append("small mosaic %s is not half of %s" % (Ms, M))

W = D["world_tot"]
if W["tiles"] != len(S): err.append("world_tot.tiles %d vs %d" % (W["tiles"], len(S)))
if abs(W["km2"] - len(S) * 0.25) > 1e-6: err.append("world_tot.km2 %s vs %s" % (W["km2"], len(S) * 0.25))
bt = sum(b["tiles"] for b in D["blocks"])
if bt != len(S): err.append("blocks add up to %d tiles vs %d" % (bt, len(S)))
if any(b.get("built") != b.get("tiles") for b in D["blocks"]): warn.append("a block is not fully built")
N = D["north"]
if N["built"] != len(N["tiles"]): err.append("north.built %d vs north rows %d" % (N["built"], len(N["tiles"])))

R = D["rodo"]; poly = R["o"]
def inside(x, y):
    c = False
    for k in range(len(poly)):
        x1, y1 = poly[k]; x2, y2 = poly[(k + 1) % len(poly)]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1: c = not c
    return c
built_in = sum(1 for t in rows if inside(t["i"] * 500, t["j"] * 500))
if R["inside"] - len(R["todo"]) != built_in: err.append("Rodoanel line says %d of %d built, tiles inside the loop: %d" % (R["inside"] - len(R["todo"]), R["inside"], built_in))
if any(tuple(c) in {(t["i"], t["j"]) for t in rows} for c in R["todo"]): err.append("a built tile is still in rodo.todo")

for d in ("lanes", "streets"):
    have = {f[:-5] for f in os.listdir(P(d)) if f.endswith(".json")}
    miss = S - have
    if miss: warn.append("%d tiles without %s/<T>.json (e.g. %s)" % (len(miss), d, sorted(miss)[:5]))

print(json.dumps({"tiles": len(S), "jpgs": len(jpg), "rows_without_picture": sorted(noimg), "world": D["world"], "mosaic": M, "inside_loop": R["inside"], "built_inside": built_in,
                  "outside_loop": len(S) - built_in, "blocks": [b["tiles"] for b in D["blocks"]], "warnings": warn, "errors": err}, ensure_ascii=False, indent=1))
sys.exit(1 if err else 0)
