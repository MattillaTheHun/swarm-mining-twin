class_name World
extends Node3D
## The mine slice as a diorama: one rock block per 0.5 m cell, carved away as the swarm digs,
## backfill blocks where drifts were filled, the yard with charging bays, and the decline to the surface.

const BLOCK_H := 0.85         # metres: the slab is cut away just above the 0.7 m drift roof (diorama)
var HIDDEN := Transform3D(Basis().scaled(Vector3(0.001, 0.001, 0.001)), Vector3(0, -50, 0))

var rp: Replay
var rock_mm: MultiMesh
var fill_mm: MultiMesh
var fill_mi: MultiMeshInstance3D
var rock_mat: ShaderMaterial
var astar := AStarGrid2D.new()
var open_now := PackedByteArray()    # what is applied right now: 0 rock, 1 open, 2 filled
var applied_t := -1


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
	_build_rock()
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
	box.subdivide_width = 2
	box.subdivide_depth = 2
	box.subdivide_height = 2
	rock_mat = ShaderMaterial.new()
	rock_mat.shader = load("res://shaders/rock.gdshader")
	rock_mat.set_shader_parameter("grade_max", rp.grade_max)
	rock_mat.set_shader_parameter("cutoff", rp.cutoff)
	rock_mat.set_shader_parameter("block_h", BLOCK_H)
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


func _build_fill() -> void:
	var box := BoxMesh.new()
	box.size = Vector3(rp.cell * 0.98, rp.drift_h, rp.cell * 0.98)   # a filled drift, roof-high
	var mat := StandardMaterial3D.new()
	mat.vertex_color_use_as_albedo = true
	mat.vertex_color_is_srgb = true
	mat.roughness = 0.95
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


func _build_floor_and_base() -> void:
	var size := Vector2(rp.w * rp.cell, rp.h * rp.cell)
	var floor_mesh := PlaneMesh.new()
	floor_mesh.size = size
	var fm := StandardMaterial3D.new()
	fm.albedo_color = Color(0.16, 0.155, 0.15)
	fm.roughness = 0.95
	var ftex := "res://assets/textures/floor_diff.jpg"
	if ResourceLoader.exists(ftex):
		fm.albedo_texture = load(ftex)
		fm.uv1_triplanar = true
		fm.uv1_scale = Vector3(0.6, 0.6, 0.6)
		fm.albedo_color = Color(0.45, 0.44, 0.42)
	floor_mesh.material = fm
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
	# pedestal: the diorama sits on a dark steel base with a thin safety-amber trim
	var base := MeshInstance3D.new()
	var bm := BoxMesh.new()
	bm.size = Vector3(size.x + 0.8, 0.7, size.y + 0.8)
	var steel := StandardMaterial3D.new()
	steel.albedo_color = Color(0.075, 0.078, 0.085)
	steel.metallic = 0.6
	steel.roughness = 0.45
	bm.material = steel
	base.mesh = bm
	base.position = center() + Vector3(0, -0.351, 0)
	add_child(base)
	var trim := MeshInstance3D.new()
	var tm := BoxMesh.new()
	tm.size = Vector3(size.x + 0.84, 0.04, size.y + 0.84)
	var amber := StandardMaterial3D.new()
	amber.albedo_color = Color(0.98, 0.70, 0.10)
	amber.emission_enabled = true
	amber.emission = Color(0.98, 0.62, 0.08)
	amber.emission_energy_multiplier = 0.6
	tm.material = amber
	trim.mesh = tm
	trim.position = center() + Vector3(0, -0.12, 0)
	add_child(trim)


