# Pz.Kpfw. IV Ausf. H in detail: links, spoked wheels, bolts, Schürzen, worn paint. Heights and lengths
# are read off reference/Panzer_IV_G.png (269 px a metre, nose at x 248, ground at y 733); widths and
# the H's own parts off photographs (Bundesarchiv 101I-298-1759-25, the El Goloso museum tank).
#
#   blender -b -P panzer_iv_h.py -- OUT_PREFIX [VIEW...]     renders: hero, left, front, rear, top
#   blender -b -P panzer_iv_h.py -- OUT.blend                a scene for the Blender app
#
# d: metres back from the nose, y: metres to the tank's left, z: metres up. Parts sit in the tank's own
# space: X forward, Y left, Z up.
import math
import os
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

HULL = 5.89
TRACK_Y = 1.24
WHEELS = (1.06, 1.58, 2.09, 2.59, 3.08, 3.59, 4.11, 4.63)
ROLLERS = (1.46, 2.40, 3.41, 4.44)
WHEEL_R, WHEEL_Z = 0.235, 0.297  # 470 mm wheels (Spielberger, p. 157)
SPROCKET = (0.53, 0.684, 0.335)
IDLER = (5.36, 0.517, 0.30)
GUN_Z, GUN_Y = 1.97, 0.0
MUZZLE = -1.13
SKIRT_Y = 1.64
TURRET_Y = 0.0665  # the turret sits left of the centre line
LINKS, PITCH = 99, 0.12  # Kgs 61/400/120 (Spielberger, p. 157)


def P(d, y, z):
	return Vector((HULL / 2 - d, y, z))


class Mesh:
	# Collects pieces of one part, then makes one object of them
	def __init__(self):
		self.v, self.f = [], []

	def add(self, verts, faces):
		n = len(self.v)
		self.v += [tuple(p) for p in verts]
		self.f += [tuple(i + n for i in f) for f in faces]
		return self

	def box(self, d, y, z):
		pts = [P(a, b, c) for c in z for a, b in ((d[0], y[0]), (d[1], y[0]), (d[1], y[1]), (d[0], y[1]))]
		return self.add(pts, BOX)

	def turned(self, size, matrix):
		x, y, z = (s / 2 for s in size)
		pts = [matrix @ Vector(p) for p in ((-x, -y, -z), (x, -y, -z), (x, y, -z), (-x, y, -z), (-x, -y, z), (x, -y, z), (x, y, z), (-x, y, z))]
		return self.add(pts, BOX)

	def prism(self, profile, y0, y1):
		# A side profile [(d, z)...] from y0 to y1
		n = len(profile)
		return self.add([P(d, y, z) for y in (y0, y1) for d, z in profile], ring_faces(n))

	def loft(self, low, high):
		# Two outlines of (d, y, z) with the same number of corners
		return self.add([P(*p) for p in low + high], ring_faces(len(low)))

	def lathe(self, profile, centre, axis, n=32, start=0.0, sweep=2 * math.pi):
		# A profile of (along the axis, radius) turned round it
		axis = Vector(axis).normalized()
		u = axis.orthogonal().normalized()
		if abs(axis.z) < 0.9:
			u = (Vector((0, 0, 1)) - axis * axis.z).normalized()
		w = axis.cross(u)
		full = abs(sweep - 2 * math.pi) < 1e-6
		m = n if full else n + 1
		pts = []
		for a, r in profile:
			for k in range(m):
				t = start + sweep * k / n
				pts.append(centre + axis * a + (u * math.cos(t) + w * math.sin(t)) * r)
		faces = [(i * m + k, i * m + (k + 1) % m, (i + 1) * m + (k + 1) % m, (i + 1) * m + k)
			for i in range(len(profile) - 1) for k in range(n)]
		return self.add(pts, faces)

	def rod(self, a, b, r, n=12):
		a, b = Vector(a), Vector(b)
		l = (b - a).length
		return self.lathe([(0, 0.0001), (0, r), (l, r), (l, 0.0001)], a, b - a, n)

	def bolts(self, places, axis, r=0.014, h=0.012):
		for p in places:
			self.lathe([(0, r), (h * 0.7, r), (h, r * 0.7), (h, 0.0001)], Vector(p), axis, 6)
		return self

	def make(self, name, mat, bevel=0.0, smooth=False, segments=2):
		me = bpy.data.meshes.new(name)
		me.from_pydata(self.v, [], self.f)
		bm = bmesh.new()
		bm.from_mesh(me)
		bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0003)
		bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
		bm.to_mesh(me)
		bm.free()
		ob = bpy.data.objects.new(name, me)
		me.materials.append(mat)
		bpy.context.collection.objects.link(ob)
		if bevel:
			m = ob.modifiers.new("bevel", "BEVEL")
			m.width, m.segments, m.limit_method, m.angle_limit = bevel, segments, "ANGLE", math.radians(35)
		if smooth or bevel:
			me.shade_smooth()
			bpy.context.view_layer.objects.active = ob
			me.set_sharp_from_angle(angle=math.radians(38))
		PARTS.append(ob)
		return ob


def carve(ob, cutter):
	# Cuts the cutter's shape out of ob and throws the cutter away
	m = ob.modifiers.new("cut", "BOOLEAN")
	m.operation, m.object, m.solver = "DIFFERENCE", cutter, "EXACT"
	bpy.context.view_layer.update()
	me = bpy.data.meshes.new_from_object(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()))
	ob.modifiers.clear()
	ob.data = me
	me.shade_smooth()
	me.set_sharp_from_angle(angle=math.radians(38))
	PARTS.remove(cutter)
	bpy.data.objects.remove(cutter)
	return ob


BOX = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
PARTS = []


def ring_faces(n):
	return [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))] + [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]


def line(a, b, n):
	a, b = Vector(a), Vector(b)
	return [a.lerp(b, i / (n - 1)) for i in range(n)]


# ---- running gear

def track_path():
	# The centre line of the links, evenly spaced: round the wheels, sagging between the rollers
	circles = [(d, WHEEL_Z, WHEEL_R + 0.02) for d in WHEELS] + [(SPROCKET[0], SPROCKET[1], SPROCKET[2] + 0.015), (IDLER[0], IDLER[1], IDLER[2] + 0.05)]
	pts = [(c + r * math.cos(t), z + r * math.sin(t)) for c, z, r in circles for t in np.linspace(0, 2 * math.pi, 72, endpoint=False)]
	pts = sorted(set(pts))
	def half(seq):
		h = []
		for p in seq:
			while len(h) >= 2 and (h[-1][0] - h[-2][0]) * (p[1] - h[-2][1]) - (h[-1][1] - h[-2][1]) * (p[0] - h[-2][0]) <= 0:
				h.pop()
			h.append(p)
		return h
	hull = half(pts)[:-1] + half(pts[::-1])[:-1]
	dense = []
	for a, b in zip(hull, hull[1:] + hull[:1]):
		steps = max(1, int(math.dist(a, b) / 0.01))
		dense += [(a[0] + (b[0] - a[0]) * i / steps, a[1] + (b[1] - a[1]) * i / steps) for i in range(steps)]
	# The top run lies on the rollers and sags between them
	holds = (SPROCKET[0], *ROLLERS, IDLER[0])
	top = {SPROCKET[0]: 1.034, IDLER[0]: 0.867, **{r: 1.037 for r in ROLLERS}}
	sagged = []
	for d, z in dense:
		if z > 0.80 and holds[0] < d < holds[-1]:
			i = max(k for k, h in enumerate(holds) if h <= d)
			t = (d - holds[i]) / (holds[i + 1] - holds[i])
			z = top[holds[i]] * (1 - t) + top[holds[i + 1]] * t - 0.035 * math.sin(math.pi * t)
		sagged.append((d, z))
	closed = sagged + sagged[:1]
	at = [0.0]
	for a, b in zip(closed, closed[1:]):
		at.append(at[-1] + math.dist(a, b))
	n = LINKS
	where = np.linspace(0, at[-1], n, endpoint=False)
	ds, zs = np.interp(where, at, [p[0] for p in closed]), np.interp(where, at, [p[1] for p in closed])
	return list(zip(ds, zs))


def link(mesh, frame):
	# One 40 cm link seen from outside: a tall rib with rounded ends, slanting legs down to the hinge with
	# open windows between them, recessed webs, the pin, the guide horn on the inside.
	# t: along the track, y: across, o: outwards from the wheels
	def slab(outline, o0, o1):
		n = len(outline)
		mesh.add([frame @ Vector((t, y, o)) for o in (o0, o1) for t, y in outline], ring_faces(n))
	def leg(y0, y1, wide=0.015, top=0.020):
		slab([(-0.030, y0 - wide / 2), (0.046, y1 - wide / 2), (0.046, y1 + wide / 2), (-0.030, y0 + wide / 2)], -0.010, top)
	slab([(-0.050, -0.180), (-0.044, -0.194), (-0.030, -0.194), (-0.024, -0.180), (-0.024, 0.180), (-0.030, 0.194), (-0.044, 0.194), (-0.050, 0.180)], -0.010, 0.040)
	for s in (-1, 1):
		leg(s * 0.050, s * 0.034)
		leg(s * 0.118, s * 0.132)
		leg(s * 0.184, s * 0.166)
		slab([(-0.030, s * 0.050), (0.040, s * 0.034), (0.040, s * 0.132), (-0.030, s * 0.118)], -0.010, 0.004)
		slab([(0.034, s * 0.126), (0.054, s * 0.126), (0.054, s * 0.172), (0.034, s * 0.172)], -0.011, 0.021)
		slab([(-0.062, s * 0.138), (-0.030, s * 0.138), (-0.030, s * 0.160), (-0.062, s * 0.160)], -0.009, 0.016)
	slab([(0.034, -0.042), (0.054, -0.042), (0.054, 0.042), (0.034, 0.042)], -0.011, 0.021)
	mesh.rod(frame @ Vector((0.060, -0.197, 0.002)), frame @ Vector((0.060, 0.197, 0.002)), 0.009, 8)
	for bar in (((-0.040, -0.006), (-0.026, -0.006), (-0.013, -0.074), (-0.024, -0.086)), ((0.026, -0.006), (0.040, -0.006), (0.024, -0.086), (0.013, -0.074)),
		((-0.013, -0.074), (0.013, -0.074), (0.024, -0.086), (-0.024, -0.086))):
		mesh.add([frame @ Vector((t, y, o)) for t in (-0.018, 0.016) for y, o in bar], ring_faces(4))


def tracks(m):
	path = track_path()
	n = len(path)
	for s in (-1, 1):
		links = Mesh()
		for i, (d, z) in enumerate(path):
			b, a = path[(i + 1) % n], path[i - 1]
			along = (P(b[0], 0, b[1]) - P(a[0], 0, a[1])).normalized()
			# The hull is walked from the front low point rearwards, so `out` points away from the wheels
			frame = Matrix((along, Vector((0, 1, 0)), along.cross(Vector((0, 1, 0))))).transposed().to_4x4()
			frame.translation = P(d, s * TRACK_Y, z)
			link(links, frame)
		links.make(f"track_{s}", m["track"], 0.003, segments=1)


def wheel(paint, rubber, d, z, s, r, y):
	# One of a pair of road wheels, its face towards s: a domed cap on a bolted flange (the H in Spain)
	k = r / 0.228
	out = Vector((0, s, 0))
	c = P(d, y, z)
	paint.lathe([(0.071, 0.0001), (0.071, 0.024), (0.068, 0.044), (0.060, 0.060), (0.048, 0.070), (0.034, 0.074), (0.033, 0.097), (0.024, 0.100), (0.016, 0.104), (0.012, 0.128 * k), (0.016, 0.150 * k), (0.040, 0.158 * k), (0.044, 0.176 * k), (0.030, 0.182 * k), (-0.040, 0.182 * k), (-0.040, 0.0001)], c, out, 40)
	# Pressed ribs round the dish and the bolts of the hub cap; each wheel stands at its own angle
	turn = d * 7.3 + y * 3.1
	for t in np.linspace(0, 2 * math.pi, 8, endpoint=False) + turn:
		frame = Matrix.Translation(c + out * 0.0125 + Vector((math.cos(t), 0, math.sin(t))) * 0.126 * k) @ Matrix.Rotation(-t, 4, "Y")
		paint.turned((0.052 * k, 0.014, 0.020), frame)
	paint.bolts([c + Vector((math.cos(t), 0, math.sin(t))) * 0.0855 + out * 0.032 for t in np.linspace(0, 2 * math.pi, 8, endpoint=False) + turn], out, 0.009, 0.011)
	paint.rod(c + out * 0.068, c + out * 0.076, 0.016, 12)
	rubber.lathe([(0.036, 0.179 * k), (0.046, 0.188 * k), (0.046, 0.214 * k), (0.034, r), (-0.036, r), (-0.046, 0.214 * k), (-0.046, 0.179 * k)], c, out, 48)


