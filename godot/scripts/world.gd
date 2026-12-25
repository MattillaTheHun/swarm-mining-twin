class_name World
extends Node3D
## The mine slice as a diorama: one rock block per 0.5 m cell, carved away as the swarm digs,
## backfill blocks where drifts were filled, the yard with charging bays, and the decline to the surface.

var BLOCK_H := 0.72           # metres: the slab is cut away just above the drift roof (set from the replay)
var HIDDEN := Transform3D(Basis().scaled(Vector3(0.001, 0.001, 0.001)), Vector3(0, -50, 0))

var rp: Replay
var rock_mm: MultiMesh
var fill_mm: MultiMesh
var fill_mi: MultiMeshInstance3D
var rock_mat: ShaderMaterial
var astar := AStarGrid2D.new()
var open_now := PackedByteArray()    # what is applied right now: 0 rock, 1 open, 2 filled
var open_img: Image                  # 1 open drift, 0.5 backfilled, 0..0.24 rock (partly cut): rock walls break back from dug cells
var FILL_H := 0.432                   # top of the backfill: the rock blocks' fourth vertex row (3/5 of BLOCK_H)
var fill_stones_mm: MultiMesh         # loose stones on top of waste-rock fill
var fill_stone_slots := {}           # cell index -> [first instance, count]
var open_tex: ImageTexture
var rubble_mm: MultiMesh             # loose gravel on the drift floors
var rubble_slots := {}               # cell index -> [first instance, transforms]
var floor_mat: ShaderMaterial
var tracks := PackedByteArray()       # RGBA per cell: how driven-on its east, west, south and north sides are
var tracks_tex: ImageTexture
var _track_i := 0                    # how many of the replay's track events are drawn
var applied_t := -1
var walls := {}                       # cell index -> StaticBody3D: rock beside an open drift, so loose rock stays in it
var wall_shape: BoxShape3D
var _cut_t := -1
var _cutting := {}                    # cell index -> what open_img shows for it


func update_cuts(t: float) -> void:
	## Move the wall back in every cell a digger is cutting, at the rate the log says it was cut.
	var dirty := false
	if int(t) != _cut_t:
		_cut_t = int(t)
		var now := {}
		for i in rp.cuts:
			if t >= rp.cuts[i][0] - 1 and _cut_t < rp.cuts[i][1]:
				now[i] = _cutting.get(i, 0.0)
		for i in _cutting:
			if not now.has(i) and open_now[i] == 0:
				open_img.set_pixel(i % rp.w, i / rp.w, Color(0, 0, 0))
				dirty = true
		_cutting = now
	for i in _cutting:
		var k := 0.24 * rp.cut_frac(i, t)
		if absf(k - _cutting[i]) > 0.003:
			_cutting[i] = k
			open_img.set_pixel(i % rp.w, i / rp.w, Color(k, 0, 0))
			dirty = true
	if dirty:
		open_tex.update(open_img)


func _place_wall(i: int) -> void:
	var c := i % rp.w
	var r := i / rp.w
	var beside_open := (c > 0 and open_now[i - 1] == 1) or (c + 1 < rp.w and open_now[i + 1] == 1) \
		or (r > 0 and open_now[i - rp.w] == 1) or (r + 1 < rp.h and open_now[i + rp.w] == 1)
	var want := open_now[i] != 1 and beside_open
	if want == walls.has(i):
		return
	if not want:
		walls[i].queue_free()
		walls.erase(i)
		return
	if wall_shape == null:
		wall_shape = BoxShape3D.new()
		wall_shape.size = Vector3(rp.cell, BLOCK_H * 2.0, rp.cell)     # taller than the drift: nothing hops out
	var body := StaticBody3D.new()
	var cs := CollisionShape3D.new()
	cs.shape = wall_shape
	body.add_child(cs)
	body.position = cell_pos(c, r, BLOCK_H)
	add_child(body)
	walls[i] = body


func build(replay: Replay) -> void:
	rp = replay
	var n := rp.w * rp.h
	open_now.resize(n)
	open_now.fill(255)
	astar.region = Rect2i(0, 0, rp.w, rp.h)
	astar.cell_size = Vector2(1, 1)
	astar.diagonal_mode = AStarGrid2D.DIAGONAL_MODE_NEVER
	astar.default_compute_heuristic = AStarGrid2D.HEURISTIC_MANHATTAN
	astar.update()
	BLOCK_H = rp.drift_h + 0.02
	open_img = Image.create(rp.w, rp.h, false, Image.FORMAT_R8)
	open_img.fill(Color(0, 0, 0))
	open_tex = ImageTexture.create_from_image(open_img)
	_build_rock()
	_build_rubble()
	_build_fill()
	_build_floor_and_base()
	_build_portal()
	_build_bays_and_floor()
	apply(0)


func cell_pos(c: float, r: float, y := 0.0) -> Vector3:
	return Vector3((c + 0.5) * rp.cell, y, (r + 0.5) * rp.cell)


func center() -> Vector3:
	return Vector3(rp.w * rp.cell * 0.5, 0.0, rp.h * rp.cell * 0.5)


