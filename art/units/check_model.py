# The gate for the detailed model itself, before any picture of it: markings stay on their plates,
# parts that must not meet don't, nothing hangs in the air. Exits 1 when something fails.
#
#   blender -b -P art/units/check_model.py
import os
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import panzer_iv_h as tank  # noqa: E402

# Pairs of name prefixes that may not touch: thin plates, moving parts, the turret over the hull
APART = (
	("skirt_", "track_"), ("skirt_", "wheels_"), ("skirt_", "tyres_"), ("skirt_", "fender_"), ("skirt_", "tub"),
	("skirt_", "superstructure"), ("skirt_", "turret"), ("track_", "fender_"), ("track_", "tub"), ("track_", "superstructure"),
	("track_", "tyres_"), ("track_", "springs_"), ("wheels_", "fender_"), ("tyres_", "fender_"), ("tyres_", "springs_"), ("tyres_", "tub"),
	("turret_skirt_", "bin"), ("turret_skirt_", "turret_doors"), ("turret_skirt_", "cupola"), ("turret_skirt_", "superstructure"),
	("turret_skirt_", "mantlet"), ("turret_skirt_", "deck_"), ("turret_skirt_", "aerial"), ("turret_skirt_", "skirt_"), ("bin", "superstructure"), ("bin", "deck_"),
	("gun", "superstructure"), ("gun", "deck_"), ("tow_cable", "mufflers"), ("tow_cable", "superstructure"), ("tow_cable", "spare_"), ("tow_cable", "turret_skirt_"), ("mufflers", "tow_hook_"), ("mufflers", "superstructure"),
	("tensioner_", "track_"), ("tensioner_", "mufflers"), ("tensioner_", "fender_"), ("tow_hook_", "fender_"), ("tow_hook_", "track_"), ("rear_shelf", "track_"), ("rear_shelf", "mufflers"), ("coupling_pin", "mufflers"), ("mufflers", "fender_"), ("turret_doors", "turret_ring"),
	("mg", "spare_"), ("headlight", "skirt_"), ("headlight", "superstructure"), ("nose_lugs_", "track_"), ("nose_lugs_", "fender_"), ("aerial", "skirt_"), ("stowage_", "skirt_"), ("stowage_", "track_"), ("stowage_", "spare_"), ("stowage_", "headlight"), ("stowage_", "turret"), ("springs_", "fender_"),
	("spare_wheels", "skirt_"), ("spare_tyres", "skirt_"), ("spare_tyres", "turret_skirt_"), ("spare_tyres", "superstructure"), ("spare_links", "mg"), ("aa_rail", "turret_skirt_"),
)
MOUNTS = ("skirt_rail_", "skirt_bracket_", "turret_skirt_fittings_")  # the brackets are there to touch
# What must hold on to what: each part with the first prefix meets one with each of the others
HOLDS = (("skirt_bracket_", "skirt_rail_", "superstructure", "fender_"),)
TOUCH = 0.012  # metres: further than this from every other part is hanging in the air
LIFT = 0.012   # a marking may stand this far off its plate
EDGE = 0.02    # and must end this far inside it


def shapes():
	depsgraph = bpy.context.evaluated_depsgraph_get()
	out = {}
	for ob in tank.PARTS:
		done = ob.evaluated_get(depsgraph)
		me = done.to_mesh()
		verts = [ob.matrix_world @ v.co for v in me.vertices]
		out[ob.name] = (verts, BVHTree.FromPolygons(verts, [tuple(p.vertices) for p in me.polygons]))
	return out


def gap(a, b, limit):
	best = limit
	for one, other in ((a, b), (b, a)):
		step = max(1, len(one[0]) // 4000)
		for v in one[0][::step]:
			hit = other[1].find_nearest(v, best)
			if hit[0] is not None:
				best = min(best, hit[3])
	return best


def main():
	bpy.ops.wm.read_factory_settings(use_empty=True)
	tank.build(tank.materials())
	bpy.context.view_layer.update()
	parts = shapes()
	bad = []
	for first, second in APART:
		for a in parts:
			for b in parts:
				if a != b and a.startswith(first) and b.startswith(second) and not a.startswith(MOUNTS):
					n = len(parts[a][1].overlap(parts[b][1]))
					if n:
						bad.append(f"{a} runs into {b} ({n} faces)")
	for name, (verts, _) in parts.items():
		if not name.startswith(("cross_", "number_")):
			continue
		side = 1 if "_1" in name and "_-1" not in name else -1
		plates = [p for n, p in parts.items() if n.startswith(f"skirt_{side}_" if name.startswith("cross") else "turret_skirt_") and "front" not in n and "fittings" not in n]
		off = 0
		middle = sum(verts, Vector()) / len(verts)
		for v in verts:
			# Each point, pushed EDGE outwards from the marking's middle, must still have a plate behind it
			near = min((h for p in plates if (h := p[1].find_nearest(v, 0.1))[0] is not None), key=lambda h: h[3], default=None)
			if near is None:
				off += 1
				continue
			behind = (near[0] - v).normalized()
			across = Vector((0, 0, 1)).cross(behind).normalized()
			p = v + across * (EDGE if (v - middle).dot(across) > 0 else -EDGE) + Vector((0, 0, EDGE if v.z > middle.z else -EDGE))
			if not any(plate[1].ray_cast(p, behind, LIFT)[0] is not None for plate in plates):
				off += 1
		if off:
			bad.append(f"{name}: {off} of {len(verts)} points off its plate")
	names = list(parts)
	for a in names:
		if a.startswith(("cross_", "number_")):
			continue
		if not any(parts[a][1].overlap(parts[b][1]) or gap(parts[a], parts[b], TOUCH) < TOUCH for b in names if b != a and not b.startswith(("cross_", "number_"))):
			bad.append(f"{a} hangs in the air")
	for first, *others in HOLDS:
		holders = [n for n in names if n.startswith(first)]
		if not holders:
			bad.append(f"no part is called {first}*")
		for a in holders:
			for other in others:
				if not any(parts[a][1].overlap(parts[b][1]) for b in names if b.startswith(other)):
					bad.append(f"{a} does not reach {other}")
	allv = [v for verts, _ in parts.values() for v in verts]
	low, high = (min(v.z for v in allv), max(v.z for n, (vs, _) in parts.items() if n not in ("aerial", "aa_rail") for v in vs))
	wide = max(v.y for v in allv) - min(v.y for v in allv)
	long = max(v.x for v in allv) - min(v.x for v in allv)
	print(f"{len(parts)} parts, {len(allv)} vertices; {long:.2f} m long (real 7.02), {wide:.2f} wide (3.29 to 3.33), {high:.2f} high (2.68), the tracks at z {low:.3f}")
	for line in bad:
		print("FAIL", line)
	print("PASS" if not bad else f"{len(bad)} problems")
	return 1 if bad else 0


if __name__ == "__main__":
	sys.exit(main())