def running_gear(m):
	for s in (-1, 1):
		out = Vector((0, s, 0))
		paint, rubber, steel = Mesh(), Mesh(), Mesh()
		for d in WHEELS:
			for y in (TRACK_Y + 0.095, TRACK_Y - 0.095):
				wheel(paint, rubber, d, WHEEL_Z, s, WHEEL_R, s * y)
		for d in ROLLERS:
			for y in (TRACK_Y + 0.075, TRACK_Y - 0.075):
				c = P(d, s * y, 0.89)
				paint.lathe([(0.045, 0.0001), (0.045, 0.035), (0.028, 0.045), (0.024, 0.085), (0.034, 0.095), (-0.03, 0.095), (-0.03, 0.0001)], c, out, 28)
				rubber.lathe([(0.032, 0.092), (0.036, 0.115), (0.028, 0.125), (-0.028, 0.125), (-0.036, 0.115), (-0.036, 0.09)], c, out, 32)
			paint.rod(P(d, s * 0.90, 0.89), P(d, s * TRACK_Y, 0.89), 0.035)
		# The bogies (Doyle's drawing, p. 64; the H in Spain): an arched plate with a row of bolts, the casting that leans
		# out of it to the pivot's flange, the axle arms and the leaf spring under each pair
		for a, b in zip(WHEELS[::2], WHEELS[1::2]):
			mid = (a + b) / 2
			c = mid + 0.03
			arch = lambda w, top, cut_off, low: [(c - w, low), (c - w, top - cut_off), (c - w + cut_off, top), (c + w - cut_off, top), (c + w, top - cut_off), (c + w, low)]
			paint.prism(arch(0.155, 0.667, 0.042, 0.42), *sorted((s * 0.915, s * 0.945)))
			row = [(-0.133, 0.47), (-0.133, 0.535), (-0.133, 0.60), (-0.105, 0.642), (-0.036, 0.645), (0.036, 0.645), (0.105, 0.642), (0.133, 0.60), (0.133, 0.535), (0.133, 0.47)]
			paint.bolts([P(c + e, s * 0.945, h) for e, h in row], out, 0.013, 0.013)
			inner, lower = arch(0.105, 0.612, 0.025, 0.40), arch(0.088, 0.500, 0.030, 0.38)
			paint.loft([(d, s * 0.940, z) for d, z in inner], [(d, s * 1.030, z) for d, z in lower])
			paint.lathe([(0, 0.0001), (0, 0.082), (0.022, 0.082), (0.026, 0.078), (0.026, 0.0001)], P(mid, s * 1.028, 0.44), out, 28)
			paint.bolts([P(mid + math.cos(t) * 0.066, s * 1.054, 0.44 + math.sin(t) * 0.066) for t in np.linspace(0, 2 * math.pi, 8, endpoint=False)], out, 0.009, 0.009)
			# The bump stops: two ribs on a plate over a round pad, one a pair and one more over the last wheel
			for at in (a + 0.035, b + 0.03)[:2 if b == WHEELS[-1] else 1]:
				paint.box((at - 0.058, at + 0.058), sorted((s * 0.915, s * 0.930)), (0.49, 0.655))
				for e in (-0.044, 0.034):
					paint.loft(*[[(at + e + t, s * y, z) for y, z in ((0.925, 0.645), (0.945, 0.645), (1.050, 0.550), (1.050, 0.535), (0.925, 0.535))] for t in (0, 0.010)])
				paint.lathe([(0, 0.0001), (0, 0.040), (0.008, 0.048), (0.050, 0.050), (0.050, 0.0001)], P(at, s * 1.005, 0.490), (0, 0, 1), 24)
			for w in (a, b):
				steel.rod(P(mid, s * 1.04, 0.44), P(w, s * 1.04, WHEEL_Z), 0.035)
				steel.rod(P(w, s * 1.00, WHEEL_Z), P(w, s * 1.36, WHEEL_Z), 0.03)
			for i in range(4):
				steel.box((a + 0.05 + i * 0.05, b - 0.05 - i * 0.03), sorted((s * 1.00, s * 1.08)), (0.215 + i * 0.016, 0.228 + i * 0.016))
		# The sprocket: two toothed rings, spokes, a bolted hub
		d, z, r = SPROCKET
		n = 20
		for y in (TRACK_Y + 0.125, TRACK_Y - 0.125):
			pts = []
			for a in (-0.014, 0.014):
				for ring in (0, 1):
					for k in range(n * 6):
						t = 2 * math.pi * k / (n * 6)
						rr = (r - 0.062) if ring else r + (0.022 if k % 6 in (2, 3) else 0.012 if k % 6 in (1, 4) else -0.028)
						pts.append(P(d + math.cos(t) * rr, s * y + a, z + math.sin(t) * rr))
			q = n * 6
			faces = []
			for k in range(q):
				j = (k + 1) % q
				faces += [(k, j, q + j, q + k), (2 * q + k, 3 * q + k, 3 * q + j, 2 * q + j), (k, 2 * q + k, 2 * q + j, j), (q + k, q + j, 3 * q + j, 3 * q + k)]
			paint.add(pts, faces)
			face = 1 if y > TRACK_Y else -1
			paint.bolts([P(d + math.cos(t) * (r - 0.045), s * (y + face * 0.014), z + math.sin(t) * (r - 0.045)) for t in np.linspace(0, 2 * math.pi, 12, endpoint=False)], out * face, 0.013, 0.012)
			# Six pairs of thin ribs, the web between each pair set back
			for k in range(6):
				frame = Matrix.Translation(P(d, s * y, z)) @ Matrix.Rotation(2 * math.pi * k / 6 + math.pi / 6, 4, "Y")
				for e in (-0.040, 0.040):
					paint.turned((0.150, 0.052, 0.012), frame @ Matrix.Translation((0.208, 0, e)))
				paint.turned((0.150, 0.010, 0.074), frame @ Matrix.Translation((0.208, -s * face * 0.019, 0)))
		# The hub: a flat cover level with the ring's face, twelve bolts round it
		paint.lathe([(-0.32, 0.12), (0.06, 0.12), (0.07, 0.152), (0.134, 0.152), (0.137, 0.149), (0.137, 0.146), (0.146, 0.146), (0.149, 0.143), (0.149, 0.012), (0.143, 0.009), (0.143, 0.0001)], P(d, s * TRACK_Y, z), out, 48)
		paint.bolts([P(d + math.cos(t) * 0.127, s * (TRACK_Y + 0.148), z + math.sin(t) * 0.127) for t in np.linspace(0, 2 * math.pi, 12, endpoint=False) + math.pi / 12], out, 0.014, 0.016)
		# The idler: a tubular rim on seven spokes
		d, z, r = IDLER
		for y in (TRACK_Y + 0.085, TRACK_Y - 0.085):
			c = P(d, s * y, z)
			ring = [(0.030 * math.cos(t), r + 0.030 * math.sin(t)) for t in np.linspace(0, 2 * math.pi, 11)]
			paint.lathe(ring, c, out, 48)
			for k in range(7):
				t = 2 * math.pi * k / 7 + 0.2
				way = Vector((math.cos(t), 0, math.sin(t)))
				paint.lathe([(0.06, 0.032), (0.13, 0.028), (r - 0.05, 0.025), (r - 0.012, 0.029)], c, way, 14)
			paint.lathe([(-0.034, 0.07), (-0.034, 0.100), (-0.028, 0.108), (0.028, 0.108), (0.034, 0.100), (0.034, 0.07)], c, out, 40)
		# Its hub: a wide flange with a flat cap and eight bolts
		paint.lathe([(-0.32, 0.07), (0.115, 0.07), (0.115, 0.108), (0.128, 0.108), (0.132, 0.104), (0.132, 0.082), (0.140, 0.074), (0.146, 0.050), (0.148, 0.014), (0.142, 0.010), (0.142, 0.0001)], P(d, s * TRACK_Y, z), out, 40)
		paint.bolts([P(d + math.cos(t) * 0.093, s * (TRACK_Y + 0.131), z + math.sin(t) * 0.093) for t in np.linspace(0, 2 * math.pi, 8, endpoint=False)], out, 0.009, 0.009)
		paint.make(f"wheels_{s}", m["gear"], smooth=True)
		rubber.make(f"tyres_{s}", m["rubber"], smooth=True)
		steel.make(f"springs_{s}", m["steel"], smooth=True)


def tank_mg(at, out, length):
	# What shows of the MG 34 in its tank jacket (Panzerlauf): a thick, nearly solid sleeve with a few slots at
	# the muzzle end, the recoil booster's collar and its flared mouth. The length is a guess
	gun = Mesh().lathe([(0, 0.0215), (length - 0.055, 0.0215), (length - 0.052, 0.0235), (length - 0.040, 0.0235), (length - 0.037, 0.0205), (length - 0.012, 0.0205), (length - 0.008, 0.0165),
		(length + 0.012, 0.0140), (length + 0.040, 0.0185), (length + 0.043, 0.0185), (length + 0.043, 0.0155), (length + 0.010, 0.0065), (length - 0.03, 0.0060), (length - 0.03, 0.0001)], at, out, 28)
	turn = out.to_track_quat("Z", "Y").to_matrix().to_4x4()
	for k in range(6):  # the collar's grip
		t = 2 * math.pi * k / 6
		gun.turned((0.007, 0.004, 0.016), Matrix.Translation(at + out * (length - 0.024)) @ turn @ Matrix.Rotation(t, 4, "Z") @ Matrix.Translation((0.0205, 0, 0)))
	return gun


# ---- hull