func _build_rock() -> void:
	var box := BoxMesh.new()
	box.size = Vector3(rp.cell, BLOCK_H, rp.cell)
	box.subdivide_width = 4
	box.subdivide_depth = 4
	box.subdivide_height = 4
	rock_mat = ShaderMaterial.new()
	rock_mat.shader = load("res://shaders/rock.gdshader")
	rock_mat.set_shader_parameter("grade_max", rp.grade_max)
	rock_mat.set_shader_parameter("cutoff", rp.cutoff)
	rock_mat.set_shader_parameter("block_h", BLOCK_H)
	rock_mat.set_shader_parameter("grid", Vector2(rp.w, rp.h))
	rock_mat.set_shader_parameter("cell", rp.cell)
	rock_mat.set_shader_parameter("open_tex", open_tex)
	# rock properties as a smooth field, so rock types blend with natural boundaries instead of 0.5 m squares
	var props := Image.create(rp.w, rp.h, false, Image.FORMAT_RGBA8)
	for r in rp.h:
		for c in rp.w:
			var i := rp.idx(c, r)
			props.set_pixel(c, r, Color(clampf(rp.ucs[i] / 250.0, 0, 1), clampf(rp.grade[i] / rp.grade_max, 0, 1), rp.leach[i], 1.0))
	rock_mat.set_shader_parameter("rock_tex", ImageTexture.create_from_image(props))
	var tex_path := "res://assets/textures/rock_diff.jpg"
	if ResourceLoader.exists(tex_path):
		rock_mat.set_shader_parameter("rock_albedo", load(tex_path))
		rock_mat.set_shader_parameter("use_tex", 1.0)
	box.material = rock_mat
	rock_mm = MultiMesh.new()
	rock_mm.transform_format = MultiMesh.TRANSFORM_3D
	rock_mm.use_custom_data = true
	rock_mm.mesh = box
	rock_mm.instance_count = rp.w * rp.h
	var rng := RandomNumberGenerator.new()
	rng.seed = 7
	for r in rp.h:
		for c in rp.w:
			var i := rp.idx(c, r)
			rock_mm.set_instance_custom_data(i, Color(clampf(rp.grade[i] / rp.grade_max, 0, 1),
				clampf(rp.ucs[i] / 250.0, 0, 1), rp.leach[i], rng.randf()))
			rock_mm.set_instance_transform(i, HIDDEN)
	var mmi := MultiMeshInstance3D.new()
	mmi.name = "Rock"
	mmi.multimesh = rock_mm
	add_child(mmi)


static func make_pebble_mesh(rng: RandomNumberGenerator, segs := 6, rings := 3) -> ArrayMesh:
	## A small faceted stone: a coarse sphere, squashed and jittered (flat-shaded).
	var sm := SphereMesh.new()
	sm.radius = 0.5
	sm.height = 1.0
	sm.radial_segments = segs
	sm.rings = rings
	var arr := sm.get_mesh_arrays()
	var verts: PackedVector3Array = arr[Mesh.ARRAY_VERTEX]
	var idx: PackedInt32Array = arr[Mesh.ARRAY_INDEX]
	var stretch := Vector3(rng.randf_range(0.85, 1.25), rng.randf_range(0.55, 0.8), rng.randf_range(0.8, 1.15))
	var jit := {}
	for vi in verts.size():
		var key := Vector3i(roundi(verts[vi].x * 1000), roundi(verts[vi].y * 1000), roundi(verts[vi].z * 1000))
		if not jit.has(key):
			jit[key] = Vector3(rng.randf_range(-0.14, 0.14), rng.randf_range(-0.12, 0.12), rng.randf_range(-0.14, 0.14))
		verts[vi] = verts[vi] * stretch + jit[key]
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	for ii in idx:
		st.add_vertex(verts[ii])
	st.generate_normals()
	return st.commit()


func rock_color(i: int, rng: RandomNumberGenerator) -> Color:
	## The colour of broken rock from cell i (sRGB), matching the rock shader's palette.
	var u := rp.ucs[i]
	var c := Color(0.40, 0.35, 0.28).lerp(Color(0.33, 0.31, 0.28), smoothstep(35.0, 100.0, u))
	c = c.lerp(Color(0.27, 0.285, 0.31), smoothstep(100.0, 165.0, u))
	c = c.lerp(Color(0.15, 0.155, 0.17), smoothstep(190.0, 215.0, u))
	if rp.grade[i] >= rp.cutoff:
		c = c.lerp(Color(0.46, 0.36, 0.24), 0.35)
	# broken pieces read darker than a lit rock face; flat vertex colour has none of its shading
	var k := rng.randf_range(0.55, 0.9)
	return Color(c.r * k, c.g * k, c.b * k)


