#!/usr/bin/env python3
"""Merge the PC's site_world build (zips of tiles/lanes/streets/rows) into sao-paulo/ and rebuild everything that
depends on the tile list from ONE list: the explorer rows, the world extent, world_tot, blocks, expansion, the Rodoanel
counter and the mosaic.  Existing tiles' files are never overwritten.

usage: python3 scripts/site_world_merge.py <dir with site_world_*.zip> [--cell 64]
"""
import sys, os, json, zipfile, time, math
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__)); SITE = os.path.join(HERE, "..", "sao-paulo")
P = lambda *a: os.path.join(SITE, *a)
args = sys.argv[1:]; ZD = args[0]; CELL = int(args[args.index("--cell") + 1]) if "--cell" in args else 64


def ij(t):
    _, a, b = t.split("_")
    return (int(a[1:]) * (-1 if a[0] == "m" else 1), int(b[1:]) * (-1 if b[0] == "m" else 1))


def inside_poly(x, y, poly):
    c = False; n = len(poly)
    for k in range(n):
        x1, y1 = poly[k]; x2, y2 = poly[(k + 1) % n]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1: c = not c
    return c


D = json.load(open(P("site_data.json"), encoding="utf-8"))
have = {f[:-4] for f in os.listdir(P("tiles")) if f.endswith(".jpg")}
listed = {t["t"] for t in D["tiles"]} | {t["t"] for t in D["north"]["tiles"]}

# 1. unzip new files (never overwrite)
rows = {}; added = {"tiles": 0, "lanes": 0, "streets": 0}
# site_json_*.zip (a later re-make of streets + rows) wins over site_world_*.zip, so it is read first
ZIPS = sorted(f for f in os.listdir(ZD) if f.startswith("site_json_") and f.endswith(".zip")) + sorted(f for f in os.listdir(ZD) if f.startswith("site_world_") and f.endswith(".zip"))
for zn in ZIPS:
    with zipfile.ZipFile(os.path.join(ZD, zn)) as z:
        for n in z.namelist():
            d, f = n.split("/", 1)
            if d == "rows": rows.setdefault(f[:-5], json.loads(z.read(n))); continue
            dst = P(d, f)
            if os.path.exists(dst): continue
            open(dst, "wb").write(z.read(n)); added[d] += 1

# 2. explorer rows for the new tiles (the north list is the one the explorer and the counter read)
NEW = []
for t in sorted(rows):
    if t in listed: continue
    if not os.path.exists(P("tiles", t + ".jpg")): continue
    r = rows[t]; r = {k: r[k] for k in ("t", "i", "j", "s", "d", "c", "b", "tr", "po", "st", "sl", "img", "pl") if k in r}; r["blk"] = "rest"
    NEW.append(r)
D["north"]["tiles"] += NEW
ALL = D["tiles"] + D["north"]["tiles"]
ids = [t["t"] for t in ALL]; assert len(ids) == len(set(ids)), "duplicate tile rows"

# 3. extent, Rodoanel counter
I = [t["i"] for t in ALL]; J = [t["j"] for t in ALL]
D["world"] = [min(I), max(I), min(J), max(J)]
R = D["rodo"]; poly = R["o"]; built = {(t["i"], t["j"]) for t in ALL}
x0, x1, y0, y1 = R["bb"]
ins = [(i, j) for i in range(math.floor(x0 / 500) - 1, math.ceil(x1 / 500) + 2) for j in range(math.floor(y0 / 500) - 1, math.ceil(y1 / 500) + 2)
       if inside_poly(i * 500, j * 500, poly)]
R["inside"] = len(ins); R["todo"] = sorted([list(c) for c in ins if c not in built])
R["built_inside"] = R["inside"] - len(R["todo"])

# 4. totals, from the same list
NT = D["north"]["tiles"]
def S(lst, k): return sum(int(t.get(k) or 0) for t in lst)
names = set()
for t in ALL: names.update(t.get("sl") or [])
W = D["world_tot"]
W.update({"blocks": None, "tiles": len(ALL), "km2": len(ALL) * 0.25, "buildings": S(ALL, "b"), "trees": S(ALL, "tr"), "poles": S(ALL, "po"), "streets": len(names)})
N = D["north"]
N.update({"built": len(NT), "total": len(NT), "with_img": sum(1 for t in NT if t.get("img")), "buildings": S(NT, "b"), "trees": S(NT, "tr"),
          "poles": S(NT, "po"), "plates": S(NT, "pl"), "snapshot": int(time.time()), "building": 0, "queued": 0, "failed": 0})

# 5. blocks: a fifth block for everything the October/November builders did not reach
if NEW:
    from collections import Counter
    dist = Counter(t["d"] for t in NEW if t.get("d"))
    nm = set()
    for t in NEW: nm.update(t.get("sl") or [])
    blk = {"name": "Block 5", "id": "rest", "sub": "The rest of the Rodoanel loop", "tiles": len(NEW), "built": len(NEW), "grades": None, "passes": 1,
           "area": ", ".join(d for d, _ in dist.most_common(12) if d != "Outside São Paulo")[:200].rsplit(",", 1)[0] + ", and the edges of the neighbouring cities, out to the Rodoanel", "when": "Nov–Dec 2026",
           "buildings": S(NEW, "b"), "trees": S(NEW, "tr"), "poles": S(NEW, "po"), "streets": len(nm)}
    D["blocks"] = [b for b in D["blocks"] if b.get("id") != "rest"] + [blk]
for b in D.get("expansion", []):          # every 24x24 expansion block is now fully built
    b["built"] = b["tiles"]; b["status"] = "built"

D["world_tot"]["blocks"] = len(D["blocks"])
json.dump(D, open(P("site_data.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))

# 6. mosaic over D.world, one CELL px square per tile, north up (j grows upward)
wI0, wI1, wJ0, wJ1 = D["world"]
M = Image.new("RGB", ((wI1 - wI0 + 1) * CELL, (wJ1 - wJ0 + 1) * CELL), (20, 26, 34))
for t in ALL:
    fp = P("tiles", t["t"] + ".jpg")
    if not os.path.exists(fp): continue
    im = Image.open(fp).convert("RGB").resize((CELL, CELL), Image.LANCZOS)
    M.paste(im, ((t["i"] - wI0) * CELL, (wJ1 - t["j"]) * CELL))
M.save(P("img", "mosaic_world.jpg"), quality=82, optimize=True, progressive=True)
M.resize((M.width // 2, M.height // 2), Image.LANCZOS).save(P("img", "mosaic_world_sm.jpg"), quality=80, optimize=True, progressive=True)
print(json.dumps({"added_files": added, "new_rows": len(NEW), "tiles": len(ALL), "world": D["world"], "inside": R["inside"],
                  "todo_inside": len(R["todo"]), "mosaic": M.size}))