def hull(m):
	tub = Mesh().prism([(0.02, 0.93), (0.95, 1.235), (5.39, 1.235), (5.39, 0.46), (5.34, 0.41), (0.62, 0.41), (0.16, 0.56)], -0.92, 0.92)
	tub.make("tub", m["paint"], 0.014)
	# The superstructure overhangs the tracks; the engine deck falls a little to the rear
	plate = Mesh().prism([(1.03, 1.225), (1.10, 1.62), (1.13, 1.655), (4.02, 1.655), (4.02, 1.225)], -1.13, 1.13).make("superstructure", m["paint"], 0.014)
	section = lambda top: [(-0.93, 1.225), (-1.13, 1.47), (-1.13, top), (1.13, top), (1.13, 1.47), (0.93, 1.225)]
	engine = Mesh()
	engine.add([P(4.00, y, z) for y, z in section(1.653)] + [P(5.43 - (z - 1.225) * 0.133, y, z) for y, z in section(1.60)], ring_faces(6))
	engine.make("superstructure_rear", m["paint"], 0.010)
	flaps, gaps = Mesh(), Mesh()
	for s in (-1, 1):
		lean_in = Vector((0, -s * 0.20, -0.245))
		for d in (4.36, 4.71, 5.06):  # the flaps over the air intakes
			a = P(d, s * 1.128, 1.462)
			gaps.rod(a, a + lean_in * 0.93, 0.005, 6)
			flaps.turned((0.012, 0.030, 0.060), Matrix.Translation(P(d - 0.03, s * 1.135, 1.480)))
		gaps.box((4.10, 5.36), sorted((s * 0.945, s * 0.965)), (1.236, 1.250))
	flaps.make("flap_hinges", m["paint"], 0.002, segments=1)
	gaps.make("flap_gaps", m["black"])
	# Weld beads and the joints between the plates
	seams = Mesh()
	for d in (2.10, 4.00):
		seams.box((d, d + 0.012), (-1.12, 1.12), (1.640, 1.664 if d < 3 else 1.658))
	for s in (-1, 1):
		seams.rod(P(1.035, s * 1.125, 1.25), P(1.10, s * 1.125, 1.61), 0.011, 8)
		seams.rod(P(1.02, s * 1.0, 1.236), P(1.02, 0, 1.236), 0.012, 8)
	seams.make("seams", m["paint"], smooth=True)
	for s in (-1, 1):
		y0, y1 = sorted((s * 0.90, s * 1.456))
		mud = Mesh().prism([(0.42, 1.215), (5.40, 1.215), (5.40, 1.200), (0.42, 1.200)], y0, y1)
		mud.prism([(0.42, 1.215), (0.22, 1.14), (0.02, 0.93), (0.035, 0.92), (0.23, 1.125), (0.42, 1.200)], y0, y1)
		mud.prism([(5.40, 1.215), (5.89, 0.933), (5.88, 0.920), (5.40, 1.200)], y0, y1)
		for y in (0.905, 1.451):  # the rear flap's edges are folded down
			mud.prism([(5.41, 1.205), (5.885, 0.930), (5.855, 0.872), (5.41, 1.160)], s * y - 0.005, s * y + 0.005)
		lip = sorted((s * 1.446, s * 1.456))
		mud.prism([(0.42, 1.205), (0.225, 1.13), (0.025, 0.925), (0.010, 0.895), (0.05, 0.895), (0.24, 1.07), (0.42, 1.150)], *lip)
		mud.box((0.008, 0.030), (y0, y1), (0.905, 0.935))
		for d in np.arange(0.46, 5.38, 0.045):  # the chequered tread, as ribs
			mud.box((d, d + 0.012), sorted((s * 1.14, s * 1.44)), (1.214, 1.2175))
		mud.box((0.42, 5.40), lip, (1.165, 1.215))
		mud.make(f"fender_{s}", m["paint"], 0.004)
		fit = Mesh()
		for y in (0.98, 1.36):
			fit.rod(P(0.42, s * y - 0.07, 1.224), P(0.42, s * y + 0.07, 1.224), 0.014, 8)
			for e in (-0.05, 0.05):
				fit.prism([(0.42, 1.226), (0.36, 1.204), (0.36, 1.192), (0.42, 1.214)], s * y + e - 0.02, s * y + e + 0.02)
		fit.bolts([P(d, s * 1.40, 1.215) for d in np.arange(0.6, 5.4, 0.3)], (0, 0, 1), 0.010, 0.008)
		fit.make(f"fender_fittings_{s}", m["paint"], smooth=True)

	lean = (P(1.03, 0, 1.225) - P(1.10, 0, 1.62)).cross(Vector((0, 1, 0))).normalized()
	lean = lean if lean.x > 0 else -lean
	# The driver's visor, opened (measured on a photograph of the H in Spain, checked on the one in Sofia): a wide low
	# shutter with cut-back ends in a rounded pocket of the plate, under it a thick frame round the window
	slope = lean.cross(Vector((0, 1, 0))).normalized()
	slope = slope if slope.z > 0 else -slope
	at = Matrix((Vector((0, 1, 0)), slope, lean)).transposed().to_4x4()  # x to the tank's left, y up the plate from the pocket's top, z out
	at.translation = P(1.03 + (1.54 - 1.225) / 0.395 * 0.07, 0.49, 1.54)
	def on_plate(points):
		return [at @ Vector(p) for p in points]
	def rounded(x, y0, y1, r, z):
		corners = ((x - r, y1 - r, 0), (r - x, y1 - r, 1), (r - x, y0 + r, 2), (x - r, y0 + r, 3))
		return on_plate([(cx + r * math.cos(t), cy + r * math.sin(t), z) for cx, cy, q in corners for t in np.linspace(q * math.pi / 2, (q + 1) * math.pi / 2, 6)])
	carve(plate, Mesh().add(rounded(0.279, -0.190, 0.004, 0.030, -0.045) + rounded(0.279, -0.190, 0.004, 0.030, 0.05), ring_faces(24)).make("visor_pocket", m["paint"]))
	half = [(0.237, -0.004, -0.030), (0.272, -0.070, -0.030), (0.272, -0.155, -0.030), (0.222, -0.070, 0.092), (0.215, -0.116, 0.098)]
	shutter = on_plate(half + [(-x, y, z) for x, y, z in half])
	Mesh().add(shutter, [(0, 3, 8, 5), (3, 4, 9, 8), (4, 2, 7, 9), (0, 5, 6, 7, 2, 1), (0, 1, 3), (1, 2, 4, 3), (5, 8, 6), (6, 8, 9, 7)]).make("visor", m["paint"], 0.005)
	low, high = [[(x, -0.224, z), (x, -0.100, z), (-x, -0.100, z), (-x, -0.224, z)] for x, z in ((0.214, -0.050), (0.209, 0.062))]
	frame = Mesh().add(on_plate(low + high), ring_faces(4)).make("visor_frame", m["paint"], 0.007)
	low, high = [[(x, y0, z), (x, y1, z), (-x, y1, z), (-x, y0, z)] for x, y0, y1, z in ((0.122, -0.170, -0.112, 0.010), (0.156, -0.180, -0.108, 0.070))]
	carve(frame, Mesh().add(on_plate(low + high), ring_faces(4)).make("visor_window", m["paint"]))
	Mesh().add(on_plate([(x, y, 0.0115) for x, y in ((0.121, -0.169), (0.121, -0.113), (-0.121, -0.113), (-0.121, -0.169))]), [(0, 1, 2, 3)]).make("visor_glass", m["black"])
	# The ball mount (from the museum tanks): a smooth cast dome in a thin ring, a deep oblong recess
	# towards the tank's right, in it the gun's port and the small one of the sight
	ball = P(1.064, -0.52, 1.43)
	mount = Matrix((Vector((0, -1, 0)), lean.cross(Vector((0, -1, 0))), lean)).transposed().to_4x4()  # x to the tank's right, y up, z out
	if mount.col[1].z < 0:
		mount.col[1].negate()
	mount.translation = ball
	Mesh().lathe([(-0.03, 0.196), (0.016, 0.196), (0.022, 0.190), (0.022, 0.183), (-0.03, 0.183)], ball, lean, 56).make("mg_ring", m["paint"], smooth=True)
	dome = Mesh().lathe([(-0.05, 0.0001), (-0.05, 0.177), (0.010, 0.177)] + [(0.010 + 0.088 * math.sin(t), max(0.177 * math.cos(t), 0.0001)) for t in np.linspace(0.08, math.pi / 2, 16)], ball, lean, 64)
	dome = dome.make("mg_ball", m["paint"], smooth=True)
	def oblong(x0, x1, y0, y1, r, z):
		corners = ((x1 - r, y1 - r, 0), (x0 + r, y1 - r, 1), (x0 + r, y0 + r, 2), (x1 - r, y0 + r, 3))
		return [mount @ Vector((cx + r * math.cos(t), cy + r * math.sin(t), z)) for cx, cy, q in corners for t in np.linspace(q * math.pi / 2, (q + 1) * math.pi / 2, 5)]
	low, high = oblong(-0.060, 0.104, -0.036, 0.066, 0.016, 0.022), oblong(-0.080, 0.132, -0.052, 0.086, 0.022, 0.120)
	carve(dome, Mesh().add(low + high, ring_faces(20)).make("mg_cutter", m["paint"]))
	gun_at, sight_at = mount @ Vector((0.050, 0.020, 0)), mount @ Vector((-0.026, 0.028, 0))
	# The inner ball that carries the gun
	port = Mesh().lathe([(0.012, 0.047), (0.034, 0.045), (0.042, 0.038), (0.042, 0.028), (0.015, 0.028)], gun_at, lean, 28)
	port.lathe([(0.012, 0.020), (0.028, 0.018), (0.028, 0.0085), (0.015, 0.0085)], sight_at, lean, 18).make("mg_ports", m["paint"], smooth=True)
	Mesh().rod(gun_at + lean * 0.010, gun_at + lean * 0.0255, 0.030, 24).rod(sight_at + lean * 0.010, sight_at + lean * 0.0245, 0.009, 14).make("mg_port_holes", m["black"])
	tank_mg(gun_at + lean * 0.02, lean, 0.20).make("mg", m["gunmetal"], smooth=True)

	bits = Mesh()
	up = (P(0.02, 0, 0.93) - P(0.95, 0, 1.235)).cross(Vector((0, 1, 0))).normalized()
	up = up if up.z > 0 else -up
	def on_glacis(d, y, h=0.0):
		return P(d, y, 0.93 + (d - 0.02) / 0.93 * 0.305) + up * h
	# The brake inspection domes, the lifting plates of the final drive hatches, the tow brackets
	along = (on_glacis(0.9, 0) - on_glacis(0.1, 0)).normalized()
	eyes = Mesh()
	for s in (-1, 1):
		# Each dome is round to the front and cut off flat behind
		bits.lathe([(0, 0.0001), (0, 0.070), (0.006, 0.078)] + [(0.045 + 0.100 * math.sin(t), max(0.078 * math.cos(t), 0.0001)) for t in np.linspace(0, math.pi / 2, 10)], on_glacis(0.885, s * 0.61, 0.004), -along, 28)
		frame = Matrix.Translation(on_glacis(0.36, s * 0.64, 0.010)) @ up.to_track_quat("Z", "Y").to_matrix().to_4x4()
		bits.turned((0.24, 0.090, 0.026), frame)
		for e in (-0.075, 0, 0.075):
			at = on_glacis(0.36, s * 0.64 + e, 0.0)
			eyes.rod(at, at + up * 0.0245, 0.019, 14)
		# The tow bracket: a plate with its outer lower corner cut off, two lugs with open eyes
		nose = lambda z: 0.02 + (0.93 - z) * 0.378
		plate_at = [(0.645, 0.738), (0.645, 0.892), (0.655, 0.902), (0.855, 0.902), (0.867, 0.892), (0.867, 0.845), (0.800, 0.738)]
		bits.loft(*[[(nose(z) + e, s * y, z) for y, z in plate_at] for e in (0.010, -0.016)])
		bits.bolts([P(nose(z) - 0.016, s * y, z) for y, z in ((0.667, 0.882), (0.745, 0.884), (0.846, 0.880), (0.667, 0.758))], (1, 0, -0.378), 0.012, 0.012)
		eye = [(-0.085 + 0.046 * math.cos(t), 0.800 + 0.046 * math.sin(t)) for t in np.linspace(math.radians(114), math.radians(266), 14)]
		lugs = Mesh()
		for y in (0.700, 0.790):
			lugs.prism([(0.04, 0.896), (0.015, 0.896)] + eye + [(nose(0.742) + 0.01, 0.742)], s * y - 0.012, s * y + 0.012)
		lugs = lugs.make(f"nose_lugs_{s}", m["paint"], 0.004)
		carve(lugs, Mesh().rod(P(-0.085, s * 0.62, 0.800), P(-0.085, s * 0.87, 0.800), 0.023, 24).make("lug_cutter", m["paint"]))
		for d in (0.12, 0.86):
			bits.bolts([on_glacis(d, s * y) for y in (0.30, 0.45, 0.86)], up, 0.009, 0.005)
	eyes.make("nose_holes", m["black"])
	bits.make("nose_fittings", m["paint"], smooth=True)
	# Spare links on the glacis under a bar
	spare = Mesh()
	for i in range(7):  # laid on their ribs, the guide horns up
		link(spare, Matrix.Translation(on_glacis(0.72, -0.46 + i * PITCH, 0.043)) @ up.to_track_quat("Z", "Y").to_matrix().to_4x4() @ Matrix.Rotation(math.pi / 2, 4, "Z") @ Matrix.Rotation(math.pi, 4, "X"))
	spare.make("spare_links", m["track"], 0.003, segments=1)
	Mesh().rod(on_glacis(0.80, -0.56, 0.050), on_glacis(0.80, 0.36, 0.050), 0.009, 8).rod(on_glacis(0.80, -0.56, 0.0), on_glacis(0.80, -0.56, 0.05), 0.009, 8).rod(on_glacis(0.80, 0.36, 0.0), on_glacis(0.80, 0.36, 0.05), 0.009, 8).make("spare_bar", m["steel"], smooth=True)

	# The headlight on the left fender: a round-backed body, a domed cover with the blackout slit, a splayed foot
	c = P(0.62, 1.20, 1.362)
	dome = lambda r, out: [(0.038 + out * math.sin(t), max(r * math.cos(t), 0.0001)) for t in np.linspace(0, math.pi / 2, 12)]
	lamp = Mesh().lathe([(-0.100, 0.0001), (-0.097, 0.035), (-0.082, 0.063), (-0.055, 0.082), (-0.030, 0.088), (0.016, 0.088), (0.018, 0.094), (0.036, 0.094)] + dome(0.087, 0.056), c, (1, 0, 0), 40)
	lamp = lamp.make("headlight", m["paint"], smooth=True)
	carve(lamp, Mesh().add([c + Vector((x, y, z)) for z in (-0.014, -0.004) for x, y in ((0.045, -0.058), (0.12, -0.058), (0.12, 0.058), (0.045, 0.058))], BOX).make("lamp_cutter", m["paint"]))
	Mesh().lathe([(0.030, 0.0001)] + dome(0.079, 0.048), c, (1, 0, 0), 40).make("headlight_glass", m["black"])
	Mesh().lathe([(0, 0.0001), (0, 0.060), (0.010, 0.060), (0.016, 0.050), (0.036, 0.030), (0.066, 0.024), (0.066, 0.0001)], P(0.625, 1.20, 1.213), (0, 0, 1), 24).make("headlight_foot", m["paint"], smooth=True)

	deck = Mesh()
	# The crew hatches in front of the turret, the engine hatches and the grilles behind it
	for s in (-1, 1):
		# From above (p. 64): a round-cornered lid, its hinges at the front, a gutter round the front and the outer side
		y0, y1, k = 0.35, 0.89, 0.05
		lid = [(d + k * math.cos(math.radians(t)), y + k * math.sin(math.radians(t))) for d, y, start in ((1.80 - k, y1 - k, 0), (1.39 + k, y1 - k, 90), (1.39 + k, y0 + k, 180), (1.80 - k, y0 + k, 270)) for t in range(start, start + 91, 18)]
		deck.loft([(d, s * y, 1.650) for d, y in lid], [(d, s * y, 1.678) for d, y in lid])
		gutter = [(1.300, 0.30), (1.300, 0.86), (1.350, 0.965), (1.80, 0.965)]
		for (d0, a0), (d1, a1) in zip(gutter, gutter[1:]):
			wide = Vector((a1 - a0, d0 - d1)).normalized() * 0.007
			deck.loft(*[[(d0 - wide.x, s * (a0 - wide.y), z), (d1 - wide.x, s * (a1 - wide.y), z), (d1 + wide.x, s * (a1 + wide.y), z), (d0 + wide.x, s * (a0 + wide.y), z)] for z in (1.650, 1.670)])
		for y in (0.47, 0.77):
			deck.rod(P(1.365, s * y - 0.045, 1.675), P(1.365, s * y + 0.045, 1.675), 0.014, 10)
			for e in (-0.03, 0.03):
				deck.box((1.365, 1.45), sorted((s * y + e - 0.011, s * y + e + 0.011)), (1.670, 1.686))
			deck.box((1.325, 1.365), sorted((s * y - 0.035, s * y + 0.035)), (1.650, 1.664))
		deck.lathe([(0, 0.0001), (0, 0.042), (0.007, 0.040), (0.007, 0.0001)], P(1.70, s * 0.79, 1.677), (0, 0, 1), 24)
		deck.loft([(4.18, s * 0.06, 1.63), (5.20, s * 0.06, 1.595), (5.20, s * 0.86, 1.595), (4.18, s * 0.86, 1.63)][::s],
			[(4.18, s * 0.06, 1.672), (5.20, s * 0.06, 1.633), (5.20, s * 0.86, 1.633), (4.18, s * 0.86, 1.672)][::s])
		for d in (4.30, 5.05):
			deck.rod(P(d - 0.05, s * 0.88, 1.665 - (d - 4.2) * 0.038), P(d + 0.05, s * 0.88, 1.665 - (d - 4.2) * 0.038), 0.016, 8)
		deck.rod(P(4.62, s * 0.18, 1.70), P(4.80, s * 0.18, 1.694), 0.010, 8)
	deck.make("deck_hatches", m["paint"], 0.008)
	slats, holes = Mesh(), Mesh()
	for s in (-1, 1):
		for d0 in (4.32, 4.76):
			fall = lambda d: 1.672 - (d - 4.18) * 0.0382
			holes.box((d0, d0 + 0.34), sorted((s * 0.30, s * 0.78)), (1.62, fall(d0 + 0.34) + 0.003))
			for i in range(8):
				d = d0 + 0.02 + i * 0.043
				slats.turned((0.036, 0.48, 0.008), Matrix.Translation(P(d, s * 0.54, fall(d) + 0.012)) @ Matrix.Rotation(-0.5, 4, "Y"))
	holes.make("grille_holes", m["black"])
	slats.make("grille_slats", m["paint"])

	rear(m)
	# The aerial on the left rear corner, on its rubber foot
	foot = P(5.15, 1.04, 1.60)
	Mesh().lathe([(0, 0.045), (0.03, 0.045), (0.05, 0.026), (0.15, 0.018), (0.16, 0.0001)], foot, (0, 0, 1), 16).make("aerial_foot", m["rubber"], smooth=True)
	Mesh().lathe([(0.14, 0.007), (2.0, 0.003), (2.0, 0.0001)], foot, (-0.03, 0, 1), 8).make("aerial", m["steel"], smooth=True)
	# On the fenders (the view from above and the side drawing, p. 64). On the right: the air filter with its pipe to the
	# engine room, the tubes of the gun's cleaning rods, the jack, spare links, a crowbar
	drum = Mesh().lathe([(0, 0.0001), (0, 0.090), (0.012, 0.100), (0.738, 0.100), (0.750, 0.090), (0.750, 0.0001)], P(2.85, -1.335, 1.335), (-1, 0, 0), 32)
	for d in (3.02, 3.43):
		drum.lathe([(-0.014, 0.099), (-0.014, 0.104), (0.014, 0.104), (0.014, 0.099)], P(d, -1.335, 1.335), (1, 0, 0), 32)
		drum.box((d - 0.02, d + 0.02), (-1.40, -1.27), (1.212, 1.250))
	drum.make("stowage_filter", m["paint"], smooth=True)
	tube("stowage_pipe", [P(3.59, -1.335, 1.335), P(3.72, -1.335, 1.335), P(3.80, -1.30, 1.335), P(3.88, -1.20, 1.335), P(3.90, -1.12, 1.335)], 0.040, m["paint"])
	rods = Mesh()
	for y in (-1.170, -1.218):
		rods.rod(P(2.58, y, 1.405), P(4.55, y, 1.405), 0.021, 14)
	for d in (2.70, 3.55, 4.40):
		rods.box((d - 0.015, d + 0.015), (-1.245, -1.125), (1.376, 1.388))
	rods.make("stowage_rods", m["paint"], smooth=True)
	jack = Mesh().rod(P(1.92, -1.29, 1.278), P(2.42, -1.29, 1.278), 0.050, 20).rod(P(2.40, -1.29, 1.278), P(2.55, -1.29, 1.278), 0.030, 16)
	jack.box((1.90, 1.925), (-1.37, -1.21), (1.212, 1.345)).box((2.02, 2.12), (-1.35, -1.23), (1.212, 1.340)).rod(P(2.07, -1.40, 1.30), P(2.07, -1.20, 1.30), 0.014, 10).box((2.46, 2.50), (-1.33, -1.25), (1.212, 1.27))
	jack.make("stowage_jack", m["steel"], smooth=True)
	links = Mesh()
	for d, y in ((1.68, -1.21), (1.68, -1.21 - PITCH), (0.80, -1.05)):
		link(links, Matrix.Translation(P(d, y, 1.254)) @ Matrix.Rotation(math.pi / 2, 4, "Z") @ Matrix.Rotation(math.pi, 4, "X"))
	links.make("stowage_links", m["track"], 0.003, segments=1)
	bar = Mesh().rod(P(0.92, -1.39, 1.226), P(1.36, -1.39, 1.226), 0.013, 10)
	bend = [P(0.92 - 0.05 * math.sin(t), -1.34 - 0.05 * math.cos(t), 1.226) for t in np.linspace(0, math.pi, 9)]
	for a, b in zip(bend, bend[1:]):
		bar.rod(a, b, 0.013, 10)
	bar.make("stowage_crowbar", m["steel"], smooth=True)
	# On the left: the fire extinguisher, the jack's block, the shovel
	bottle = Mesh().lathe([(0, 0.0001), (0, 0.040), (0.012, 0.052), (0.25, 0.052), (0.285, 0.030), (0.295, 0.016), (0.335, 0.016), (0.335, 0.0001)], P(1.22, 1.29, 1.272), (1, 0, 0), 24)
	for d in (1.01, 1.16):
		bottle.lathe([(-0.010, 0.051), (-0.010, 0.056), (0.010, 0.056), (0.010, 0.051)], P(d, 1.29, 1.272), (1, 0, 0), 24)
		bottle.box((d - 0.010, d + 0.010), (1.25, 1.33), (1.212, 1.232))
	bottle.make("stowage_extinguisher", m["paint"], smooth=True)
	block = Mesh().box((1.24, 1.55), (1.150, 1.230), (1.214, 1.420))
	for d in (1.27, 1.505):
		block.box((d, d + 0.022), (1.146, 1.234), (1.212, 1.424))
	block.make("stowage_block", m["paint"], 0.004, segments=1)
	spade = Mesh().rod(P(1.66, 1.385, 1.228), P(2.28, 1.385, 1.228), 0.014, 10)
	spade.prism([(1.44, 1.222), (1.67, 1.222), (1.67, 1.232), (1.44, 1.226)], 1.300, 1.440)
	spade.make("stowage_spade", m["steel"], smooth=True)
	# The joints of the glacis hatches: one round the gearbox, one with round corners over each final drive
	joints = Mesh()
	k = 0.09
	for s in (-1, 1):
		loop = [(d + k * math.cos(math.radians(t)), y + k * math.sin(math.radians(t))) for d, y, start in ((0.90 - k, 0.875 - k, 0), (0.20 + k, 0.875 - k, 90), (0.20 + k, 0.49 + k, 180), (0.90 - k, 0.49 + k, 270)) for t in range(start, start + 91, 15)]
		for (d0, a0), (d1, a1) in zip(loop, loop[1:] + loop[:1]):
			joints.rod(on_glacis(d0, s * a0), on_glacis(d1, s * a1), 0.0022, 6)
	for y in (-0.39, 0.19):
		joints.rod(on_glacis(0.10, y), on_glacis(0.93, y), 0.0022, 6)
	joints.make("glacis_joints", m["black"])
	rims, tyres = Mesh(), Mesh()
	for d in (2.70, 3.18):
		wheel(rims, tyres, d, 1.225 + WHEEL_R, 1, WHEEL_R, 1.22)
	rims.box((2.44, 3.44), (1.275, 1.283), (1.215, 1.36)).box((2.44, 2.455), (1.13, 1.283), (1.215, 1.36)).box((3.425, 3.44), (1.13, 1.283), (1.215, 1.36))
	rims.make("spare_wheels", m["paint"], smooth=True)
	tyres.make("spare_tyres", m["rubber"], smooth=True)