func _build_rubble() -> void:
	# loose gravel along the walls of every drift ever dug; more of it in crumbly rock
	var rng := RandomNumberGenerator.new()
	rng.seed = 11
	var mesh := make_pebble_mesh(rng, 6, 3)
	var mat := StandardMaterial3D.new()
	mat.vertex_color_use_as_albedo = true
	mat.vertex_color_is_srgb = true
	mat.roughness = 0.92
	mesh.surface_set_material(0, mat)
	var plan := {}
	var total := 0
	for i in rp.w * rp.h:
		if rp.yard[i] == 1 or (rp.dug_tick[i] < 0 and rp.initial[i] == 0):
			continue
		rng.seed = 1000 + i
		var weak := 1.0 - smoothstep(40.0, 190.0, rp.ucs[i])
		var n := int(round(lerpf(7.0, 24.0, weak)))
		var xf: Array = []
		var cols: Array = []
		var ctr := cell_pos(i % rp.w, i / rp.w, 0.0)
		for k in n:
			var s: float
			var pos: Vector2
			if rng.randf() < 0.7:
				# against a wall
				var side := rng.randi() % 4
				var along := rng.randf_range(-0.23, 0.23)
				var off := rp.cell * 0.5 - rng.randf_range(0.0, 0.07)
				pos = [Vector2(off, along), Vector2(-off, along), Vector2(along, off), Vector2(along, -off)][side]
				s = rng.randf_range(0.015, 0.05)
				if rng.randf() < 0.06 * (0.3 + weak):
					s = rng.randf_range(0.05, 0.085)   # a spalled slab
			else:
				pos = Vector2(rng.randf_range(-0.22, 0.22), rng.randf_range(-0.22, 0.22))
				s = rng.randf_range(0.008, 0.022)
			var b := Basis(Vector3(rng.randf(), rng.randf(), rng.randf()).normalized(), rng.randf() * TAU)
			b = b.scaled(Vector3(s, s * rng.randf_range(0.55, 0.9), s * rng.randf_range(0.8, 1.1)))
			xf.append(Transform3D(b, ctr + Vector3(pos.x, s * 0.22, pos.y)))
			cols.append(rock_color(i, rng))
		plan[i] = [total, xf, cols]
		total += n
	rubble_mm = MultiMesh.new()
	rubble_mm.transform_format = MultiMesh.TRANSFORM_3D
	rubble_mm.use_colors = true
	rubble_mm.mesh = mesh
	rubble_mm.instance_count = total
	for i in plan:
		var slot: Array = plan[i]
		for k in slot[1].size():
			rubble_mm.set_instance_transform(slot[0] + k, HIDDEN)
			rubble_mm.set_instance_color(slot[0] + k, slot[2][k])
		rubble_slots[i] = [slot[0], slot[1]]
	var mmi := MultiMeshInstance3D.new()
	mmi.name = "Rubble"
	mmi.multimesh = rubble_mm
	add_child(mmi)


func _build_fill() -> void:
	# the same block as the rock (size and vertex rows), so the fill can meet the broken walls exactly;
	# the shader folds everything above FILL_H onto the fill's top
	FILL_H = BLOCK_H * 3.0 / 5.0
	var box := BoxMesh.new()
	box.size = Vector3(rp.cell, BLOCK_H, rp.cell)
	box.subdivide_width = 4
	box.subdivide_depth = 4
	box.subdivide_height = 4
	var mat := ShaderMaterial.new()
	mat.shader = load("res://shaders/fill.gdshader")
	mat.set_shader_parameter("block_h", BLOCK_H)
	mat.set_shader_parameter("fill_h", FILL_H)
	mat.set_shader_parameter("grid", Vector2(rp.w, rp.h))
	mat.set_shader_parameter("cell", rp.cell)
	mat.set_shader_parameter("open_tex", open_tex)
	box.material = mat
	fill_mm = MultiMesh.new()
	fill_mm.transform_format = MultiMesh.TRANSFORM_3D
	fill_mm.use_colors = true
	fill_mm.mesh = box
	fill_mm.instance_count = rp.w * rp.h
	for i in rp.w * rp.h:
		fill_mm.set_instance_transform(i, HIDDEN)
		var paste := rp.fill_type[i] == 3
		fill_mm.set_instance_color(i, Color(0.52, 0.51, 0.47) if paste else Color(0.27, 0.26, 0.25))
	fill_mi = MultiMeshInstance3D.new()
	var mmi := fill_mi
	mmi.name = "Backfill"
	mmi.multimesh = fill_mm
	add_child(mmi)
	# loose stones on top of the waste-rock fill
	var rng := RandomNumberGenerator.new()
	rng.seed = 23
	var pm := make_pebble_mesh(rng, 7, 4)
	var smat := StandardMaterial3D.new()
	smat.vertex_color_use_as_albedo = true
	smat.vertex_color_is_srgb = true
	smat.roughness = 0.9
	pm.surface_set_material(0, smat)
	var total := 0
	for i in rp.w * rp.h:
		if rp.fill_tick[i] >= 0 and rp.fill_type[i] == 2:
			fill_stone_slots[i] = [total, 14]
			total += 14
	fill_stones_mm = MultiMesh.new()
	fill_stones_mm.transform_format = MultiMesh.TRANSFORM_3D
	fill_stones_mm.use_colors = true
	fill_stones_mm.mesh = pm
	fill_stones_mm.instance_count = total
	for i in fill_stone_slots:
		rng.seed = 5000 + i
		var slot: Array = fill_stone_slots[i]
		for k in slot[1]:
			fill_stones_mm.set_instance_transform(slot[0] + k, HIDDEN)
			fill_stones_mm.set_instance_color(slot[0] + k, rock_color(i, rng))
	var smi := MultiMeshInstance3D.new()
	smi.name = "FillStones"
	smi.multimesh = fill_stones_mm
	mmi.add_child(smi)


