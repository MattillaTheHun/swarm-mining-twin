class_name Fracture
extends RefCounted
## Cuts a slab of rock into angular pieces that fit together exactly (a 3D Voronoi pattern).
## Scatter n points in the slab; each piece is the region nearer to its own point than to any other,
## so every cut is the flat plane halfway between two points. The pieces start as an intact slab.

static func slab(rng: RandomNumberGenerator, size: Vector3, n: int) -> Array:
	## [{mesh, points, center}]: points are relative to the piece's own centre, center is in the slab.
	var h := size * 0.5
	var seeds: Array[Vector3] = []
	for k in n:
		seeds.append(Vector3(rng.randf_range(-h.x, h.x), rng.randf_range(-h.y, h.y), rng.randf_range(-h.z, h.z)))
	# the slab's own outside: box sides knocked slightly askew and corners broken off, so it never reads as a box
	var skin: Array[Plane] = [Plane(Vector3.DOWN, h.y)]
	for s in [[Vector3.RIGHT, h.x], [Vector3.LEFT, h.x], [Vector3.UP, h.y], [Vector3.BACK, h.z], [Vector3.FORWARD, h.z]]:
		var tilt := Vector3(rng.randf_range(-0.16, 0.16), rng.randf_range(-0.16, 0.16), rng.randf_range(-0.16, 0.16))
		skin.append(Plane((s[0] + tilt).normalized(), s[1] * rng.randf_range(0.92, 1.0)))
	for sx in [-1.0, 1.0]:
		for sy in [0.0, 1.0]:
			var nrm := Vector3(sx, sy * rng.randf_range(0.4, 1.0), rng.randf_range(0.5, 1.0)).normalized()
			skin.append(Plane(nrm, nrm.abs().dot(h) * rng.randf_range(0.72, 0.85)))
	var out: Array = []
	for k in n:
		var planes: Array[Plane] = skin.duplicate()
		for j in n:
			if j != k:
				var nrm := (seeds[j] - seeds[k]).normalized()
				planes.append(Plane(nrm, nrm.dot((seeds[j] + seeds[k]) * 0.5)))
		var pts := Geometry3D.compute_convex_mesh_points(planes)
		if pts.size() < 4:
			continue
		var ctr := Vector3.ZERO
		for p in pts:
			ctr += p
		ctr /= pts.size()
		var st := SurfaceTool.new()
		st.begin(Mesh.PRIMITIVE_TRIANGLES)
		for pl in planes:
			_face(st, pl, pts, ctr)
		var local := PackedVector3Array()
		for p in pts:
			local.append((p - ctr) * 0.97)      # a hair of clearance, so pieces don't start jammed together
		out.append({"mesh": st.commit(), "points": local, "center": ctr})
	return out


static func _face(st: SurfaceTool, pl: Plane, pts: PackedVector3Array, ctr: Vector3) -> void:
	## The piece's corners that lie on this plane, sorted around their middle, as a triangle fan.
	var on: Array[Vector3] = []
	var mid := Vector3.ZERO
	for p in pts:
		if absf(pl.distance_to(p)) < 1e-4:
			on.append(p)
			mid += p
	if on.size() < 3:
		return
	mid /= on.size()
	var u := (on[0] - mid).normalized()
	var w := pl.normal.cross(u)
	on.sort_custom(func(a, b): return atan2((a - mid).dot(w), (a - mid).dot(u)) > atan2((b - mid).dot(w), (b - mid).dot(u)))
	for k in range(1, on.size() - 1):
		for p in [on[0], on[k], on[k + 1]]:
			st.set_normal(pl.normal)
			st.add_vertex(p - ctr)