def rear(m):
	# Everything under and on the rear plate: places from the factory's rear view of the G (Spielberger, p. 55),
	# shapes from the two H in Thun and Sofia: a flat plate nearly level with the one above, narrow ledges, no ribs
	back = 5.39
	plate = lambda z: 5.43 - (z - 1.225) * 0.133
	def sheet_of(mesh, outline, z0, z1):
		mesh.loft([(d, y, z0) for d, y in outline], [(d, y, z1) for d, y in outline])
	def arc(mesh, d, z, y0, y1, r0, r1, start, sweep, n=24):
		# A bent bar round the axis (d, z): angles in degrees from the top, positive to the front
		ring = [(y0, r0), (y0, r1), (y1, r1), (y1, r0)]
		at = lambda t: [P(d - math.sin(t) * r, y, z + math.cos(t) * r) for y, r in ring]
		turns = [math.radians(start + sweep * i / n) for i in range(n + 1)]
		pts = [q for t in turns for q in at(t)]
		mesh.add(pts, [(0, 1, 2, 3), tuple(4 * n + i for i in (3, 2, 1, 0))]
			+ [(4 * i + k, 4 * i + (k + 1) % 4, 4 * i + 4 + (k + 1) % 4, 4 * i + 4 + k) for i in range(n) for k in range(4)])

	# The main engine's muffler lies in two cradles, held by straps; its outlet is an open pipe
	d, z, r = 5.58, 1.055, 0.160
	dome = [(0.0, 0.0001), (0.004, 0.07), (0.016, 0.125), (0.034, 0.152), (0.055, r)]
	body = [(-0.77 + a, q) for a, q in dome] + [(0.27 - a, q) for a, q in dome[::-1]]
	muffler = Mesh().lathe(body, P(d, 0, z), (0, 1, 0), 48)
	for y in (-0.70, 0.20):  # the welded end seams
		muffler.lathe([(-0.005, r - 0.002), (-0.003, r + 0.003), (0.003, r + 0.003), (0.005, r - 0.002)], P(d, y, z), (0, 1, 0), 48)
	for y in (-0.50, 0.05):  # from the engine, through the hull
		muffler.rod(P(back - 0.01, y, z), P(d, y, z), 0.045, 18)
	up = Vector((-0.42, 0.34, 0.84)).normalized()
	foot = P(d + 0.06, -0.20, z + 0.10)
	muffler.lathe([(0, 0.046), (0.165, 0.046), (0.165, 0.040), (0.02, 0.040), (0.02, 0.0001)], foot, up, 28)
	# The generator engine's muffler: a flat drum with flanged ends, its pipe on the outer side
	def drum(grow, y0, y1):
		half = [(0.075 * math.cos(t), 0.040 + 0.075 * math.sin(t)) for t in np.linspace(0, math.pi, 9)]
		shape = half + [(-a, -b) for a, b in half]
		muffler.prism([(5.520 + a * (1 + grow / 0.075), 0.985 + b * (1 + grow / 0.115)) for a, b in shape], y0, y1)
	drum(0, 0.35, 0.63)
	drum(0.009, 0.345, 0.357)
	drum(0.009, 0.623, 0.635)
	muffler.rod(P(5.520, 0.63, 0.985), P(5.520, 0.76, 0.985), 0.024, 18).rod(P(5.520, 0.655, 0.985), P(5.520, 0.685, 0.985), 0.038, 6)
	muffler.rod(P(back - 0.01, 0.745, 0.985), P(5.535, 0.745, 0.985), 0.030, 18)
	muffler.make("mufflers", m["rust"], smooth=True)
	Mesh().lathe([(0.021, 0.0001), (0.021, 0.0395), (0.024, 0.0395), (0.024, 0.0001)], foot, up, 24).make("muffler_mouth", m["black"])

	fit = Mesh()
	for y0, y1 in ((0.07, 0.19), (-0.63, -0.49)):
		arc(fit, d, z, y0, y1, r + 0.001, r + 0.007, 108, 144)
		fit.prism([(5.42, 0.812), (5.53, 0.812), (5.62, 0.905), (5.51, 0.905)], y0 + 0.02, y1 - 0.02)
	for y in (0.0, -0.735):
		arc(fit, d, z, y - 0.012, y + 0.012, r + 0.0005, r + 0.0045, -190, 325, 52)
		fit.box((back, 5.50), (y - 0.012, y + 0.012), (1.186, 1.192)).box((5.515, 5.520), (y - 0.012, y + 0.012), (0.806, 0.925))
	for y in (0.42, 0.56):
		fit.prism([(5.520 + a, 0.985 + b) for a, b in ((-0.083, -0.045), (-0.055, -0.108), (0, -0.124), (0.055, -0.108), (0.083, -0.045), (0.083, 0.045), (0.055, 0.108), (0, 0.124), (-0.055, 0.108), (-0.083, 0.045))], y - 0.009, y + 0.009)
		fit.box((back, 5.520), (y - 0.009, y + 0.009), (1.100, 1.106)).box((5.515, 5.521), (y - 0.009, y + 0.009), (0.806, 0.870))
	fit.make("muffler_straps", m["paint"], 0.0015, segments=1)

	# The narrow ledges under the mufflers and along the bottom, and the hitch: two plates that stand out in the middle
	work = Mesh()
	sheet_of(work, [(5.37, 0.90), (5.56, 0.90), (5.56, 0.60), (5.525, 0.42), (5.525, -0.40), (5.56, -0.55), (5.56, -0.90), (5.37, -0.90)], 0.800, 0.812)
	sheet_of(work, [(5.37, 0.90), (5.45, 0.90), (5.45, 0.52), (5.51, 0.36), (5.60, 0.15), (5.60, -0.15), (5.51, -0.36), (5.45, -0.52), (5.45, -0.90), (5.37, -0.90)], 0.480, 0.494)
	sheet_of(work, [(5.37, 0.37), (5.50, 0.37), (5.59, 0.15), (5.59, -0.15), (5.50, -0.37), (5.37, -0.37)], 0.562, 0.576)
	for y in (0.135, -0.135):
		work.box((5.38, 5.575), (y - 0.006, y + 0.006), (0.488, 0.565))
	# On the plate between them: a square cover, the long cover with its round plug, two knobs on brackets
	work.box((back, back + 0.030), (0.215, 0.325), (0.610, 0.750))
	work.bolts([P(back + 0.030, y, z) for y, z in ((0.235, 0.63), (0.305, 0.73))], (-1, 0, 0), 0.012, 0.012)
	def oval(y0, y1, z0, z1, q, h):
		corners = ((y1 - q, z1 - q, 0), (y0 + q, z1 - q, 1), (y0 + q, z0 + q, 2), (y1 - q, z0 + q, 3))
		ring = [(cy + q * math.cos(t), cz + q * math.sin(t)) for cy, cz, k in corners for t in np.linspace(k * math.pi / 2, (k + 1) * math.pi / 2, 6)]
		work.loft([(back - 0.002, *w) for w in ring], [(back + h, *w) for w in ring])
	oval(-0.315, 0.045, 0.600, 0.765, 0.040, 0.010)
	plug = P(back + 0.010, -0.15, 0.682)
	work.lathe([(0, 0.054), (0.012, 0.054), (0.016, 0.048), (0.016, 0.0001)], plug, (-1, 0, 0), 28)
	work.box((back + 0.024, back + 0.040), (-0.158, -0.142), (0.642, 0.722))
	for y, z in ((0.120, 0.715), (-0.375, 0.640)):
		work.lathe([(0, 0.026), (0.010, 0.026), (0.012, 0.013), (0.050, 0.013), (0.055, 0.022), (0.075, 0.022), (0.083, 0.012), (0.083, 0.0001)], P(back, y, z), (-1, 0, 0), 20)
	work.bolts([P(back, y, 0.775) for y in np.linspace(-0.62, 0.62, 9)] + [P(back, y, 1.19) for y in np.linspace(-0.84, 0.84, 8)] + [P(back, y, 0.525) for y in (-0.62, -0.50, 0.50, 0.62)], (-1, 0, 0), 0.011, 0.009)
	work.make("rear_shelf", m["paint"], 0.002, segments=1)
	# The hitch's pin through both plates, its lug and the chain's ring
	pin = Mesh().rod(P(5.545, 0, 0.435), P(5.545, 0, 0.665), 0.020, 18).rod(P(5.545, 0, 0.576), P(5.545, 0, 0.590), 0.034, 18)
	pin.prism([(5.533, 0.655), (5.557, 0.655), (5.557, 0.725), (5.533, 0.725)], -0.028, 0.028)
	pin.make("coupling_pin", m["steel"], 0.003, smooth=True)

	# The idlers' tensioners: a housing on a bolted foot, the notched ring and the splined end
	for s in (-1, 1):
		c = lambda y: P(5.490, s * y, 0.635)
		out = Vector((0, s, 0))
		tension = Mesh().lathe([(0.755, 0.0001), (0.755, 0.092), (0.785, 0.092), (0.800, 0.075), (1.035, 0.075), (1.035, 0.0001)], P(5.490, 0, 0.635), out, 32)
		tension.lathe([(0.690, 0.0001), (0.690, 0.062), (0.712, 0.070), (0.755, 0.070)], P(5.490, 0, 0.635), out, 32)
		tension.rod(c(0.64), c(0.70), 0.048, 6)
		tension.rod(c(0.585), c(0.645), 0.034, 20)
		for t in np.linspace(0, 2 * math.pi, 10, endpoint=False):
			tension.turned((0.012, 0.050, 0.010), Matrix.Translation(c(0.612) + Vector((math.cos(t), 0, math.sin(t))) * 0.034) @ Matrix.Rotation(-t, 4, "Y"))
			tension.turned((0.012, 0.028, 0.018), Matrix.Translation(c(0.770) + Vector((math.cos(t), 0, math.sin(t))) * 0.092) @ Matrix.Rotation(-t, 4, "Y"))
		y0, y1 = sorted((s * 0.72, s * 0.90))
		tension.prism([(back - 0.02, 0.755), (back + 0.012, 0.755), (back + 0.012, 0.515), (back - 0.02, 0.515)], y0, y1)
		for w in (0.80, 0.885):
			tension.prism([(back, 0.750), (5.490, 0.705), (5.490, 0.565), (back, 0.520)], *sorted((s * (w - 0.007), s * (w + 0.007))))
		tension.bolts([P(back + 0.012, s * w, h) for w in (0.735, 0.845) for h in (0.535, 0.735)], (-1, 0, 0), 0.012, 0.010)
		tension.prism([(5.42, 0.710), (5.56, 0.700), (5.44, 0.455), (5.30, 0.455)], *sorted((s * 1.005, s * 1.040)))  # the crank to the idler's axle
		tension.make(f"tensioner_{s}", m["paint"], 0.002, smooth=True, segments=1)
		# The tow hook on the hull's corner, open towards the plate
		hook = Mesh()
		y0, y1 = sorted((s * 0.820, s * 0.862))
		arc(hook, 5.545, 0.985, y0, y1, 0.050, 0.098, 20, 215)
		hook.box((back, 5.545), (y0, y1), (1.036, 1.083)).box((back - 0.01, back + 0.016), sorted((s * 0.775, s * 0.905)), (0.90, 1.12))
		hook.bolts([P(back + 0.016, s * w, h) for w in (0.795, 0.885) for h in (0.92, 1.10)], (-1, 0, 0), 0.012, 0.010)
		hook.make(f"tow_hook_{s}", m["paint"], 0.005)

	# On the superstructure's plate: bolts by the edges, the strip over the joint, a hinged round cover
	face = Vector((-1, 0, 0.133)).normalized()
	top = Mesh()
	for s in (-1, 1):
		top.bolts([P(plate(h), s * w, h) for w, h in ((0.925, 1.27), (0.985, 1.335), (1.05, 1.41), (1.075, 1.48), (1.075, 1.56), (0.955, 1.56), (0.955, 1.48), (0.90, 1.38))], face, 0.012, 0.010)
	top.prism([(plate(1.232) - 0.004, 1.232), (plate(1.232) + 0.010, 1.232), (plate(1.268) + 0.010, 1.268), (plate(1.268) - 0.004, 1.268)], -0.88, 0.88)
	cover = P(plate(1.315), -0.52, 1.315)
	top.lathe([(0, 0.078), (0.012, 0.078), (0.016, 0.070), (0.016, 0.0001)], cover, face, 32)
	top.box((plate(1.315) - 0.004, plate(1.315) + 0.018), (-0.43, -0.375), (1.27, 1.36)).rod(cover + Vector((-0.02, 0.0, 0)), cover + Vector((-0.02, 0.12, 0)), 0.010, 10)
	top.bolts([P(plate(h) + 0.018, -0.40, h) for h in (1.29, 1.34)], face, 0.009, 0.008)
	# The night-march tail lamp on the left fender: a narrow housing between two flanges, a hood over its windows
	top.rod(P(5.27, 1.24, 1.21), P(5.27, 1.24, 1.245), 0.026, 14)
	top.rod(P(5.27, 1.155, 1.272), P(5.27, 1.325, 1.272), 0.031, 20)
	for y in (1.150, 1.182, 1.298, 1.330):
		top.rod(P(5.27, y - 0.004, 1.272), P(5.27, y + 0.004, 1.272), 0.036, 20)
	top.prism([(5.27, 1.304), (5.325, 1.292), (5.325, 1.286), (5.27, 1.298)], 1.186, 1.294)
	# The reflector on the left flap
	slope = Vector((-0.282, 0, 0.49)).normalized()
	spot = P(5.815, 1.176, 0.976)
	top.lathe([(-0.004, 0.036), (0.012, 0.036), (0.014, 0.030), (0.008, 0.028), (0.008, 0.0001)], spot, slope, 24)
	top.make("rear_fittings", m["paint"], 0.002, segments=1)

	# The tow cable: wound in a figure of eight between two hooks, its eyes over them
	mid, half, height = -0.36, 0.56, 1.475
	coil = []
	for i in range(97):
		t = math.pi / 4 + 4 * math.pi * i / 96
		k = i / 96
		h = height + 0.074 * (1 - 0.16 * k) * math.sin(2 * t)
		coil.append(P(plate(h) + 0.020 + 0.034 * k + 0.013 * (1 + math.sin(t)), mid + half * (1 - 0.05 * k) * math.cos(t), h))
	rope("tow_cable", coil, m["cable"], 0.0082, 0.0064)
	eyes, hooks = Mesh(), Mesh()
	for e in (-1, 1):  # long pointed thimbles, 17 cm by 10
		y = mid + e * 0.505
		off = plate(height) + 0.086
		loop = [P(off, y + e * 0.048 * math.cos(t), height + 0.048 * math.sin(t)) for t in np.linspace(-1.85, 1.85, 13)]
		neck = y - e * 0.125
		loop = [P(off, neck, height - 0.010)] + loop + [P(off, neck, height + 0.010)]
		for u, v in zip(loop, loop[1:]):
			eyes.rod(u, v, 0.0135, 10)
		eyes.rod(P(off, neck + e * 0.012, height), P(off - 0.012, neck - e * 0.13, height), 0.0225, 14)
		eyes.rod(P(off - 0.012, neck - e * 0.12, height), P(off - 0.045, neck - e * 0.23, height - 0.004), 0.0145, 10)
		peg = P(plate(height) - 0.01, y + e * 0.022, height)
		hooks.rod(peg, P(off + 0.020, y + e * 0.022, height), 0.013, 14)
		hooks.lathe([(0, 0.0001), (0, 0.022), (0.005, 0.024), (0.010, 0.020), (0.010, 0.0001)], P(off + 0.018, y + e * 0.022, height), (-1, 0, 0), 20)
	eyes.make("tow_cable_eyes", m["cable"], smooth=True)
	hooks.make("cable_hooks", m["paint"], 0.002, segments=1)