static func fill_mound(x: float, z: float) -> float:
	## Same hummocks as fill.gdshader's mound().
	return 0.016 * sin(x * 5.3 + 1.1) * sin(z * 4.7 + 2.3) + 0.008 * sin(x * 11.0 - z * 9.0 + 0.7)


func _place_fill_stones(i: int) -> void:
	## Loose stones on a waste-rock fill cell, sitting on the surface the fill shader draws
	## (which slumps toward open neighbours, so this depends on them).
	if not fill_stone_slots.has(i):
		return
	var slot: Array = fill_stone_slots[i]
	var shown := open_now[i] == 2
	var c := i % rp.w
	var r := i / rp.w
	var hc := rp.cell * 0.5
	var open_px := c + 1 < rp.w and open_now[i + 1] == 1
	var open_nx := c > 0 and open_now[i - 1] == 1
	var open_pz := r + 1 < rp.h and open_now[i + rp.w] == 1
	var open_nz := r > 0 and open_now[i - rp.w] == 1
	var rng := RandomNumberGenerator.new()
	rng.seed = 7000 + i
	var ctr := cell_pos(c, r, 0.0)
	for k in slot[1]:
		var lx := rng.randf_range(-hc + 0.03, hc - 0.03)
		var lz := rng.randf_range(-hc + 0.03, hc - 0.03)
		var s := rng.randf_range(0.025, 0.05) if rng.randf() < 0.85 else rng.randf_range(0.05, 0.08)
		var b := Basis(Vector3(rng.randf(), rng.randf(), rng.randf()).normalized(), rng.randf() * TAU)
		b = b.scaled(Vector3(s, s * rng.randf_range(0.55, 0.85), s * rng.randf_range(0.8, 1.1)))
		if not shown:
			fill_stones_mm.set_instance_transform(slot[0] + k, HIDDEN)
			continue
		var ex := smoothstep(hc - 0.16, hc, absf(lx)) if (open_px if lx > 0 else open_nx) else 0.0
		var ez := smoothstep(hc - 0.16, hc, absf(lz)) if (open_pz if lz > 0 else open_nz) else 0.0
		var slump := pow(maxf(ex, ez), 1.5)
		var x := ctr.x + lx
		var z := ctr.z + lz
		var y := FILL_H * (1.0 - 0.45 * slump) + fill_mound(x, z) * (1.0 - 0.45 * slump)
		fill_stones_mm.set_instance_transform(slot[0] + k, Transform3D(b, Vector3(x, y + s * 0.12, z)))


func _build_floor_and_base() -> void:
	var size := Vector2(rp.w * rp.cell, rp.h * rp.cell)
	var floor_mesh := PlaneMesh.new()
	floor_mesh.size = size
	floor_mat = ShaderMaterial.new()
	floor_mat.shader = load("res://shaders/drift_floor.gdshader")
	floor_mesh.material = floor_mat
	tracks.resize(rp.w * rp.h * 4)
	tracks_tex = ImageTexture.create_from_image(Image.create_from_data(rp.w, rp.h, false, Image.FORMAT_RGBA8, tracks))
	floor_mat.set_shader_parameter("tracks_tex", tracks_tex)
	floor_mat.set_shader_parameter("grid", Vector2(rp.w, rp.h))
	floor_mat.set_shader_parameter("cell", rp.cell)
	var floor_mi := MeshInstance3D.new()
	floor_mi.name = "DriftFloor"
	floor_mi.mesh = floor_mesh
	floor_mi.position = center() + Vector3(0, 0.001, 0)
	add_child(floor_mi)
	var floor_body := StaticBody3D.new()
	var fcol := CollisionShape3D.new()
	var plane := WorldBoundaryShape3D.new()
	fcol.shape = plane
	floor_body.add_child(fcol)
	add_child(floor_body)
	_build_rock_body(size)


const BODY_DEPTH := 3.2


func _build_rock_body(size: Vector2) -> void:
	## The slice is cut out of a mountain, so it stands on a thick block of torn rock (looks only: the model
	## is one level deep). The shader breaks the faces up, using the same function as the slice's own edge.
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var ys: Array = [0.0]
	for k in 16:
		ys.append(-BODY_DEPTH * (k + 1) / 16.0)
	for side in 4:
		var a: Vector2 = [Vector2(0, size.y), size, Vector2(size.x, 0), Vector2.ZERO][side]
		var b: Vector2 = [size, Vector2(size.x, 0), Vector2.ZERO, Vector2(0, size.y)][side]
		var n := int(a.distance_to(b) / 0.2)
		var inward := (size * 0.5 - (a + b) * 0.5).normalized() * 0.02
		for k in n:
			var p := a.lerp(b, float(k) / n)
			var q := a.lerp(b, float(k + 1) / n)
			_quad(st, p + inward, q + inward, p, q, 0.0, 0.0)          # a lip that closes the gap to the drift floor
			for j in 16:
				_quad(st, p, q, p, q, ys[j], ys[j + 1])
	var mat: ShaderMaterial = rock_mat.duplicate()
	mat.set_shader_parameter("body", 1.0)
	st.set_material(mat)
	var mi := MeshInstance3D.new()
	mi.name = "RockBody"
	mi.mesh = st.commit()
	mi.custom_aabb = AABB(Vector3(-2, -BODY_DEPTH, -2), Vector3(size.x + 4, BODY_DEPTH + 1, size.y + 4))
	add_child(mi)