func _build_portal() -> void:
	# yard pad (concrete), charging bays, the dump, and a decline leading off the west edge
	var concrete := StandardMaterial3D.new()
	concrete.albedo_color = Color(0.42, 0.41, 0.39)
	concrete.roughness = 0.9
	for i in rp.w * rp.h:
		if rp.yard[i] == 1:
			var pad := MeshInstance3D.new()
			var pm := BoxMesh.new()
			pm.size = Vector3(rp.cell, 0.02, rp.cell)
			pm.material = concrete
			pad.mesh = pm
			pad.position = cell_pos(i % rp.w, i / rp.w, 0.01)
			add_child(pad)
	# decline (ramp) up to the surface, west of the slice
	var ramp := MeshInstance3D.new()
	var rm := BoxMesh.new()
	rm.size = Vector3(3.0, 0.08, 1.0)
	rm.material = concrete
	ramp.mesh = rm
	var e := cell_pos(-0.5, rp.entrance.y, 0.0)
	ramp.position = Vector3(e.x - 1.45, 0.38, e.z)
	ramp.rotation = Vector3(0, 0, -0.26)
	ramp.name = "Decline"
	add_child(ramp)
	# the surface: a raised pad where the decline comes out, with the plant on it
	var pad := MeshInstance3D.new()
	var padm := BoxMesh.new()
	padm.size = Vector3(4.2, 1.52, 4.6)
	var padmat := StandardMaterial3D.new()
	padmat.albedo_color = Color(0.085, 0.088, 0.095)
	padmat.metallic = 0.5
	padmat.roughness = 0.5
	padm.material = padmat
	pad.mesh = padm
	pad.position = Vector3(e.x - 2.95 - 2.1, 0.78 - 0.76, e.z - 0.9)
	pad.name = "SurfacePad"
	add_child(pad)
	var edge := MeshInstance3D.new()
	var edm := BoxMesh.new()
	edm.size = Vector3(4.24, 0.04, 4.64)
	var amber_edge := StandardMaterial3D.new()
	amber_edge.albedo_color = Color(0.98, 0.70, 0.10)
	amber_edge.emission_enabled = true
	amber_edge.emission = Color(0.98, 0.62, 0.08)
	amber_edge.emission_energy_multiplier = 0.6
	edm.material = amber_edge
	edge.mesh = edm
	edge.position = pad.position + Vector3(0, 0.76 - 0.12, 0)
	add_child(edge)
	# portal frame where the decline leaves the diorama: steel posts and a header
	var frame_mat := StandardMaterial3D.new()
	frame_mat.albedo_color = Color(0.98, 0.70, 0.10)
	frame_mat.metallic = 0.4
	frame_mat.roughness = 0.5
	for dz in [-0.55, 0.55]:
		var post := MeshInstance3D.new()
		var pm := BoxMesh.new()
		pm.size = Vector3(0.1, 1.0, 0.1)
		pm.material = frame_mat
		post.mesh = pm
		post.position = Vector3(e.x - 2.9, 1.25, e.z + dz)
		add_child(post)
	var header := MeshInstance3D.new()
	var hm := BoxMesh.new()
	hm.size = Vector3(0.12, 0.1, 1.2)
	hm.material = frame_mat
	header.mesh = hm
	header.position = Vector3(e.x - 2.9, 1.8, e.z)
	add_child(header)
	var dark := MeshInstance3D.new()
	var dm := BoxMesh.new()
	dm.size = Vector3(0.05, 1.0, 1.0)
	var black := StandardMaterial3D.new()
	black.albedo_color = Color(0.01, 0.01, 0.012)
	dm.material = black
	dark.mesh = dm
	dark.position = Vector3(e.x - 2.95, 1.25, e.z)
	add_child(dark)


var bay_mats: Array = []


func _build_bays_and_floor() -> void:
	# charging bays: a steel pad and a charger post per bay; the strip lights green while a robot charges
	var steel := StandardMaterial3D.new()
	steel.albedo_color = Color(0.12, 0.125, 0.14)
	steel.metallic = 0.6
	steel.roughness = 0.45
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
	floor.position = center() + Vector3(0, -0.72, 0)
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


func apply(t: int) -> void:
	## Carve or fill every cell whose state at minute t differs from what is shown.
	if t == applied_t:
		return
	var changed := false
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
			fill_mm.set_instance_transform(i, Transform3D(Basis(), cell_pos(c, r, rp.drift_h * 0.5)) if s == 2 else HIDDEN)
			astar.set_point_solid(Vector2i(c, r), s != 1)
	applied_t = t
	if changed:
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