def rope(name, points, mat, r=0.0072, strand=0.0056, lay=0.10, strands=6):
	# A wire rope: strands wound round the path, one turn every `lay` metres
	points = [Vector(p) for p in points]
	walked = [0.0]
	for a, b in zip(points, points[1:]):
		walked.append(walked[-1] + (b - a).length)
	ways = np.linspace(0, walked[-1], int(walked[-1] / lay * 9))
	line_at = [Vector([np.interp(w, walked, [p[i] for p in points]) for i in range(3)]) for w in ways]
	cu = bpy.data.curves.new(name, "CURVE")
	cu.dimensions, cu.bevel_depth, cu.bevel_resolution = "3D", strand, 1
	for k in range(strands):
		sp = cu.splines.new("POLY")
		sp.points.add(len(ways) - 1)
		for i, w in enumerate(ways):
			ahead = (line_at[min(i + 1, len(ways) - 1)] - line_at[max(i - 1, 0)]).normalized()
			u = ahead.cross(Vector((1, 0, 0))).normalized()
			v = ahead.cross(u)
			t = 2 * math.pi * (w / lay + k / strands)
			sp.points[i].co = (*(line_at[i] + (u * math.cos(t) + v * math.sin(t)) * r), 1)
	ob = bpy.data.objects.new(name, cu)
	cu.materials.append(mat)
	bpy.context.collection.objects.link(ob)
	PARTS.append(ob)


def tube(name, points, r, mat):
	cu = bpy.data.curves.new(name, "CURVE")
	cu.dimensions, cu.bevel_depth, cu.bevel_resolution, cu.resolution_u = "3D", r, 3, 10
	sp = cu.splines.new("NURBS")
	sp.points.add(len(points) - 1)
	for q, p in zip(sp.points, points):
		q.co = (*p, 1)
	sp.use_endpoint_u, sp.order_u = True, 4
	ob = bpy.data.objects.new(name, cu)
	cu.materials.append(mat)
	bpy.context.collection.objects.link(ob)
	PARTS.append(ob)


# ---- turret