func _quad(st: SurfaceTool, a: Vector2, b: Vector2, c: Vector2, d: Vector2, y0: float, y1: float) -> void:
	var v := [Vector3(a.x, y0, a.y), Vector3(b.x, y0, b.y), Vector3(c.x, y1, c.y), Vector3(d.x, y1, d.y)]
	for k in [0, 1, 2, 1, 3, 2]:
		st.set_normal(Vector3.UP)
		st.add_vertex(v[k])


func _build_portal() -> void:
	# yard pad (concrete) with painted safety lines, the dump zone, and the decline off the west edge
	var slab := concrete(Color(0.40, 0.40, 0.39), 0.9)
	var paint := worn(Color(0.66, 0.46, 0.10), 0.0, 0.8, 0.0, 0.85, 0.7)
	var hazard := hazard_material()
	for i in rp.w * rp.h:
		if rp.yard[i] == 1:
			var c := i % rp.w
			var r := i / rp.w
			var pad := MeshInstance3D.new()
			var pm := BoxMesh.new()
			pm.size = Vector3(rp.cell, 0.02, rp.cell)
			pm.material = slab
			pad.mesh = pm
			pad.position = cell_pos(c, r, 0.01)
			add_child(pad)
			# a painted line wherever the yard meets rock
			var ctr := cell_pos(c, r, 0.0205)
			var hc := rp.cell * 0.5 - 0.035
			for nb in [Vector2i(1, 0), Vector2i(-1, 0), Vector2i(0, 1), Vector2i(0, -1)]:
				var cc: Vector2i = Vector2i(c, r) + nb
				var inside := cc.x >= 0 and cc.y >= 0 and cc.x < rp.w and cc.y < rp.h
				if inside and (rp.yard[rp.idx(cc.x, cc.y)] == 1 or rp.initial[rp.idx(cc.x, cc.y)] == 1):
					continue
				if not inside and cc.x < 0 and r == rp.entrance.y:
					continue   # the decline comes in here
				var along := Vector3(nb.y, 0, nb.x).abs() * (rp.cell * 0.5)
				var off := Vector3(nb.x, 0, nb.y) * hc
				_strut(ctr + off - along, ctr + off + along, 0.025, 0.002, paint)
	# hatched no-go zone under the dump hopper
	var dz := MeshInstance3D.new()
	var dzm := BoxMesh.new()
	dzm.size = Vector3(rp.cell * 0.94, 0.002, rp.cell * 0.94)
	dzm.material = hazard
	dz.mesh = dzm
	dz.position = cell_pos(rp.dump.x, rp.dump.y, 0.021)
	add_child(dz)
	# decline (ramp) up to the surface, west of the slice: dark concrete roadway
	var road := concrete(Color(0.30, 0.30, 0.30), 1.0)
	var ramp := MeshInstance3D.new()
	var rm := BoxMesh.new()
	rm.size = Vector3(3.0, 0.08, 1.0)
	rm.material = road
	ramp.mesh = rm
	var e := cell_pos(-0.5, rp.entrance.y, 0.0)
	ramp.position = Vector3(e.x - 1.45, 0.38, e.z)
	ramp.rotation = Vector3(0, 0, -0.26)
	ramp.name = "Decline"
	add_child(ramp)
	_build_decline_fittings(e, paint)
	# the surface: a raised pad where the decline comes out, with the plant on it
	var pad := MeshInstance3D.new()
	var padm := BoxMesh.new()
	padm.size = Vector3(4.2, 0.78 + BODY_DEPTH, 4.6)
	padm.material = concrete(Color(0.36, 0.36, 0.355), 0.7, 1.05)
	pad.mesh = padm
	pad.position = Vector3(e.x - 2.95 - 2.1, 0.78 - (0.78 + BODY_DEPTH) * 0.5, e.z - 0.9)
	pad.name = "SurfacePad"
	add_child(pad)
	_build_pad_edge(pad.position, Vector2(4.2, 4.6), e)


func _build_pad_edge(at: Vector3, size: Vector2, e: Vector3) -> void:
	## Handrail and a worn yellow kick plate round the raised pad, open where the decline comes out.
	var rail := worn(Color(0.60, 0.42, 0.09), 0.1, 0.6, 0.0, 0.7, 0.5)
	var kick := worn(Color(0.66, 0.46, 0.10), 0.1, 0.6, 1.0, 0.75, 0.6)
	var y := 0.78
	var hx := size.x * 0.5 - 0.05
	var hz := size.y * 0.5 - 0.05
	var corner := [Vector2(-hx, -hz), Vector2(hx, -hz), Vector2(hx, hz), Vector2(-hx, hz)]
	for k in 4:
		var a: Vector2 = corner[k]
		var b: Vector2 = corner[(k + 1) % 4]
		var n := int(a.distance_to(b) / 0.52)
		for j in n:
			var p := a.lerp(b, float(j) / n)
			var q := a.lerp(b, float(j + 1) / n)
			var pw := Vector3(at.x + p.x, y, at.z + p.y)
			var qw := Vector3(at.x + q.x, y, at.z + q.y)
			_pipe(pw, pw + Vector3(0, 0.42, 0), 0.012, rail)
			if k == 1 and absf((pw.z + qw.z) * 0.5 - e.z) < 1.0:
				continue             # the way in
			_pipe(pw + Vector3(0, 0.42, 0), qw + Vector3(0, 0.42, 0), 0.012, rail)
			_pipe(pw + Vector3(0, 0.22, 0), qw + Vector3(0, 0.22, 0), 0.008, rail)
			_strut(pw + Vector3(0, 0.03, 0), qw + Vector3(0, 0.03, 0), 0.012, 0.06, kick)


func ramp_top(e: Vector3, x: float) -> float:
	## Height of the decline's road surface at world x.
	return 0.38 + (e.x - 1.45 - x) * tan(0.26) + 0.04 / cos(0.26)


static func worn(tint: Color, metal := 0.5, rough := 0.5, stripes := 0.0, chips := 0.4, dust := 0.5) -> ShaderMaterial:
	## Painted or bare steel that has worked underground for a while (the robots' own shader).
	var m := ShaderMaterial.new()
	m.shader = load("res://shaders/worn_metal.gdshader")
	var v := [tint, metal, rough, stripes, chips, dust]
	var keys := ["tint", "metal", "rough", "stripes", "chips", "dust_amt"]
	for k in 6:
		m.set_shader_parameter(keys[k], v[k])
	return m


static func concrete(tint := Color(0.42, 0.42, 0.41), dust := 0.6, joints := 0.0) -> ShaderMaterial:
	var m := ShaderMaterial.new()
	m.shader = load("res://shaders/concrete.gdshader")
	m.set_shader_parameter("tint", tint)
	m.set_shader_parameter("dust_amt", dust)
	m.set_shader_parameter("joints", joints)
	return m


func hazard_material() -> StandardMaterial3D:
	## Yellow and black diagonal stripes, projected in world space so they line up on any box.
	var img := Image.create(32, 32, false, Image.FORMAT_RGB8)
	for y in 32:
		for x in 32:
			img.set_pixel(x, y, Color(0.96, 0.68, 0.08) if ((x + y) / 8) % 2 == 0 else Color(0.04, 0.04, 0.045))
	var m := StandardMaterial3D.new()
	m.albedo_texture = ImageTexture.create_from_image(img)
	m.uv1_triplanar = true
	m.uv1_world_triplanar = true
	m.uv1_scale = Vector3(7, 7, 7)
	m.roughness = 0.6
	m.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
	return m


func _strut(a: Vector3, b: Vector3, w: float, h: float, mat: Material) -> MeshInstance3D:
	## A box beam from a to b (w wide, h tall).
	var mi := MeshInstance3D.new()
	var bm := BoxMesh.new()
	var d := b - a
	bm.size = Vector3(w, h, d.length())
	bm.material = mat
	mi.mesh = bm
	add_child(mi)
	var up := Vector3.UP if absf(d.normalized().y) < 0.95 else Vector3.RIGHT
	mi.transform = Transform3D(Basis.looking_at(d, up), (a + b) * 0.5)
	return mi


func _pipe(a: Vector3, b: Vector3, r: float, mat: Material) -> void:
	var mi := MeshInstance3D.new()
	var cm := CylinderMesh.new()
	var d := b - a
	cm.top_radius = r
	cm.bottom_radius = r
	cm.height = d.length()
	cm.radial_segments = 16
	cm.material = mat
	mi.mesh = cm
	add_child(mi)
	mi.transform = Transform3D(Basis(Quaternion(Vector3.UP, d.normalized())), (a + b) * 0.5)