def turret(m):
	Mesh().lathe([(0, 0.0001), (0, 0.95), (0.05, 0.95), (0.05, 0.0001)], P(3.10, 0, 1.652), (0, 0, 1), 56).make("turret_ring", m["paint"])
	# The front plate is a hexagon, widest above its middle; under that corner a triangle is cut back
	# to the side plate (F, S, V)
	half = lambda s: [(2.08, s * 0.69, 1.70), (2.51, s * 0.956, 1.70), (3.02, s * 0.98, 1.70), (3.72, s * 0.98, 1.70), (4.09, s * 0.74, 1.70),
		(2.124, s * 0.85, 1.952), (2.17, s * 0.762, 2.21), (3.02, s * 0.76, 2.335), (3.70, s * 0.76, 2.335), (3.98, s * 0.60, 2.315)]
	shell = Mesh().add([P(*p) for s in (1, -1) for p in half(s)], [f for o in (0, 10) for f in (
		(o + 0, o + 5, o + 1), (o + 1, o + 5, o + 6, o + 7, o + 2), (o + 2, o + 7, o + 8, o + 3), (o + 3, o + 8, o + 9, o + 4))] + [
		(0, 10, 15, 16, 6, 5), (4, 9, 19, 14), (6, 16, 17, 7), (7, 17, 18, 8), (8, 18, 19, 9), (0, 1, 2, 3, 4, 14, 13, 12, 11, 10)])
	shell.make("turret", m["paint"], 0.009)
	# The gunner's visor in the front plate, a faceted hood over its port, the sight's hole beside it, lifting eyes on the sides
	face = (P(2.08, 0, 1.70) - P(2.17, 0, 2.21)).cross(Vector((0, 1, 0))).normalized()
	face = face if face.x > 0 else -face
	frame = Matrix.Translation(P(2.147, 0.625, 2.085)) @ face.to_track_quat("Z", "Y").to_matrix().to_4x4()
	low = [(0.050, 0.088), (0.078, 0.046), (0.077, -0.045), (0.054, -0.082)]
	high = [(0.020, 0.036), (0.046, 0.012), (0.049, -0.045), (0.042, -0.082)]
	bits = Mesh()
	bits.add([frame @ Vector((x, y, h)) for side, h in ((low, -0.010), (low, 0.022), (high, 0.078)) for x, y in side + [(-x, y) for x, y in side[::-1]]],
		[tuple(range(8)), tuple(range(16, 24))] + [(o + i, o + (i + 1) % 8, o + 8 + (i + 1) % 8, o + 8 + i) for o in (0, 8) for i in range(8)])
	Mesh().add([frame @ Vector((x, y, h)) for h in (-0.01, 0.004) for x, y in ((-0.050, -0.124), (0.050, -0.124), (0.050, -0.078), (-0.050, -0.078))], BOX).make("sight_port", m["black"], 0.003)
	for s in (-1, 1):
		for z in (2.20, 2.26):
			bits.rod(P(2.42, s * (0.98 - (z - 1.70) * 0.3465 - 0.03), z), P(2.42, s * (0.98 - (z - 1.70) * 0.3465 + 0.035), z), 0.014, 10)
		bits.rod(P(2.42, s * 0.815, 2.195), P(2.42, s * 0.795, 2.265), 0.013, 10)
	welds = Mesh()
	for s in (-1, 1):
		corner = [(2.17, 0.762, 2.21), (2.124, 0.85, 1.952), (2.08, 0.69, 1.70)]
		for a, b in ((corner[0], corner[1]), (corner[1], corner[2]), (corner[1], (2.51, 0.956, 1.70)), (corner[0], (3.02, 0.76, 2.335))):
			steps = line((a[0], s * a[1], a[2]), (b[0], s * b[1], b[2]), 26)
			for u, v in zip(steps, steps[1:]):  # ripples of the bead
				welds.rod(P(*u), P(*v), 0.0042, 6)
	welds.make("turret_welds", m["paint"], smooth=True)
	bits.make("turret_bits", m["paint"], 0.003, segments=1)
	at = P(2.128, 0.485, 1.99)
	Mesh().rod(at - face * 0.02, at + face * 0.004, 0.022, 14).make("sight_hole", m["black"])
	# The stowage bin
	bow = [(4.36, 0.58), (4.45, 0.53), (4.53, 0.43), (4.59, 0.29), (4.62, 0.15), (4.63, 0.0)]
	def tray(grow, front, low, high):
		half = [(d + grow, y + grow) for d, y in bow[:-1]] + [(bow[-1][0] + grow, 0)]
		plan = [(front, 0.60 + grow)] + half + [(d, -y) for d, y in half[-2::-1]] + [(front, -0.60 - grow)]
		return Mesh().loft([(d, y, low(d)) for d, y in plan], [(d, y, high(d)) for d, y in plan])
	fall = lambda d: 2.27 - (d - 3.96) * 0.05
	tray(0.0, 4.00, lambda d: 1.76, fall).make("bin", m["paint"], 0.008)
	tray(0.014, 3.97, lambda d: fall(d) - 0.022, lambda d: fall(d) + 0.012).make("bin_lid", m["paint"], 0.005)

	# The cupola: a cast drum with five vision blocks, a hinged lid
	c = P(3.54, 0, 2.362)
	drum = Mesh().lathe([(-0.05, 0.0001), (-0.05, 0.395), (0, 0.405), (0.030, 0.405), (0.036, 0.380), (0.060, 0.380), (0.072, 0.402), (0.150, 0.402), (0.190, 0.372), (0.200, 0.352), (0.215, 0.352), (0.222, 0.375), (0.262, 0.375),
		(0.270, 0.365), (0.270, 0.310), (0.258, 0.305), (0.258, 0.0001)], c, (0, 0, 1), 64)
	drum.lathe([(0.255, 0.298), (0.285, 0.298), (0.300, 0.280), (0.312, 0.10), (0.312, 0.0001)], c, (0, 0, 1), 56)
	drum.rod(c + Vector((-0.33, -0.07, 0.285)), c + Vector((-0.33, 0.07, 0.285)), 0.024)
	slots = Mesh()
	for k in range(5):
		t = 2 * math.pi * (k + 0.5) / 5
		frame = Matrix.Translation(c) @ Matrix.Rotation(t, 4, "Z")
		drum.turned((0.070, 0.185, 0.135), frame @ Matrix.Translation((0.372, 0, 0.122)))
		slots.turned((0.006, 0.120, 0.013), frame @ Matrix.Translation((0.4065, 0, 0.128)))
	drum.make("cupola", m["paint"], 0.006)
	slots.make("cupola_slots", m["black"])
	# The rail of the anti-aircraft machine gun mount, clamped round the drum
	rail = Mesh().lathe([(0.226 + 0.010 * math.cos(t), 0.412 + 0.010 * math.sin(t)) for t in np.linspace(0, 2 * math.pi, 9)], c, (0, 0, 1), 64)
	for k in range(5):
		frame = Matrix.Translation(c) @ Matrix.Rotation(2 * math.pi * k / 5, 4, "Z")
		rail.turned((0.055, 0.030, 0.020), frame @ Matrix.Translation((0.395, 0, 0.238)))
	# The gun's holder, folded at the back as on 825: a clamp, two sprung arms, the cradle on top
	frame = Matrix.Translation(c) @ Matrix.Rotation(2.75, 4, "Z")
	rail.turned((0.060, 0.120, 0.050), frame @ Matrix.Translation((0.428, 0, 0.226)))
	rail.turned((0.030, 0.050, 0.130), frame @ Matrix.Translation((0.462, 0.0, 0.165)))
	for y in (-0.045, 0.045):
		arm = [Vector((0.435, y, 0.24)), Vector((0.452, y * 1.05, 0.33)), Vector((0.478, y * 0.95, 0.43)), Vector((0.482, y * 0.8, 0.50)), Vector((0.462, y * 0.55, 0.555)), Vector((0.425, y * 0.35, 0.575))]
		for a, b in zip(arm, arm[1:]):
			rail.rod(frame @ a, frame @ b, 0.0085, 10)
		rail.rod(frame @ Vector((0.435, y * 1.25, 0.232)), frame @ Vector((0.435, y * 0.75, 0.232)), 0.019, 12)
	rail.turned((0.075, 0.048, 0.012), frame @ Matrix.Translation((0.415, 0, 0.572)))
	for y in (-0.024, 0.024):
		rail.turned((0.060, 0.006, 0.050), frame @ Matrix.Translation((0.410, y, 0.596)))
	rail.make("aa_rail", m["gunmetal"], smooth=True)

	roof = Mesh()
	roof.lathe([(0, 0.13), (0.045, 0.125), (0.060, 0.10), (0.060, 0.0001)], P(2.72, -0.22, 2.285), (0, 0, 1), 28)
	roof.lathe([(0, 0.075), (0.02, 0.075), (0.028, 0.06), (0.028, 0.0001)], P(2.78, 0.36, 2.295), (0, 0, 1), 20)
	for d, y in ((2.45, 0.46), (2.45, -0.46), (3.82, 0.60), (3.82, -0.60)):
		roof.prism([(d - 0.05, 2.22), (d - 0.03, 2.35), (d + 0.03, 2.35), (d + 0.05, 2.22)], y - 0.012, y + 0.012)
	roof.bolts([P(d, s * (0.47 + (d - 2.2) * 0.27), 2.212 + (d - 2.17) * 0.147) for s in (-1, 1) for d in np.arange(2.3, 3.0, 0.14)], (0, 0, 1), 0.011, 0.012)
	roof.make("roof_fittings", m["paint"], smooth=True)
	# The side doors: visible through the open front of the skirts
	doors = Mesh()
	slits = Mesh()
	for s in (-1, 1):
		frame = Matrix.Translation(P(3.375, s * 0.878, 1.99)) @ Matrix.Rotation(s * math.atan2(0.22, 0.635), 4, "X")
		for e in (-1, 1):
			doors.turned((0.248, 0.026, 0.38), frame @ Matrix.Translation((e * 0.127, 0, 0)))
			for h in (-0.12, 0, 0.12):
				doors.turned((0.045, 0.040, 0.050), frame @ Matrix.Translation((e * 0.262, s * 0.004, h)))
		doors.turned((0.135, 0.050, 0.095), frame @ Matrix.Translation((0.125, s * 0.022, 0.045)))
		doors.turned((0.100, 0.034, 0.100), frame @ Matrix.Translation((-0.120, s * 0.018, 0.045)))
		slits.turned((0.085, 0.004, 0.010), frame @ Matrix.Translation((0.125, s * 0.048, 0.045)))
	slits.make("door_slits", m["black"])
	doors.make("turret_doors", m["paint"], 0.008)

	# The mantlet and the L/48 gun
	o = GUN_Y
	arc = lambda r, a: [(2.165 - r * math.cos(t), 1.97 + r * math.sin(t)) for t in np.linspace(-a, a, 13)]
	Mesh().prism(arc(0.195, 1.35), -0.445, 0.445).make("rotor", m["paint"], 0.004)
	Mesh().prism(arc(0.250, 1.05) + arc(0.205, 1.05)[::-1], -0.405, 0.405).make("mantlet", m["paint"], 0.006)
	box = Mesh().loft([(1.96, -0.285, 1.795), (1.96, 0.285, 1.795), (1.96, 0.285, 2.140), (1.96, -0.285, 2.140)], [(1.765, -0.225, 1.825), (1.765, 0.225, 1.825), (1.765, 0.225, 2.105), (1.765, -0.225, 2.105)])
	box.bolts([P(1.765, y, z) for y in (-0.185, 0.185) for z in (1.855, 2.075)], (1, 0, 0), 0.018, 0.016)
	box.make("mantlet_face", m["paint"], 0.022, segments=3)
	coax = P(1.925, -0.335, 2.035)
	Mesh().lathe([(-0.06, 0.066), (0.012, 0.064), (0.022, 0.050), (0.092, 0.048), (0.102, 0.042), (0.102, 0.029), (0.0, 0.029)], coax, Vector((1, 0, 0)), 32).make("coax_sleeve", m["paint"], smooth=True)
	tank_mg(coax - Vector((0.06, 0, 0)), Vector((1, 0, 0)), 0.125).make("coax", m["gunmetal"], smooth=True)
	fwd = Vector((1, 0, 0))
	base = P(1.96, o, GUN_Z)
	gun = Mesh().lathe([(0, 0.142), (0.38, 0.140), (0.40, 0.128), (0.405, 0.110), (0.93, 0.106), (0.945, 0.090), (0.95, 0.078), (1.98 + 0.72, 0.062), (2.72, 0.062)], base, fwd, 40)
	gun.make("gun", m["paint"], smooth=True)
	# The muzzle brake: baffles joined by the top and the bottom, open at the sides
	tip = P(MUZZLE, o, GUN_Z)
	brake = Mesh().lathe([(-0.40, 0.062), (-0.395, 0.080), (-0.310, 0.080), (-0.290, 0.088), (-0.285, 0.050)], tip, fwd, 40)
	brake.lathe([(-0.248, 0.046), (-0.248, 0.112), (-0.236, 0.129), (-0.205, 0.129), (-0.190, 0.116), (-0.186, 0.046)], tip, fwd, 40)
	brake.lathe([(-0.062, 0.046), (-0.062, 0.112), (-0.030, 0.112), (-0.006, 0.096), (0.0, 0.080), (0.0, 0.056), (-0.012, 0.047), (-0.062, 0.046)], tip, fwd, 40)
	for start in (-0.95, math.pi - 0.95):
		brake.lathe([(-0.295, 0.070), (-0.295, 0.086), (-0.240, 0.110), (-0.050, 0.112), (-0.050, 0.070), (-0.295, 0.070)], tip, fwd, 18, start, 1.90)
	brake.make("muzzle_brake", m["paint"], smooth=True)
	Mesh().lathe([(-0.290, 0.0001), (-0.290, 0.050)], tip, fwd, 24).make("bore", m["black"])


# ---- Schürzen

# Their joints fall between the rail's pairs of teeth, as on 825; the top edge hides the teeth's tips
SKIRT_PLATES = (0.34, 1.60, 2.59, 3.565, 4.56, 5.56)
SKIRT_TOP, SKIRT_LOW = 1.695, 0.53
# The rail behind them, from the drawing on p. 64 of Spielberger: where it bends, its teeth and its brackets
RAIL = (0.53, 0.99, 5.00, 5.50)
TEETH = (0.71, 1.41, 1.79, 2.41, 2.77, 3.37, 3.76, 4.38, 4.76, 5.41)
BRACKETS = (1.46, 2.355, 3.77, 4.98)


def rail_top(d):
	return float(np.interp(d, (0.53, 0.99, 5.00, 5.50), (1.453, 1.563, 1.563, 1.453)))


# The turret's skirt, from above (Spielberger, p. 64): flat plates that spread from the front to the doors,
# then one smooth bow round the back. The front's top edge falls a little forwards
TURRET_SKIRT = {"y": 1.27, "front": 1.985, "narrow": 0.965, "bend": 3.12, "rear": 4.74, "low": 1.76, "top": 2.28, "front_top": 2.21}