func _build_decline_fittings(e: Vector3, paint: Material) -> void:
	## The decline as an industrial roadway: hazard-striped curbs, painted edge lines, steel arch sets
	## with lamps, a yellow ventilation duct, and a concrete portal headwall where it reaches the surface.
	var steel := worn(Color(0.20, 0.205, 0.21), 0.75, 0.45, 0.0, 0.45, 0.55)
	var lamp := StandardMaterial3D.new()
	lamp.albedo_color = Color(1, 0.95, 0.85)
	lamp.emission_enabled = true
	lamp.emission = Color(1.0, 0.9, 0.72)
	lamp.emission_energy_multiplier = 3.0
	var duct := worn(Color(0.55, 0.40, 0.12), 0.0, 0.8, 0.0, 0.1, 0.9)       # canvas duct, dusty
	var cast := concrete(Color(0.42, 0.42, 0.41), 0.4)
	var curb := worn(Color(0.66, 0.46, 0.10), 0.0, 0.7, 1.0, 0.8, 0.7)
	var x0 := e.x - 0.02
	var x1 := e.x - 2.88
	var hw := 0.5
	for side in [-1.0, 1.0]:
		var z: float = e.z + side * (hw - 0.04)
		_strut(Vector3(x0, ramp_top(e, x0) + 0.04, z), Vector3(x1, ramp_top(e, x1) + 0.04, z), 0.08, 0.08, curb)
		var zl: float = e.z + side * (hw - 0.12)
		_strut(Vector3(x0, ramp_top(e, x0) + 0.002, zl), Vector3(x1, ramp_top(e, x1) + 0.002, zl), 0.025, 0.003, paint)
	# steel arch sets with a lamp under each header
	for k in 6:
		var x: float = lerpf(x0 - 0.2, x1 + 0.25, k / 5.0)
		var y := ramp_top(e, x)
		for side in [-1.0, 1.0]:
			var z: float = e.z + side * (hw + 0.02)
			_strut(Vector3(x, y, z), Vector3(x, y + 0.74, z), 0.06, 0.05, steel)
		_strut(Vector3(x, y + 0.76, e.z - hw - 0.05), Vector3(x, y + 0.76, e.z + hw + 0.05), 0.07, 0.06, steel)
		_strut(Vector3(x, y + 0.715, e.z - 0.08), Vector3(x, y + 0.715, e.z + 0.08), 0.03, 0.02, lamp)
	# ventilation duct along the arches, down into the yard
	var dz := e.z - hw + 0.1
	var top_y := 0.66
	_pipe(Vector3(x1 - 0.1, ramp_top(e, x1 - 0.1) + top_y, dz), Vector3(x0, ramp_top(e, x0) + top_y, dz), 0.07, duct)
	_pipe(Vector3(x0, ramp_top(e, x0) + top_y, dz), Vector3(x0 + 0.6, top_y - 0.04, dz), 0.07, duct)
	for k in 9:
		var x: float = lerpf(x0, x1, (k + 0.5) / 9.0)
		var y := ramp_top(e, x) + top_y
		var ring := MeshInstance3D.new()
		var tm := TorusMesh.new()
		tm.inner_radius = 0.068
		tm.outer_radius = 0.08
		tm.material = steel
		ring.mesh = tm
		add_child(ring)
		ring.transform = Transform3D(Basis(Quaternion(Vector3.UP, Vector3(x1 - x0, ramp_top(e, x1) - ramp_top(e, x0), 0).normalized())), Vector3(x, y, dz))
	# portal headwall where the decline reaches the surface: concrete with a hazard-striped lintel
	var hx := x1 - 0.12
	var hy := ramp_top(e, x1)
	for side in [-1.0, 1.0]:
		var pm := MeshInstance3D.new()
		var bm := BoxMesh.new()
		bm.size = Vector3(0.2, 1.05, 0.32)
		bm.material = cast
		pm.mesh = bm
		pm.position = Vector3(hx, hy + 0.52, e.z + side * (hw + 0.18))
		add_child(pm)
	var lintel := MeshInstance3D.new()
	var lm := BoxMesh.new()
	lm.size = Vector3(0.2, 0.22, hw * 2.0 + 0.68)
	lm.material = cast
	lintel.mesh = lm
	lintel.position = Vector3(hx, hy + 0.95, e.z)
	add_child(lintel)
	_strut(Vector3(hx + 0.105, hy + 0.95, e.z - hw - 0.3), Vector3(hx + 0.105, hy + 0.95, e.z + hw + 0.3), 0.01, 0.12, curb)
	var mouth := MeshInstance3D.new()
	var mm := BoxMesh.new()
	mm.size = Vector3(0.05, 0.84, hw * 2.0)
	var black := StandardMaterial3D.new()
	black.albedo_color = Color(0.01, 0.01, 0.012)
	mm.material = black
	mouth.mesh = mm
	mouth.position = Vector3(hx - 0.08, hy + 0.42, e.z)
	add_child(mouth)
	for side in [-1.0, 1.0]:
		_strut(Vector3(hx + 0.11, hy + 0.8, e.z + side * (hw + 0.18) - 0.05), Vector3(hx + 0.11, hy + 0.8, e.z + side * (hw + 0.18) + 0.05), 0.03, 0.03, lamp)


var bay_mats: Array = []


func _build_bays_and_floor() -> void:
	# charging bays: a steel pad and a charger post per bay; the strip lights green while a robot charges
	var steel := worn(Color(0.16, 0.165, 0.175), 0.7, 0.45, 0.0, 0.6, 0.6)
	for b in rp.bays:
		var p := cell_pos(b.x, b.y, 0.0)
		var pad := MeshInstance3D.new()
		var pm := BoxMesh.new()
		pm.size = Vector3(rp.cell * 0.9, 0.025, rp.cell * 0.9)
		pm.material = steel
		pad.mesh = pm
		pad.position = p + Vector3(0, 0.0125, 0)
		add_child(pad)
		var post := MeshInstance3D.new()
		var po := BoxMesh.new()
		po.size = Vector3(0.08, 0.32, 0.06)
		po.material = steel
		post.mesh = po
		post.position = p + Vector3(0, 0.16, -rp.cell * 0.42)
		add_child(post)
		var strip := MeshInstance3D.new()
		var sm := BoxMesh.new()
		sm.size = Vector3(0.05, 0.2, 0.01)
		var mat := StandardMaterial3D.new()
		mat.albedo_color = Color(0.98, 0.7, 0.1)
		mat.emission_enabled = true
		mat.emission = Color(0.98, 0.62, 0.08)
		mat.emission_energy_multiplier = 0.6
		sm.material = mat
		strip.mesh = sm
		strip.position = post.position + Vector3(0, 0.02, 0.031)
		add_child(strip)
		bay_mats.append(mat)
	# a dark factory floor with a faint 1 m grid around the pedestal
	var floor := MeshInstance3D.new()
	var fm := PlaneMesh.new()
	fm.size = Vector2(220, 220)
	var sh := Shader.new()
	sh.code = """
shader_type spatial;
render_mode unshaded;
uniform vec3 center = vec3(15.0, 0.0, 10.0);
varying vec3 wp;
void vertex() { wp = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz; }
void fragment() {
	vec2 g = abs(fract(wp.xz) - 0.5);
	float line = 1.0 - smoothstep(0.0, 0.025, min(0.5 - g.x, 0.5 - g.y));
	vec2 g5 = abs(fract(wp.xz / 5.0) - 0.5);
	float major = 1.0 - smoothstep(0.0, 0.012, min(0.5 - g5.x, 0.5 - g5.y));
	float fade = 1.0 - smoothstep(12.0, 42.0, length(wp.xz - center.xz));
	vec3 base = vec3(0.022, 0.023, 0.027);
	ALBEDO = base + vec3(0.05, 0.052, 0.06) * line * fade + vec3(0.07, 0.055, 0.02) * major * fade;
}
"""
	var smat := ShaderMaterial.new()
	smat.shader = sh
	smat.set_shader_parameter("center", center())
	fm.material = smat
	floor.mesh = fm
	floor.position = center() + Vector3(0, -BODY_DEPTH + 0.02, 0)
	floor.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(floor)


func update_bays(rows: Array, activities: Array) -> void:
	for k in rp.bays.size():
		var busy := false
		for r in rows:
			if int(r[1]) == rp.bays[k].x and int(r[0]) == rp.bays[k].y and str(activities[int(r[3])]) == "charging":
				busy = true
		var m: StandardMaterial3D = bay_mats[k]
		var col := Color(0.2, 1.0, 0.45) if busy else Color(0.98, 0.62, 0.08)
		m.albedo_color = col
		m.emission = col
		m.emission_energy_multiplier = 1.8 if busy else 0.5


func decline_point(f: float) -> Vector3:
	## A point along the decline, f = 0 at the slice edge, 1 at the portal to the surface.
	var e := cell_pos(-0.5, rp.entrance.y, 0.0)
	return Vector3(e.x - 2.9 * f, 0.04 + 0.78 * f, e.z + 0.25)


func _update_tracks(t: int) -> void:
	var ev := rp.track_events
	var before := _track_i
	if _track_i > 0 and int(ev[_track_i - 1][0]) > t:       # jumped back in time: start the floor afresh
		_track_i = 0
		tracks.fill(0)
	while _track_i < ev.size() and int(ev[_track_i][0]) <= t:
		tracks[int(ev[_track_i][1]) * 4 + int(ev[_track_i][2])] += 63
		_track_i += 1
	if _track_i != before:
		tracks_tex.update(Image.create_from_data(rp.w, rp.h, false, Image.FORMAT_RGBA8, tracks))


func apply(t: int) -> void:
	## Carve or fill every cell whose state at minute t differs from what is shown.
	if t == applied_t:
		return
	_update_tracks(t)
	var changed := false
	var touched: Array[int] = []
	for r in rp.h:
		for c in rp.w:
			var i := rp.idx(c, r)
			var s := 2 if rp.is_filled(i, t) else (1 if rp.is_open(i, t) else 0)
			if s == open_now[i]:
				continue
			open_now[i] = s
			changed = true
			var p := cell_pos(c, r, BLOCK_H * 0.5)
			rock_mm.set_instance_transform(i, Transform3D(Basis(), p) if s == 0 and rp.yard[i] == 0 else HIDDEN)
			fill_mm.set_instance_transform(i, Transform3D(Basis(), p) if s == 2 else HIDDEN)
			astar.set_point_solid(Vector2i(c, r), s != 1)
			open_img.set_pixel(c, r, Color(1, 0, 0) if s == 1 else (Color(0.5, 0, 0) if s == 2 else Color(0, 0, 0)))
			touched.append(i)
			if rubble_slots.has(i):
				var slot: Array = rubble_slots[i]
				var xf: Array = slot[1]
				for k in xf.size():
					rubble_mm.set_instance_transform(slot[0] + k, xf[k] if s == 1 else HIDDEN)
	applied_t = t
	if changed:
		open_tex.update(open_img)
		var redo := {}
		for i in touched:
			redo[i] = true
			var c := i % rp.w
			if c > 0: redo[i - 1] = true
			if c + 1 < rp.w: redo[i + 1] = true
			if i >= rp.w: redo[i - rp.w] = true
			if i + rp.w < rp.w * rp.h: redo[i + rp.w] = true
		for i in redo:
			_place_fill_stones(i)
			_place_wall(i)
		emit_signal("cells_changed")


signal cells_changed


func path(from: Vector2i, to: Vector2i) -> Array:
	## Cells along the drifts from one cell to another (straight line if there is no open route).
	if from == to:
		return [from]
	if not astar.is_in_boundsv(from) or not astar.is_in_boundsv(to) \
			or astar.is_point_solid(from) or astar.is_point_solid(to):
		return [from, to]
	var p: Array = Array(astar.get_id_path(from, to))
	return p if p.size() > 0 else [from, to]


func set_layers(show_grade: float, xray: float) -> void:
	rock_mat.set_shader_parameter("show_grade", show_grade)
	rock_mat.set_shader_parameter("xray", xray)


func fill_visible(on: bool) -> void:
	fill_mi.visible = on