def turret_bow(t):
	# The bow's outside on the left at t from 0 (the doors) to 1 (the middle of the back): (d, y)
	k = TURRET_SKIRT
	a, b, c, e = (1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t ** 3
	return k["bend"] + (k["rear"] - k["bend"]) * (0.55 * b + c + e), k["y"] * (a + 0.80 * b + 0.55 * c)


def turret_plan():
	# The whole outside from the left front corner round the back to the right one, with the length walked
	k = TURRET_SKIRT
	left = [(k["front"], k["narrow"])] + [turret_bow(t) for t in np.linspace(0, 1, 49)]
	plan = left + [(d, -y) for d, y in left[-2::-1]]
	walked = [0.0]
	for a, b in zip(plan, plan[1:]):
		walked.append(walked[-1] + math.dist(a, b))
	return plan, walked


def on_turret_skirt(at, z, out):
	# The point `at` metres along the plan from its left front corner, `out` in front of the plate
	plan, walked = turret_plan()
	i = min(max(int(np.searchsorted(walked, at)), 1), len(plan) - 1)
	a, b = plan[i - 1], plan[i]
	t = (at - walked[i - 1]) / (walked[i] - walked[i - 1])
	size = math.dist(a, b)
	n = (-(b[1] - a[1]) / size, (b[0] - a[0]) / size)
	return P(a[0] + (b[0] - a[0]) * t + n[0] * out, a[1] + (b[1] - a[1]) * t + n[1] * out, z)


def bent(mesh, start, end, low, top, inside, outside, step=0.03):
	# A plate laid along the skirt's plan; `top` may be a function of the way along
	n = max(1, round((end - start) / step))
	ways = [start + (end - start) * i / n for i in range(n + 1)]
	pts = [on_turret_skirt(w, z, o) for w in ways for z, o in ((low, inside), (low, outside), (top(w) if callable(top) else top, outside), (top(w) if callable(top) else top, inside))]
	return mesh.add(pts, [(0, 1, 2, 3), tuple(4 * n + i for i in (3, 2, 1, 0))] + [(4 * i + k, 4 * i + (k + 1) % 4, 4 * i + 4 + (k + 1) % 4, 4 * i + 4 + k) for i in range(n) for k in range(4)])


def skirts(m):
	for s in (-1, 1):
		for i, (a, b) in enumerate(zip(SKIRT_PLATES, SKIRT_PLATES[1:])):
			y = SKIRT_Y + (0.010 if i % 2 else 0)
			profile = [(a - 0.015, SKIRT_TOP), (b + 0.015, SKIRT_TOP), (b + 0.015, SKIRT_LOW), (a - 0.015, SKIRT_LOW)]
			if i == 0:  # cut away over the sprocket
				profile = [(0.52, 1.595), (1.10, SKIRT_TOP), (b + 0.015, SKIRT_TOP), (b + 0.015, SKIRT_LOW), (0.80, 0.68), (0.42, 0.96), (0.34, 1.16), (0.34, 1.32), (0.47, 1.55)]
			if i == 4:
				profile = [(a - 0.015, SKIRT_TOP), (b, SKIRT_TOP - 0.11), (b, SKIRT_LOW + 0.22), (a - 0.015, SKIRT_LOW)]
			plate = Mesh().prism(profile, *sorted((s * y, s * (y + 0.005))))
			# The small loop by its front corner and the bolt of its stay, both seen on 825
			d, z = (a + 0.08, SKIRT_TOP - 0.05) if i else (0.62, 1.55)
			for d0, d1, z0, z1 in ((d, d + 0.012, z - 0.075, z), (d + 0.058, d + 0.070, z - 0.075, z), (d, d + 0.070, z - 0.087, z - 0.075)):
				plate.prism([(d0, z0), (d1, z0), (d1, z1), (d0, z1)], *sorted((s * (y + 0.004), s * (y + 0.013))))
			plate.bolts([P((max(a, 0.6) + b) / 2, s * (y + 0.005), 1.14)], (0, s, 0), 0.014, 0.009)
			plate.make(f"skirt_{s}_{i}", m["paint"], 0.002, segments=1)
		# The rail, an angle iron whose ends fall away, and the teeth the plates hang on by a strap
		rail = Mesh()
		for depth, y0, y1 in ((0.050, 1.604, 1.610), (0.006, 1.555, 1.610)):
			rail.prism([(d, rail_top(d)) for d in RAIL] + [(d, rail_top(d) - depth) for d in RAIL[::-1]], *sorted((s * y0, s * y1)))
		for d in TEETH:
			fall = rail_top(d + 0.085) - rail_top(d - 0.085)
			at = lambda e, h: (d + e, rail_top(d) + e / 0.17 * fall + h)
			rail.prism([at(-0.085, -0.02), at(0.085, -0.02), at(0.085, 0), at(0.006, 0.130), at(-0.006, 0.130), at(-0.085, 0)], *sorted((s * 1.610, s * 1.616)))
			for e0, e1, y1 in ((-0.090, 0.090, 1.608), (-0.090, -0.080, 1.642), (0.080, 0.090, 1.642)):
				rail.prism([at(e0, 0.010), at(e1, 0.010), at(e1, 0.032), at(e0, 0.032)], *sorted((s * 1.603, s * y1)))
		rail.make(f"skirt_rail_{s}", m["paint"], 0.0015, segments=1)
		# The brackets: a flat strip from under the rail, in and down to the hull's wall, then down it to the fender
		for i, d in enumerate(BRACKETS):
			wall = 1.448 if d < 4 else 1.510  # the engine room's sides lean in below 1.47
			strip = [(1.606, 1.558), (1.550, 1.558), (1.128, wall), (1.128, 1.210), (1.137, 1.210), (1.137, wall - 0.007), (1.552, 1.549), (1.606, 1.549)]
			arm = Mesh().loft(*[[(d + e, s * y, z) for y, z in strip] for e in (-0.035, 0.035)])
			arm.bolts([P(d, s * 1.137, z) for z in (1.27, 1.39)], (0, s, 0), 0.012, 0.009)
			arm.make(f"skirt_bracket_{s}_{i}", m["paint"], 0.0015, segments=1)
	k = TURRET_SKIRT
	whole = turret_plan()[1][-1]
	front = math.dist((k["front"], k["narrow"]), (k["bend"], k["y"]))
	bent(Mesh(), front, whole - front, k["low"], k["top"], -0.008, 0.0).make("turret_skirt_rear", m["paint"], smooth=True)
	for s in (-1, 1):
		way = lambda w: w if s > 0 else whole - w
		def along(mesh, a, b, *rest):
			return bent(mesh, *sorted((way(a), way(b))), *rest)
		slope = lambda w: k["front_top"] + (k["top"] - k["front_top"]) * min(1.0, (w if s > 0 else whole - w) / front)
		along(Mesh(), 0.0, front, k["low"], slope, -0.008, 0.0).make(f"turret_skirt_{s}", m["paint"])
		# The plate that closes the skirt's front, cut to the turret's slope
		tri = [(k["front"], k["narrow"] - 0.004, k["front_top"]), (k["front"], k["narrow"] - 0.004, k["low"]), (k["front"] + 0.06, 0.70, k["low"])]
		Mesh().add([P(d + e, s * y, z) for e in (0, 0.007) for d, y, z in tri], ring_faces(3)).make(f"turret_skirt_front_{s}", m["paint"])
		# The door's two leaves with their hinges, the flat struts to the turret's roof
		hold = Mesh()
		first, last = front + 0.02, front + 0.75
		middle = (first + last) / 2
		for a, b in ((first, middle - 0.003), (middle + 0.003, last)):
			along(hold, a, b, k["low"] + 0.012, k["top"] - 0.012, -0.001, 0.004)
		for w, e in ((first, 1), (last, -1)):
			for z in (1.865, 2.175):
				hold.rod(on_turret_skirt(way(w), z - 0.028, 0.010), on_turret_skirt(way(w), z + 0.028, 0.010), 0.011, 10)
				along(hold, *sorted((w, w + e * 0.085)), z - 0.018, z + 0.018, 0.003, 0.009)
				along(hold, *sorted((w, w - e * 0.055)), z - 0.018, z + 0.018, -0.001, 0.008)
		for d in (2.42, 2.76):
			reach = k["narrow"] + (k["y"] - k["narrow"]) * (d - k["front"]) / (k["bend"] - k["front"])
			hold.box((d - 0.018, d + 0.018), sorted((s * 0.74, s * (reach - 0.006))), (2.205, 2.211))
		hold.loft([(3.74, s * 0.70, 2.262), (3.78, s * 0.70, 2.262), (3.90, s * 1.012, 2.262), (3.86, s * 1.030, 2.262)][::s],
			[(3.74, s * 0.70, 2.268), (3.78, s * 0.70, 2.268), (3.90, s * 1.012, 2.268), (3.86, s * 1.030, 2.268)][::s])
		hold.make(f"turret_skirt_fittings_{s}", m["paint"], 0.0015, segments=1)


# ---- markings: painted on, a hair above the plate

# The numbers' outlines in mm, 130 wide and 400 high: tall, narrow and stencilled, as on 825 in the photograph
DIGITS = {
	"8": [[(28, 0), (102, 0), (130, 28), (130, 176), (106, 200), (130, 224), (130, 372), (102, 400), (28, 400), (0, 372), (0, 224), (24, 200), (0, 176), (0, 28)],
		[(44, 36), (86, 36), (94, 44), (94, 162), (78, 178), (52, 178), (36, 162), (36, 44)], [(52, 222), (78, 222), (94, 238), (94, 356), (86, 364), (44, 364), (36, 356), (36, 238)]],
	"2": [[(0, 0), (130, 0), (130, 36), (42, 36), (124, 208), (130, 240), (130, 372), (102, 400), (28, 400), (0, 372), (0, 305), (36, 305), (36, 356), (44, 364), (86, 364), (94, 356), (94, 244), (88, 222), (0, 46)]],
	"5": [[(0, 400), (130, 400), (130, 364), (36, 364), (36, 248), (102, 248), (130, 220), (130, 28), (102, 0), (28, 0), (0, 28), (0, 95), (36, 95), (36, 44), (44, 36), (86, 36), (94, 44), (94, 204), (86, 212), (0, 212)]],
}


def number(name, text, at, z, mat):
	# `at`: where its middle is along the turret skirt's plan. Read from outside, that way runs to the right
	mesh = Mesh()
	start = at - (len(text) * 0.130 + (len(text) - 1) * 0.052) / 2
	def bar(a, b, w=0.0048):
		a, b = Vector(a), Vector(b)
		v = (b - a).normalized() * w
		n = Vector((-v.y, v.x))
		a, b = a - v * 0.8, b + v * 0.8
		mesh.add([on_turret_skirt(p.x, z + p.y, 0.003) for p in (a - n, b - n, b + n, a + n)], [(0, 1, 2, 3)])
	for i, c in enumerate(text):
		for ring in DIGITS[c]:
			pts = [Vector((start + i * 0.182 + x / 1000, y / 1000 - 0.200)) for x, y in ring]
			for a, b in zip(pts, pts[1:] + pts[:1]):
				if (b - a).length > 0.17:  # the stencil's bridges
					mid, gap = (a + b) / 2, (b - a).normalized() * 0.009
					bar(a, mid - gap)
					bar(mid + gap, b)
				else:
					bar(a, b)
	return mesh.make(name, mat)


def markings(m, cross=False):
	whole = turret_plan()[1][-1]
	for name, at in (("number_1", 0.72), ("number_rear", whole / 2), ("number_-1", whole - 0.72)):
		number(name, "825", at, 2.0, m["white"])
	for s in (-1, 1):
		if not cross:
			continue
		y = SKIRT_Y + 0.007
		d, z, size = 2.83, 1.12, 0.40
		for mat, arm, thick, lift in ((m["white"], size, size * 0.40, 0.002), (m["cross"], size * 0.985, size * 0.24, 0.003)):
			yy = s * (y + lift)
			quad = lambda dd, zz: [P(d - dd, yy, z - zz), P(d + dd, yy, z - zz), P(d + dd, yy, z + zz), P(d - dd, yy, z + zz)]
			Mesh().add(quad(arm / 2, thick / 2), [(0, 1, 2, 3)]).add([p + Vector((0, s * 0.0004, 0)) for p in quad(thick / 2, arm / 2)], [(0, 1, 2, 3)]).make(f"cross_{s}_{'black' if mat is m['cross'] else 'white'}", mat)


# ---- materials

class Nodes:
	def __init__(self, name):
		self.m = bpy.data.materials.new(name)
		self.m.use_nodes = True
		self.t = self.m.node_tree
		self.bsdf = self.t.nodes["Principled BSDF"]
		self.at = self.new("ShaderNodeTexCoord").outputs["Object"]

	def new(self, kind, **props):
		n = self.t.nodes.new(kind)
		for k, v in props.items():
			setattr(n, k, v)
		return n

	def put(self, socket, v):
		if hasattr(v, "is_output"):
			self.t.links.new(v, socket)
		elif isinstance(v, tuple) and len(v) == 3 and socket.type == "RGBA":
			socket.default_value = (*v, 1)
		else:
			socket.default_value = v

	def math(self, op, a, b=0.0):
		n = self.new("ShaderNodeMath", operation=op)
		self.put(n.inputs[0], a)
		self.put(n.inputs[1], b)
		return n.outputs[0]

	def noise(self, scale, stretch=(1, 1, 1), offset=(0, 0, 0), detail=4.0, rough=0.55, distort=0.0):
		mp = self.new("ShaderNodeMapping")
		mp.inputs["Scale"].default_value, mp.inputs["Location"].default_value = stretch, offset
		self.put(mp.inputs["Vector"], self.at)
		n = self.new("ShaderNodeTexNoise")
		self.put(n.inputs["Vector"], mp.outputs["Vector"])
		for k, v in (("Scale", scale), ("Detail", detail), ("Roughness", rough), ("Distortion", distort)):
			n.inputs[k].default_value = v
		return n.outputs["Fac"]

	def step(self, v, a, b):
		n = self.new("ShaderNodeMapRange", interpolation_type="SMOOTHSTEP")
		self.put(n.inputs["Value"], v)
		n.inputs["From Min"].default_value, n.inputs["From Max"].default_value = a, b
		return n.outputs["Result"]

	def mix(self, f, a, b, blend="MIX"):
		n = self.new("ShaderNodeMix", data_type="RGBA", blend_type=blend)
		self.put(n.inputs["Factor"], f)
		self.put(n.inputs[6], a)
		self.put(n.inputs[7], b)
		return n.outputs[2]

	def edges(self, radius=0.012):
		# 1 on the edges of the plates: where the rounded normal leaves the flat one
		b = self.new("ShaderNodeBevel", samples=4)
		b.inputs["Radius"].default_value = radius
		g = self.new("ShaderNodeNewGeometry")
		d = self.new("ShaderNodeVectorMath", operation="DOT_PRODUCT")
		self.put(d.inputs[0], b.outputs["Normal"])
		self.put(d.inputs[1], g.outputs["Normal"])
		return self.step(self.math("SUBTRACT", 1.0, d.outputs["Value"]), 0.015, 0.12)

	def cavity(self, distance=0.12):
		ao = self.new("ShaderNodeAmbientOcclusion", samples=6)
		ao.inputs["Distance"].default_value = distance
		return self.math("SUBTRACT", 1.0, self.step(ao.outputs["AO"], 0.25, 0.85))

	def height(self):
		n = self.new("ShaderNodeSeparateXYZ")
		self.put(n.inputs[0], self.new("ShaderNodeNewGeometry").outputs["Position"])
		return n.outputs["Z"]

	def finish(self, colour, rough, metal=0.0, bump=None, strength=0.1):
		self.put(self.bsdf.inputs["Base Color"], colour)
		self.put(self.bsdf.inputs["Roughness"], rough)
		self.put(self.bsdf.inputs["Metallic"], metal)
		if bump is not None:
			b = self.new("ShaderNodeBump")
			b.inputs["Strength"].default_value, b.inputs["Distance"].default_value = strength, 0.004
			self.put(b.inputs["Height"], bump)
			self.put(self.bsdf.inputs["Normal"], b.outputs["Normal"])
		return self.m


SCHEMES = {
	# base, first and second camouflage colour (linear)
	"dunkelgelb": ((0.37, 0.285, 0.135), (0.075, 0.095, 0.042), (0.105, 0.045, 0.024)),
	"plain": ((0.37, 0.285, 0.135),) * 3,
}
DUST = (0.215, 0.160, 0.100)


def painted(name, scheme, camouflage=True, dirt=1.0):
	n = Nodes(name)
	base, green, brown = SCHEMES[scheme]
	colour = base
	if camouflage:
		# Sprayed by hand: soft, upright, wavy blotches
		g = n.step(n.noise(1.75, (1, 0.8, 0.50), (3.1, 0, 0.4), 2.0, 0.5, 0.7), 0.525, 0.575)
		b = n.step(n.noise(1.85, (1, 0.8, 0.50), (11.7, 4.0, 2.0), 2.0, 0.5, 0.7), 0.555, 0.605)
		colour = n.mix(n.math("MULTIPLY", g, 0.93), colour, green)
		colour = n.mix(n.math("MULTIPLY", b, 0.93), colour, brown)
	# Faded patches and rain streaks
	fade = n.step(n.noise(1.3, detail=6), 0.3, 0.75)
	colour = n.mix(n.math("MULTIPLY", fade, 0.22), colour, (0.42, 0.36, 0.24))
	streak = n.step(n.noise(9.0, (1, 1, 0.07), detail=5), 0.52, 0.75)
	colour = n.mix(n.math("MULTIPLY", streak, 0.28), colour, (0.09, 0.065, 0.04))
	# Grime in the corners, chipped edges, dust from the ground up
	colour = n.mix(n.math("MULTIPLY", n.cavity(), 0.62), colour, (0.055, 0.042, 0.028))
	chips = n.math("MULTIPLY", n.edges(), n.step(n.noise(16.0, detail=8, rough=0.7), 0.46, 0.55))
	specks = n.step(n.noise(34.0, detail=6, rough=0.75), 0.655, 0.675)
	chips = n.math("MAXIMUM", chips, n.math("MULTIPLY", specks, 0.8))
	colour = n.mix(n.math("MULTIPLY", chips, 0.85), colour, (0.13, 0.105, 0.085))
	low = n.math("SUBTRACT", 1.0, n.step(n.math("ADD", n.height(), n.math("MULTIPLY", n.noise(4.0, detail=9, rough=0.65), 1.1)), 0.95, 2.15))
	colour = n.mix(n.math("MULTIPLY", low, 0.85 * dirt), colour, DUST)
	# Mud thrown up by the tracks: thick and hard-edged low down, spatter higher
	mud_line = n.math("ADD", n.height(), n.math("MULTIPLY", n.noise(5.5, detail=10, rough=0.72, offset=(7, 1, 0)), 1.5))
	mud = n.math("SUBTRACT", 1.0, n.step(mud_line, 1.34, 1.46))
	spatter = n.math("MULTIPLY", n.step(n.noise(26.0, detail=4, rough=0.6, offset=(2, 9, 4)), 0.66, 0.69), n.math("SUBTRACT", 1.0, n.step(n.height(), 0.9, 1.7)))
	colour = n.mix(n.math("MULTIPLY", n.math("MAXIMUM", mud, spatter), 0.88), colour, (0.105, 0.072, 0.044))
	rough = n.math("ADD", 0.58, n.math("MULTIPLY", n.noise(7.0, detail=5), 0.30))
	return n.finish(colour, rough, 0.0, n.noise(130.0, detail=3), 0.10)


def materials(scheme="dunkelgelb"):
	track = Nodes("track")
	rust = track.step(track.noise(14.0, detail=7, rough=0.65), 0.42, 0.68)
	colour = track.mix(rust, (0.060, 0.050, 0.043), (0.115, 0.060, 0.032))
	colour = track.mix(track.math("MULTIPLY", track.cavity(0.05), 0.7), colour, (0.20, 0.155, 0.10))
	shine = track.edges(0.006)
	colour = track.mix(track.math("MULTIPLY", shine, 0.5), colour, (0.30, 0.28, 0.26))
	track_m = track.finish(colour, 0.62, track.math("MULTIPLY", shine, 0.7))

	rubber = Nodes("rubber")
	c = rubber.mix(rubber.math("MULTIPLY", rubber.step(rubber.noise(6.0, detail=6), 0.40, 0.70), 0.60), (0.022, 0.021, 0.020), DUST)
	rubber_m = rubber.finish(c, 0.85)

	steel = Nodes("steel")
	c = steel.mix(steel.step(steel.noise(12.0, detail=5), 0.45, 0.7), (0.075, 0.070, 0.065), (0.11, 0.065, 0.040))
	steel_m = steel.finish(c, 0.48, 0.55)

	greasy = Nodes("cable")
	c = greasy.mix(greasy.step(greasy.noise(18.0, detail=6), 0.42, 0.68), (0.040, 0.036, 0.032), (0.085, 0.050, 0.030))
	cable_m = greasy.finish(greasy.mix(greasy.math("MULTIPLY", greasy.cavity(0.01), 0.5), c, (0.10, 0.075, 0.05)), 0.72, 0.25)

	blued = Nodes("gunmetal")
	worn = blued.math("MULTIPLY", blued.math("MULTIPLY", blued.edges(0.0012), 0.6), blued.step(blued.noise(60.0, detail=5), 0.38, 0.58))
	c = blued.mix(worn, blued.mix(blued.step(blued.noise(25.0, detail=6), 0.40, 0.70), (0.020, 0.021, 0.024), (0.046, 0.040, 0.035)), (0.26, 0.25, 0.24))
	gun_m = blued.finish(c, blued.math("ADD", 0.42, blued.math("MULTIPLY", blued.noise(40.0, detail=4), 0.18)), 0.55)

	old = Nodes("rust")
	c = old.mix(old.step(old.noise(5.0, detail=9, rough=0.72), 0.40, 0.62), (0.034, 0.028, 0.025), (0.110, 0.046, 0.022))
	c = old.mix(old.math("MULTIPLY", old.step(old.noise(19.0, detail=8, rough=0.7, offset=(3, 1, 7)), 0.52, 0.66), 0.7), c, (0.175, 0.078, 0.034))
	c = old.mix(old.math("MULTIPLY", old.step(old.noise(3.2, detail=7, offset=(8, 2, 4)), 0.46, 0.66), 0.45), c, DUST)
	rust_m = old.finish(c, 0.92, 0.0, old.noise(70.0, detail=8, rough=0.7), 0.7)

	def flat(name, colour, wear):
		n = Nodes(name)
		c = n.mix(n.math("MULTIPLY", n.step(n.noise(11.0, detail=7, rough=0.7), 0.48, 0.66), wear), colour, (0.24, 0.19, 0.11))
		return n.finish(c, 0.8)
	return {
		"paint": painted("paint", scheme), "gear": painted("gear", scheme, False, 1.15), "track": track_m, "rubber": rubber_m,
		"steel": steel_m, "gunmetal": gun_m, "cable": cable_m, "rust": rust_m, "black": flat("black", (0.006, 0.006, 0.006), 0.0),
		"white": flat("white", (0.62, 0.60, 0.54), 0.55), "cross": flat("cross", (0.016, 0.016, 0.017), 0.35),
	}


def build(m, cross=False):
	PARTS.clear()
	tracks(m)
	running_gear(m)
	hull(m)
	turret(m)
	skirts(m)
	markings(m, cross)
	for ob in PARTS:
		if ob.name.startswith(("turret", "bin", "cupola", "roof_", "mantlet", "rotor", "coax", "gun", "muzzle", "bore", "aa_", "sight", "door_", "number")):
			ob.location.y += TURRET_Y
	root = bpy.data.objects.new("panzer_iv_h", None)
	bpy.context.collection.objects.link(root)
	for ob in PARTS:
		ob.parent = root
	return root


# ---- the studio: a field under a hazy sky

def ground():
	rng = np.random.default_rng(4)
	n = Nodes("soil")
	soil = n.mix(n.step(n.noise(0.7, detail=8), 0.35, 0.7), (0.16, 0.115, 0.070), (0.27, 0.21, 0.135))
	soil = n.mix(n.math("MULTIPLY", n.step(n.noise(0.35, detail=6, offset=(5, 2, 0)), 0.46, 0.60), 0.75), soil, (0.105, 0.115, 0.045))
	mat = n.finish(soil, 0.95, 0.0, n.noise(14.0, detail=12, rough=0.7), 1.0)
	n.t.nodes["Bump"].inputs["Distance"].default_value = 0.05
	size, k = 160, 260
	xs = np.sign(np.linspace(-1, 1, k)) * np.abs(np.linspace(-1, 1, k)) ** 2.2 * size
	gx, gy = np.meshgrid(xs, xs)
	far = np.clip((np.hypot(gx, gy) - 5) / 12, 0, 1)
	gz = (0.05 * np.sin(gx * 0.9 + 1.3 * np.sin(gy * 0.5)) + 0.35 * np.sin(gx * 0.06 + 1) * np.cos(gy * 0.05)) * far
	me = bpy.data.meshes.new("field")
	idx = np.arange(k * k).reshape(k, k)
	faces = np.stack([idx[:-1, :-1], idx[:-1, 1:], idx[1:, 1:], idx[1:, :-1]], -1).reshape(-1, 4)
	me.from_pydata(np.stack([gx, gy, gz], -1).reshape(-1, 3).tolist(), [], faces.tolist())
	me.shade_smooth()
	field = bpy.data.objects.new("field", me)
	me.materials.append(mat)
	bpy.context.collection.objects.link(field)
	# Grass: bent blades in tufts, dense near the camera's side of the field, none under the tank
	count, blades = 30000, 11
	r, a = 2.0 + 26 * rng.random(count) ** 0.75, rng.uniform(0, 2 * math.pi, count)
	tx, ty = r * np.cos(a), r * np.sin(a)
	patch = np.sin(tx * 0.8 + 1) * np.cos(ty * 0.7) + 0.6 * np.sin(tx * 0.31 - ty * 0.43)
	keep = ((np.abs(tx) > 3.9) | (np.abs(ty) > 2.1)) & (rng.random(count) < np.clip(0.75 + 0.5 * patch, 0.15, 1))
	x, y = np.repeat(tx[keep], blades), np.repeat(ty[keep], blades)
	n_b = len(x)
	a, r, h = rng.uniform(0, 6.28, n_b), rng.uniform(0, 0.13, n_b), rng.uniform(0.05, 0.21, n_b)
	x, y = x + np.cos(a) * r, y + np.sin(a) * r
	b, w, l = rng.uniform(0, 6.28, n_b), 0.0045, h * rng.uniform(0.2, 0.8, n_b)
	dx, dy = np.cos(b), np.sin(b)
	low, mid = np.full(n_b, -0.02), l * 0.35
	corners = [(x - dy * w, y + dx * w, low), (x + dy * w, y - dx * w, low), (x + dx * mid + dy * w * 0.7, y + dy * mid - dx * w * 0.7, h * 0.65),
		(x + dx * mid - dy * w * 0.7, y + dy * mid + dx * w * 0.7, h * 0.65), (x + dx * l, y + dy * l, h)]
	v = np.stack([np.stack(c, -1) for c in corners], 1).reshape(-1, 3).tolist()
	f = [q for i in range(0, n_b * 5, 5) for q in ((i, i + 1, i + 2, i + 3), (i + 3, i + 2, i + 4))]
	g = Nodes("grass")
	blade = g.finish(g.mix(g.step(g.noise(1.1, detail=4), 0.35, 0.65), (0.125, 0.135, 0.045), (0.29, 0.235, 0.105)), 0.8)
	me = bpy.data.meshes.new("grass")
	me.from_pydata(v, [], f)
	me.materials.append(blade)
	bpy.context.collection.objects.link(bpy.data.objects.new("grass", me))


def sky(sun_turn):
	sc = bpy.context.scene
	w = bpy.data.worlds.new("sky")
	w.use_nodes = True
	t = w.node_tree
	bg = t.nodes["Background"]
	# Bright haze at the horizon, a cooler grey blue above
	co, sep, ramp = t.nodes.new("ShaderNodeTexCoord"), t.nodes.new("ShaderNodeSeparateXYZ"), t.nodes.new("ShaderNodeValToRGB")
	t.links.new(co.outputs["Generated"], sep.inputs[0])
	t.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
	e = ramp.color_ramp.elements
	e[0].color, e[1].color, e[1].position = (0.70, 0.74, 0.77, 1), (0.16, 0.27, 0.45, 1), 0.6
	t.links.new(ramp.outputs["Color"], bg.inputs["Color"])
	bg.inputs["Strength"].default_value = 0.75
	sc.world = w
	sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
	sun.data.energy, sun.data.angle, sun.data.color = 4.6, math.radians(1.2), (1.0, 0.93, 0.82)
	sun.rotation_euler = (math.radians(48), 0, math.radians(sun_turn))
	sc.collection.objects.link(sun)


# name: camera position, the point looked at, the lens in mm, the sun's turn
VIEWS = {
	"turret": ((6.2, 2.6, 2.5), (1.0, 0.1, 2.0), 75, 150),
	"nose": ((7.4, 1.9, 1.7), (2.3, 0.15, 1.05), 62, 150),
	"hero": ((9.6, 7.2, 2.2), (0.35, 0, 1.18), 62, 165),
	"left": ((-3.2, 11.5, 2.4), (0.35, 0, 1.15), 62, 200),
	"front": ((11.5, 1.6, 2.1), (0, 0, 1.15), 75, 60),
	"rear": ((-9.2, 6.6, 3.3), (-0.2, 0, 1.05), 62, 215),
	"top": ((6.4, 5.4, 7.6), (0.2, 0, 1.0), 55, 118),
}


def studio(view, samples, width):
	sc = bpy.context.scene
	at, to, lens, sun = VIEWS[view]
	if "cam" not in bpy.data.objects:
		sky(sun)
		sc.collection.objects.link(bpy.data.objects.new("cam", bpy.data.cameras.new("cam")))
	cam = bpy.data.objects["cam"]
	bpy.data.objects["sun"].rotation_euler.z = math.radians(sun)
	cam.location = at
	cam.rotation_euler = (Vector(to) - Vector(at)).to_track_quat("-Z", "Y").to_euler()
	cam.data.lens = lens
	cam.data.dof.use_dof, cam.data.dof.focus_distance, cam.data.dof.aperture_fstop = True, (Vector(to) - Vector(at)).length - 1.0, 4.0
	sc.camera = cam
	sc.render.engine = "CYCLES"
	sc.cycles.samples, sc.cycles.use_denoising = samples, True
	prefs = bpy.context.preferences.addons["cycles"].preferences
	prefs.compute_device_type = "METAL"
	prefs.get_devices()
	for d in prefs.devices:
		d.use = d.type == "METAL"
	sc.cycles.device = "GPU"
	sc.render.use_persistent_data = True
	sc.render.resolution_x, sc.render.resolution_y = width, int(width * 0.6)
	sc.view_settings.view_transform = "AgX"
	sc.view_settings.look = "AgX - Medium High Contrast"
	sc.view_settings.exposure = 0.5


def main(args):
	bpy.ops.wm.read_factory_settings(use_empty=True)
	out = os.path.abspath(args[0])
	build(materials(os.environ.get("SCHEME", "dunkelgelb")))
	ground()
	if out.endswith(".blend"):
		studio("hero", 64, 1600)
		for screen in bpy.data.screens:
			for area in screen.areas:
				if area.type == "VIEW_3D":
					area.spaces[0].shading.type = "MATERIAL"
					area.spaces[0].region_3d.view_perspective = "CAMERA"
		bpy.data.objects["grass"].hide_viewport = True  # slow to turn round; it still renders
		bpy.ops.wm.save_as_mainfile(filepath=out)
		print("saved", out)
		return
	for view in args[1:] or VIEWS:
		studio(view, int(os.environ.get("SAMPLES", 48)), int(os.environ.get("WIDTH", 1000)))
		bpy.context.scene.render.filepath = f"{out}_{view}.png"
		bpy.ops.render.render(write_still=True)
		print("wrote", bpy.context.scene.render.filepath, flush=True)


if __name__ == "__main__":
	main(sys.argv[sys.argv.index("--") + 1:])
