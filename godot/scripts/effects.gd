class_name Effects
extends Node3D
## Cosmetic physics, driven by events in the replay log (nothing here feeds back into the numbers):
##  - a cell is being cut -> chips stream off the cutter head (the wall itself retreats in World.update_cuts)
##  - a cell breaks  -> its last slab cracks into pieces that fit together (Fracture), then collapses toward the digger
##  - a muck pile shrinks -> its chunks fly into the nearest hauler's bucket
##  - a hauler empties at the portal -> the bucket tips and the load drops into the plant hopper
##  - sparks and dust while cutting; bubbles in the leach column ("fungus garden")

signal rock_broken(pos: Vector3, ore: bool)
signal chunk_hit(pos: Vector3, strength: float)
signal loaded(pos: Vector3)
signal dumped(pos: Vector3)

const MAX_CHUNKS := 300
const NEAR := 14.0                      # metres from the camera: further off, stones are a few pixels, so only heaps show
const SETTLE_S := 4.0                   # seconds a piece may tumble before it is locked in place
const SLAB := Vector3(0.46, 0.66, 0.24)    # the half cell still standing when the digger breaks through

var rp: Replay
var world: World
var robots: RobotViews
var rng := RandomNumberGenerator.new()
var rock_meshes: Array = []
var rock_shapes: Array = []
var mats := {}
var chunks: Array = []                 # [{body, pile: Vector2i}]
var slabs := {"hard": [], "mid": [], "weak": []}   # ready-made fracture patterns
var chips := {}                        # robot index -> GPUParticles3D
var _falling: Array = []              # [body, seconds since it was let go]
var _held: Array = []                  # [body, seconds until it lets go, velocity]: a cracked slab still standing
var _growing := {}                     # Vector2i -> [tonnes before, tonnes now, grade, seconds]: heaps building up
var grain_tex: ImageTexture
var grain_nrm: ImageTexture
var piles := {}                        # Vector2i -> [tonnes, grade] (from the log)
var mound_mm: MultiMesh
var mound_index := {}                  # Vector2i -> instance id
const HEAP_N := 40                     # stones in a full muck heap
const MAX_HEAPS := 160
var heap_mm: MultiMesh
var heap_local: Array = []             # per stone: Transform3D relative to the pile centre
var heap_slot := {}                    # Vector2i -> slot
var heap_free: Array = []
var gravel: Array = []                 # pool of one-shot gravel spills
var _gravel_i := 0
var sparks := {}                       # robot index -> GPUParticles3D
var dust := {}
var bursts: Array = []                 # pool of one-shot debris emitters
var _burst_i := 0
var _done_t := 0                       # last minute whose events were handled
var _prev_load := {}                   # robot index -> load % last minute
var _dump_anim := {}                   # robot index -> seconds left in the tip animation
var hopper_pos := Vector3.ZERO
var column_liquid: MeshInstance3D
var bubbles: GPUParticles3D
var column_base_y := 0.0


func build(replay: Replay, w: World, r: RobotViews) -> void:
	rp = replay
	world = w
	robots = r
	rng.seed = 2026
	_make_rock_meshes()
	_make_materials()
	_build_mounds()
	_build_heaps()
	for k in 4:
		slabs.hard.append(Fracture.slab(rng, SLAB, 16))
		slabs.mid.append(Fracture.slab(rng, SLAB, 26))
		slabs.weak.append(Fracture.slab(rng, SLAB, 38))
	for i in robots.views.size():
		var v: Dictionary = robots.views[i]
		if v.role == "digger" or v.role == "scout":
			sparks[i] = _make_sparks(v.role == "scout")
			dust[i] = _make_dust()
		if v.role == "digger":
			chips[i] = _make_gravel(true)
	for k in 8:
		bursts.append(_make_burst())
	for k in 6:
		gravel.append(_make_gravel())
	_build_plant()
	# sparks bounce off the drift floor
	var floor_col := GPUParticlesCollisionBox3D.new()
	floor_col.size = Vector3(rp.w * rp.cell + 10, 1.0, rp.h * rp.cell + 10)
	floor_col.position = world.center() + Vector3(0, -0.5, 0)
	add_child(floor_col)
	on_seek(1)


# ------------------------------------------------------------------ assets
func _make_rock_meshes() -> void:
	for k in 5:
		var sm := SphereMesh.new()
		sm.radius = 0.5
		sm.height = 1.0
		sm.radial_segments = 6 + k % 2
		sm.rings = 3 + k % 2
		var arr := sm.get_mesh_arrays()
		var verts: PackedVector3Array = arr[Mesh.ARRAY_VERTEX]
		var idx: PackedInt32Array = arr[Mesh.ARRAY_INDEX]
		# squash and jitter, keyed by position so seams stay closed
		var stretch := Vector3(rng.randf_range(0.8, 1.3), rng.randf_range(0.5, 0.85), rng.randf_range(0.8, 1.2))
		var jit := {}
		for vi in verts.size():
			var key := Vector3i(roundi(verts[vi].x * 1000), roundi(verts[vi].y * 1000), roundi(verts[vi].z * 1000))
			if not jit.has(key):
				jit[key] = Vector3(rng.randf_range(-0.12, 0.12), rng.randf_range(-0.12, 0.12), rng.randf_range(-0.12, 0.12))
			verts[vi] = verts[vi] * stretch + jit[key]
		var st := SurfaceTool.new()
		st.begin(Mesh.PRIMITIVE_TRIANGLES)
		for ii in idx:
			st.add_vertex(verts[ii])   # unindexed -> flat facets after generate_normals
		st.generate_normals()
		var mesh := st.commit()
		rock_meshes.append(mesh)
		var shape := ConvexPolygonShape3D.new()
		shape.points = verts
		rock_shapes.append(shape)


func _rock_mat(col: Color, emit := 0.0) -> StandardMaterial3D:
	var m := StandardMaterial3D.new()
	m.albedo_color = col
	m.roughness = 0.9
	if emit > 0:
		m.emission_enabled = true
		m.emission = col
		m.emission_energy_multiplier = emit
	return m


func _make_materials() -> void:
	mats.waste = _rock_mat(Color(0.30, 0.31, 0.33))
	mats.margin = _rock_mat(Color(0.42, 0.34, 0.22))
	mats.ore = _rock_mat(Color(0.60, 0.42, 0.13), 0.08)
	mats.rich = _rock_mat(Color(0.85, 0.6, 0.16), 0.35)


func _make_grain() -> void:
	var nz := FastNoiseLite.new()
	nz.seed = 11
	nz.frequency = 0.03
	nz.fractal_octaves = 5
	var img := nz.get_seamless_image(256, 256)
	img.convert(Image.FORMAT_RGB8)
	var bump := img.duplicate() as Image
	bump.bump_map_to_normal_map(3.0)
	for y in img.get_height():          # keep only a faint mottling, so the pieces read as stone, not granite tile
		for x in img.get_width():
			var k := 0.8 + 0.3 * (img.get_pixel(x, y).r - 0.35)
			img.set_pixel(x, y, Color(k, k, k))
	img.generate_mipmaps()
	bump.generate_mipmaps()
	grain_tex = ImageTexture.create_from_image(img)
	grain_nrm = ImageTexture.create_from_image(bump)


func _slab_mat(i: int) -> StandardMaterial3D:
	## Fresh broken rock from cell i: the wall's own colour with a mineral grain; ore keeps its amber glint.
	if grain_tex == null:
		_make_grain()
	var g := rp.grade[i]
	var m := StandardMaterial3D.new()
	var c := world.rock_color(i, rng)
	m.albedo_color = (c.lerp(_mat_for(g).albedo_color, 0.1) if g >= rp.cutoff else c.lightened(0.08))
	m.albedo_texture = grain_tex
	m.normal_enabled = true
	m.normal_texture = grain_nrm
	m.uv1_triplanar = true
	m.uv1_scale = Vector3.ONE * 3.0
	m.roughness = 0.9
	return m


func _mat_for(grade: float) -> StandardMaterial3D:
	if grade >= rp.cutoff * 3.0:
		return mats.rich
	if grade >= rp.cutoff:
		return mats.ore
	if grade >= rp.cutoff * 0.5:
		return mats.margin
	return mats.waste


func _build_mounds() -> void:
	# the bulk of each muck pile: a low rubble mound sized by tonnes (always correct, even after a seek)
	var sm := SphereMesh.new()
	sm.radius = 0.5
	sm.height = 1.0
	sm.radial_segments = 9
	sm.rings = 4
	sm.is_hemisphere = true
	var m := StandardMaterial3D.new()
	m.vertex_color_use_as_albedo = true
	m.vertex_color_is_srgb = true
	m.roughness = 0.95
	sm.material = m
	mound_mm = MultiMesh.new()
	mound_mm.transform_format = MultiMesh.TRANSFORM_3D
	mound_mm.use_colors = true
	mound_mm.mesh = sm
	mound_mm.instance_count = rp.w * rp.h
	for i in rp.w * rp.h:
		mound_mm.set_instance_transform(i, Transform3D(Basis().scaled(Vector3.ONE * 0.001), Vector3(0, -50, 0)))
	var mi := MultiMeshInstance3D.new()
	mi.name = "MuckPiles"
	mi.multimesh = mound_mm
	add_child(mi)


func _set_mound(cell: Vector2i, tonnes: float, grade: float) -> void:
	var i := rp.idx(cell.x, cell.y)
	if tonnes <= 0.0:
		mound_mm.set_instance_transform(i, Transform3D(Basis().scaled(Vector3.ONE * 0.001), Vector3(0, -50, 0)))
		_set_heap(cell, 0.0, 0.0)
		return
	var s := clampf(0.16 + 0.2 * sqrt(tonnes), 0.16, 0.42)
	var h := clampf(0.03 + 0.07 * sqrt(tonnes), 0.03, 0.12)
	var b := Basis(Vector3.UP, float(i % 7)).scaled(Vector3(s, h, s * 0.9))
	mound_mm.set_instance_transform(i, Transform3D(b, world.cell_pos(cell.x, cell.y, 0.0)))
	var col: Color = (mats.rich if grade >= rp.cutoff * 3.0 else (mats.ore if grade >= rp.cutoff else mats.waste)).albedo_color
	mound_mm.set_instance_color(i, col.darkened(0.35))
	_set_heap(cell, tonnes, grade)


func _build_heaps() -> void:
	# each muck pile is a heap of real stones on a low mound; the heap shrinks as haulers load it
	var hr := RandomNumberGenerator.new()
	hr.seed = 77
	var mesh := World.make_pebble_mesh(hr, 7, 4)
	var m := StandardMaterial3D.new()
	m.vertex_color_use_as_albedo = true
	m.vertex_color_is_srgb = true
	m.roughness = 0.9
	mesh.surface_set_material(0, m)
	for j in HEAP_N:
		var u := float(j) / HEAP_N
		var rmax := 0.2 * pow(1.0 - u, 0.8)
		var a := hr.randf() * TAU
		var rr := rmax * sqrt(hr.randf())
		var s := hr.randf_range(0.035, 0.075) * (1.0 - 0.35 * u)
		var b := Basis(Vector3(hr.randf(), hr.randf(), hr.randf()).normalized(), hr.randf() * TAU)
		b = b.scaled(Vector3(s, s * hr.randf_range(0.6, 0.9), s * hr.randf_range(0.8, 1.1)))
		heap_local.append(Transform3D(b, Vector3(cos(a) * rr, 0.015 + 0.15 * u, sin(a) * rr)))
	heap_mm = MultiMesh.new()
	heap_mm.transform_format = MultiMesh.TRANSFORM_3D
	heap_mm.use_colors = true
	heap_mm.mesh = mesh
	heap_mm.instance_count = MAX_HEAPS * HEAP_N
	for k in MAX_HEAPS * HEAP_N:
		heap_mm.set_instance_transform(k, world.HIDDEN)
	for k in MAX_HEAPS:
		heap_free.append(MAX_HEAPS - 1 - k)
	var mi := MultiMeshInstance3D.new()
	mi.name = "MuckHeaps"
	mi.multimesh = heap_mm
	add_child(mi)


func _set_heap(cell: Vector2i, tonnes: float, grade: float) -> void:
	if tonnes <= 0.0:
		if heap_slot.has(cell):
			var k: int = heap_slot[cell]
			for j in HEAP_N:
				heap_mm.set_instance_transform(k * HEAP_N + j, world.HIDDEN)
			heap_slot.erase(cell)
			heap_free.append(k)
		return
	if not heap_slot.has(cell):
		if heap_free.is_empty():
			return
		heap_slot[cell] = heap_free.pop_back()
	var slot: int = heap_slot[cell]
	var shown := int(ceil(HEAP_N * clampf(tonnes / 0.47, 0.12, 1.0)))
	var ctr := world.cell_pos(cell.x, cell.y, 0.0)
	var base: Color = (mats.rich if grade >= rp.cutoff * 3.0 else (mats.ore if grade >= rp.cutoff else mats.waste)).albedo_color
	var cr := RandomNumberGenerator.new()
	cr.seed = cell.x * 977 + cell.y
	for j in HEAP_N:
		var xf: Transform3D = heap_local[j]
		heap_mm.set_instance_transform(slot * HEAP_N + j, Transform3D(xf.basis, ctr + xf.origin) if j < shown else world.HIDDEN)
		var k := cr.randf_range(0.7, 1.2)
		heap_mm.set_instance_color(slot * HEAP_N + j, Color(base.r * k, base.g * k, base.b * k))


func _make_gravel(stream := false) -> GPUParticles3D:
	# small stones that tumble off the face and settle on the floor: one spill, or a steady stream
	var p := GPUParticles3D.new()
	p.amount = 90 if stream else 46
	p.lifetime = 2.4 if stream else 3.2
	p.one_shot = not stream
	p.explosiveness = 0.0 if stream else 0.85
	p.local_coords = false
	p.emitting = false
	p.visibility_aabb = AABB(Vector3(-2, -1, -2), Vector3(4, 3, 4))
	var pm := ParticleProcessMaterial.new()
	pm.emission_shape = ParticleProcessMaterial.EMISSION_SHAPE_BOX
	pm.emission_box_extents = Vector3(0.16, 0.22, 0.16)
	pm.direction = Vector3(0, 0.3, 1)
	pm.spread = 35.0
	pm.initial_velocity_min = 0.25
	pm.initial_velocity_max = 1.1
	pm.gravity = Vector3(0, -9.8, 0)
	pm.angular_velocity_min = -360.0
	pm.angular_velocity_max = 360.0
	pm.scale_min = 0.012
	pm.scale_max = 0.034
	var sc := Curve.new()
	sc.add_point(Vector2(0, 1))
	sc.add_point(Vector2(0.8, 1))
	sc.add_point(Vector2(1, 0))
	var sct := CurveTexture.new()
	sct.curve = sc
	pm.scale_curve = sct
	pm.collision_mode = ParticleProcessMaterial.COLLISION_RIGID
	pm.collision_bounce = 0.18
	pm.collision_friction = 0.85
	pm.particle_flag_rotate_y = true
	p.process_material = pm
	var gr := RandomNumberGenerator.new()
	gr.seed = 5
	var mesh := World.make_pebble_mesh(gr, 6, 3)
	var m := StandardMaterial3D.new()
	m.vertex_color_use_as_albedo = true
	m.roughness = 0.9
	mesh.surface_set_material(0, m)
	p.draw_pass_1 = mesh
	add_child(p)
	return p


func _spill_gravel(from: Vector3, to: Vector3, grade: float, weak: float) -> void:
	var p: GPUParticles3D = gravel[_gravel_i]
	_gravel_i = (_gravel_i + 1) % gravel.size()
	var pm: ParticleProcessMaterial = p.process_material
	var d := to - from
	d.y = 0.0
	pm.direction = (d.normalized() if d.length() > 0.01 else Vector3.FORWARD) + Vector3(0, 0.35, 0)
	pm.color = _mat_for(grade).albedo_color.srgb_to_linear()
	p.amount_ratio = lerpf(0.25, 1.0, weak)
	p.global_position = from + Vector3(0, -0.1, 0)
	p.restart()


func _spark_shader() -> Shader:
	var sh := Shader.new()
	sh.code = """
shader_type spatial;
render_mode unshaded, blend_add, cull_disabled, shadows_disabled;
void fragment() {
	ALBEDO = COLOR.rgb * 7.0;
	ALPHA = COLOR.a;
}
"""
	return sh


func _make_sparks(scout: bool) -> GPUParticles3D:
	var p := GPUParticles3D.new()
	p.amount = 18 if scout else 48
	p.lifetime = 0.45
	p.explosiveness = 0.0
	p.randomness = 0.6
	p.local_coords = false
	p.emitting = false
	p.visibility_aabb = AABB(Vector3(-2, -1, -2), Vector3(4, 3, 4))
	var pm := ParticleProcessMaterial.new()
	pm.direction = Vector3(0, 0.5, 1)       # back toward the machine and up (local +Z is behind the tool)
	pm.spread = 55.0
	pm.initial_velocity_min = 1.2
	pm.initial_velocity_max = 3.2
	pm.gravity = Vector3(0, -9.8, 0)
	pm.particle_flag_align_y = true
	pm.scale_min = 0.6
	pm.scale_max = 1.2
	var grad := Gradient.new()
	grad.set_color(0, Color(1.0, 0.95, 0.7, 1.0))
	grad.set_color(1, Color(1.0, 0.25, 0.02, 0.0))
	grad.add_point(0.35, Color(1.0, 0.62, 0.12, 1.0))
	var gt := GradientTexture1D.new()
	gt.gradient = grad
	pm.color_ramp = gt
	pm.collision_mode = ParticleProcessMaterial.COLLISION_RIGID
	pm.collision_bounce = 0.3
	pm.collision_friction = 0.4
	p.process_material = pm
	var bm := BoxMesh.new()
	bm.size = Vector3(0.006, 0.045, 0.006)
	var mat := ShaderMaterial.new()
	mat.shader = _spark_shader()
	bm.material = mat
	p.draw_pass_1 = bm
	add_child(p)
	return p


func _soft_tex() -> GradientTexture2D:
	var g := Gradient.new()
	g.set_color(0, Color(1, 1, 1, 1))
	g.set_color(1, Color(1, 1, 1, 0))
	var t := GradientTexture2D.new()
	t.gradient = g
	t.fill = GradientTexture2D.FILL_RADIAL
	t.fill_from = Vector2(0.5, 0.5)
	t.fill_to = Vector2(1.0, 0.5)
	t.width = 64
	t.height = 64
	return t


var _dust_shader: Shader


func _dust_mat() -> ShaderMaterial:
	## Soft camera-facing puff; colour and fade come from the particle colour ramp.
	if _dust_shader == null:
		_dust_shader = Shader.new()
		_dust_shader.code = """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, shadows_disabled;
void vertex() {
	mat4 bb = mat4(INV_VIEW_MATRIX[0], INV_VIEW_MATRIX[1], INV_VIEW_MATRIX[2], MODEL_MATRIX[3]);
	float sc = length(MODEL_MATRIX[0].xyz);
	MODELVIEW_MATRIX = VIEW_MATRIX * bb * mat4(vec4(sc, 0, 0, 0), vec4(0, sc, 0, 0), vec4(0, 0, sc, 0), vec4(0, 0, 0, 1));
}
void fragment() {
	float d = length(UV - 0.5) * 2.0;
	float a = smoothstep(1.0, 0.1, d);
	ALBEDO = COLOR.rgb;
	ALPHA = a * a * COLOR.a;
}
"""
	var m := ShaderMaterial.new()
	m.shader = _dust_shader
	return m


func _make_dust() -> GPUParticles3D:
	var p := GPUParticles3D.new()
	p.amount = 26
	p.lifetime = 2.6
	p.local_coords = false
	p.emitting = false
	p.visibility_aabb = AABB(Vector3(-2, -1, -2), Vector3(4, 3, 4))
	var pm := ParticleProcessMaterial.new()
	pm.emission_shape = ParticleProcessMaterial.EMISSION_SHAPE_SPHERE
	pm.emission_sphere_radius = 0.08
	pm.direction = Vector3(0, 1, 0.4)
	pm.spread = 70.0
	pm.initial_velocity_min = 0.05
	pm.initial_velocity_max = 0.3
	pm.gravity = Vector3(0, 0.03, 0)
	pm.damping_min = 0.3
	pm.damping_max = 0.6
	pm.scale_min = 0.08
	pm.scale_max = 0.2
	var sc := Curve.new()
	sc.add_point(Vector2(0, 0.4))
	sc.add_point(Vector2(1, 1.6))
	var sct := CurveTexture.new()
	sct.curve = sc
	pm.scale_curve = sct
	var grad := Gradient.new()
	grad.set_color(0, Color(0.36, 0.34, 0.31, 0.0))
	grad.set_color(1, Color(0.3, 0.29, 0.27, 0.0))
	grad.add_point(0.15, Color(0.36, 0.34, 0.31, 0.22))
	var gt := GradientTexture1D.new()
	gt.gradient = grad
	pm.color_ramp = gt
	p.process_material = pm
	var q := QuadMesh.new()
	q.size = Vector2(1, 1)
	q.material = _dust_mat()
	p.draw_pass_1 = q
	add_child(p)
	return p


func _make_burst() -> GPUParticles3D:
	# a one-shot puff of grit and dust where a block breaks
	var p := GPUParticles3D.new()
	p.amount = 40
	p.lifetime = 1.6
	p.one_shot = true
	p.explosiveness = 0.95
	p.local_coords = false
	p.emitting = false
	p.visibility_aabb = AABB(Vector3(-2, -1, -2), Vector3(4, 3, 4))
	var pm := ParticleProcessMaterial.new()
	pm.emission_shape = ParticleProcessMaterial.EMISSION_SHAPE_BOX
	pm.emission_box_extents = Vector3(0.2, 0.25, 0.2)
	pm.direction = Vector3(0, 1, 0)
	pm.spread = 90.0
	pm.initial_velocity_min = 0.2
	pm.initial_velocity_max = 0.8
	pm.gravity = Vector3(0, -0.4, 0)
	pm.damping_min = 0.8
	pm.damping_max = 1.4
	pm.scale_min = 0.07
	pm.scale_max = 0.2
	var sc := Curve.new()
	sc.add_point(Vector2(0, 0.5))
	sc.add_point(Vector2(1, 1.6))
	var sct := CurveTexture.new()
	sct.curve = sc
	pm.scale_curve = sct
	var grad := Gradient.new()
	grad.set_color(0, Color(0.33, 0.31, 0.28, 0.22))
	grad.set_color(1, Color(0.24, 0.23, 0.22, 0.0))
	var gt := GradientTexture1D.new()
	gt.gradient = grad
	pm.color_ramp = gt
	p.process_material = pm
	var q := QuadMesh.new()
	q.size = Vector2(1, 1)
	q.material = _dust_mat()
	p.draw_pass_1 = q
	add_child(p)
	return p


func _build_plant() -> void:
	# The portal plant, just outside the slice: hopper -> conveyor -> leach column (the "fungus garden").
	var steel := _rock_mat(Color(0.16, 0.165, 0.18))
	steel.metallic = 0.7
	steel.roughness = 0.4
	var amber := _rock_mat(Color("#fab219"))
	var base := world.decline_point(0.0)
	var d := world.cell_pos(rp.dump.x, rp.dump.y, 0.0)
	hopper_pos = d + Vector3(0, 0.02, 0)
	# hopper at the dump cell: an open steel funnel
	var hop := MeshInstance3D.new()
	var cm := CylinderMesh.new()
	cm.top_radius = 0.24
	cm.bottom_radius = 0.1
	cm.height = 0.22
	cm.radial_segments = 4
	cm.cap_top = false
	cm.material = steel
	hop.mesh = cm
	hop.position = d + Vector3(0, 0.12, 0)
	hop.rotation.y = PI / 4
	add_child(hop)
	# leach column on the pedestal west of the decline portal
	var col_pos := Vector3(base.x - 4.6, 0.78, base.z - 1.9)   # on the surface pad
	column_base_y = col_pos.y
	var tank := MeshInstance3D.new()
	var tm := CylinderMesh.new()
	tm.top_radius = 0.32
	tm.bottom_radius = 0.32
	tm.height = 2.2
	tm.radial_segments = 24
	var glass := StandardMaterial3D.new()
	glass.albedo_color = Color(0.7, 0.85, 0.9, 0.16)
	glass.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	glass.roughness = 0.05
	glass.metallic = 0.2
	glass.cull_mode = BaseMaterial3D.CULL_DISABLED
	tm.material = glass
	tank.mesh = tm
	tank.position = col_pos + Vector3(0, 1.15, 0)
	add_child(tank)
	column_liquid = MeshInstance3D.new()
	var lm := CylinderMesh.new()
	lm.top_radius = 0.29
	lm.bottom_radius = 0.29
	lm.height = 1.0
	lm.radial_segments = 24
	var liquid := StandardMaterial3D.new()
	liquid.albedo_color = Color(0.85, 0.55, 0.1, 0.65)
	liquid.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	liquid.emission_enabled = true
	liquid.emission = Color(0.95, 0.55, 0.08)
	liquid.emission_energy_multiplier = 0.9
	lm.material = liquid
	column_liquid.mesh = lm
	column_liquid.position = col_pos + Vector3(0, 0.6, 0)
	add_child(column_liquid)
	for ring_y in [0.06, 2.24]:
		var ring := MeshInstance3D.new()
		var rm := CylinderMesh.new()
		rm.top_radius = 0.36
		rm.bottom_radius = 0.36
		rm.height = 0.1
		rm.material = amber
		ring.mesh = rm
		ring.position = col_pos + Vector3(0, ring_y, 0)
		add_child(ring)
	var lamp := OmniLight3D.new()
	lamp.light_color = Color(1.0, 0.6, 0.15)
	lamp.light_energy = 1.4
	lamp.omni_range = 3.0
	lamp.position = col_pos + Vector3(0, 1.0, 0.5)
	add_child(lamp)
	bubbles = GPUParticles3D.new()
	bubbles.amount = 60
	bubbles.lifetime = 2.2
	bubbles.position = col_pos + Vector3(0, 0.12, 0)
	bubbles.visibility_aabb = AABB(Vector3(-1, -0.5, -1), Vector3(2, 3, 2))
	var pm := ParticleProcessMaterial.new()
	pm.emission_shape = ParticleProcessMaterial.EMISSION_SHAPE_RING
	pm.emission_ring_axis = Vector3.UP
	pm.emission_ring_radius = 0.22
	pm.emission_ring_inner_radius = 0.0
	pm.emission_ring_height = 0.02
	pm.direction = Vector3.UP
	pm.spread = 6.0
	pm.initial_velocity_min = 0.3
	pm.initial_velocity_max = 0.6
	pm.gravity = Vector3(0, 0.15, 0)
	pm.scale_min = 0.5
	pm.scale_max = 1.4
	bubbles.process_material = pm
	var bs := SphereMesh.new()
	bs.radius = 0.018
	bs.height = 0.036
	bs.radial_segments = 6
	bs.rings = 3
	var bmat := StandardMaterial3D.new()
	bmat.albedo_color = Color(1.0, 0.85, 0.55, 0.7)
	bmat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	bmat.emission_enabled = true
	bmat.emission = Color(1.0, 0.8, 0.4)
	bmat.emission_energy_multiplier = 0.6
	bs.material = bmat
	bubbles.draw_pass_1 = bs
	add_child(bubbles)
	# conveyor from the portal to the column (a dark belt on amber legs)
	var a := base + Vector3(-3.1, 0.86, -0.3)
	var b := col_pos + Vector3(0.0, 2.3, 0.0)
	var belt := MeshInstance3D.new()
	var bm := BoxMesh.new()
	bm.size = Vector3(0.16, 0.04, a.distance_to(b))
	bm.material = steel
	belt.mesh = bm
	belt.position = (a + b) * 0.5
	add_child(belt)
	belt.look_at(b, Vector3.UP)
	var lbl := Label3D.new()
	lbl.text = "LEACH COLUMN\n(the fungus garden)"
	lbl.font_size = 40
	lbl.pixel_size = 0.004
	lbl.outline_size = 8
	lbl.modulate = Color(1.0, 0.75, 0.3)
	lbl.billboard = BaseMaterial3D.BILLBOARD_ENABLED
	lbl.position = col_pos + Vector3(0, 2.7, 0)
	var f := SystemFont.new()
	f.font_names = PackedStringArray(["SF Mono", "Menlo"])
	lbl.font = f
	add_child(lbl)


# ------------------------------------------------------------------ replay-driven events
func on_seek(t: int) -> void:
	## Jumped in time: drop transient chunks, rebuild the muck piles from the log.
	_clear_chunks()
	for c in piles.keys():
		_set_mound(c, 0.0, 0.0)
	piles = rp.muck_at(t)
	for c in piles:
		_set_mound(c, piles[c][0], piles[c][1])
	_done_t = t
	_prev_load.clear()


func _clear_chunks() -> void:
	for ch in chunks:
		if is_instance_valid(ch.body):
			ch.body.queue_free()
	chunks.clear()
	_held.clear()
	_falling.clear()
	for c in _growing:
		_set_mound(c, _growing[c][1], _growing[c][2])
	_growing.clear()
	_dump_stones.clear()


func _update_slabs(delta: float) -> void:
	## Let go of a cracked slab piece by piece, and build the muck heap up as it lands.
	var still: Array = []
	for h in _held:
		h[1] -= delta
		if not is_instance_valid(h[0]):
			continue
		if h[1] > 0.0:
			still.append(h)
			continue
		var body: RigidBody3D = h[0]
		body.freeze = false
		_falling.append([body, 0.0])
		body.linear_velocity = h[2]
		body.angular_velocity = Vector3(rng.randf_range(-3, 3), rng.randf_range(-3, 3), rng.randf_range(-3, 3))
	_held = still
	var moving: Array = []
	for f in _falling:
		f[1] += delta
		if not is_instance_valid(f[0]) or f[0].freeze:
			continue
		if f[1] < SETTLE_S:
			moving.append(f)
		else:
			f[0].freeze = true
	_falling = moving
	for c in _growing.keys():
		var g: Array = _growing[c]
		g[3] += delta
		var f := clampf((g[3] - 0.5) / 1.1, 0.0, 1.0)
		_set_mound(c, lerpf(g[0], g[1], f), g[2])
		if f >= 1.0:
			_growing.erase(c)


func update(t: float, _prev_applied: int, speed: float, delta: float) -> void:
	var ti := int(t)
	if ti < _done_t or ti - _done_t > 240:
		on_seek(ti)
	var physical := speed <= 120.0
	if not physical and not chunks.is_empty():
		_clear_chunks()          # too fast to animate: the heaps alone show the muck, so none can go stale
	while _done_t < ti:
		_done_t += 1
		_handle_minute(_done_t, physical, ti - _done_t < 3)
	_update_tools(t, speed)
	_update_dumps(delta)
	_update_slabs(delta)
	# leach column level follows plant recovery (looks alive even when nothing changes)
	var k := rp.kpi_at(ti)
	var fill := 0.25 + 0.55 * clampf(float(k.get("oxide_kg", 0.0)) / maxf(float(rp.summary.get("oxide_kg", 400.0)), 1.0), 0.0, 1.0)
	column_liquid.scale = Vector3(1, fill * 2.0, 1)
	column_liquid.position.y = column_base_y + fill
	bubbles.emitting = true


func _handle_minute(tick: int, physical: bool, recent: bool) -> void:
	var e: Dictionary = rp.tick_data[tick - 1]
	var rows: Array = rp.robots_at(tick)
	var grown := {}
	if e.has("m"):
		for m in e.m:
			var cell := Vector2i(int(m[1]), int(m[0]))
			var tonnes := float(m[2])
			var before: float = piles[cell][0] if piles.has(cell) else 0.0
			if tonnes <= 0.0:
				piles.erase(cell)
			else:
				piles[cell] = [tonnes, float(m[3])]
			if tonnes > before and physical and recent:
				_growing[cell] = [before, tonnes, float(m[3]), 0.0]
			else:
				_growing.erase(cell)
				_set_mound(cell, tonnes, float(m[3]))
			if tonnes > before:
				grown[cell] = true
			elif tonnes < before and physical:
				_load_chunks(cell, 1.0 - tonnes / maxf(before, 1e-6), rows)
	if e.has("d") and physical:
		for rc in e.d:
			var face := Vector2i(int(rc[1]), int(rc[0]))
			var pile := _pile_for(face, grown)
			_break_cell(face, pile, recent)
	# haulers emptying their buckets at the portal
	for i in robots.views.size():
		var v: Dictionary = robots.views[i]
		if v.role != "hauler":
			continue
		var row: Array = rows[i]
		var load := float(row[5])
		var prev: float = _prev_load.get(i, load)
		_prev_load[i] = load
		if prev - load > 15.0 and int(row[7]) == 0 and physical:
			var cell := Vector2i(int(row[1]), int(row[0]))
			if cell.distance_to(rp.dump) <= 2.5:
				_dump_anim[i] = 0.9
				_spill(v, prev - load, float(row[6]) / 100.0)


func _pile_for(face: Vector2i, grown: Dictionary) -> Vector2i:
	for c in grown:
		if absi(c.x - face.x) + absi(c.y - face.y) <= 2:
			return c
	return face


func _break_cell(face: Vector2i, pile: Vector2i, recent: bool) -> void:
	var g := rp.grade[rp.idx(face.x, face.y)]
	var center := world.cell_pos(face.x, face.y, 0.35)
	var target := world.cell_pos(pile.x, pile.y, 0.1)
	if recent:
		var b: GPUParticles3D = bursts[_burst_i]
		_burst_i = (_burst_i + 1) % bursts.size()
		b.global_position = center
		b.restart()
		rock_broken.emit(center, g >= rp.cutoff)
	var weak := 1.0 - smoothstep(40.0, 190.0, rp.ucs[rp.idx(face.x, face.y)])
	if recent:
		_spill_gravel(center, target, g, weak)
	var cam := get_viewport().get_camera_3d()
	if cam != null and cam.global_position.distance_to(center) < NEAR:
		_collapse(face, pile, weak)


func _collapse(face: Vector2i, pile: Vector2i, weak: float) -> void:
	## The slab left standing cracks into pieces that fit together, then comes down toward the digger.
	var i := rp.idx(face.x, face.y)
	var from: Vector2i = rp.cuts[i][2] if rp.cuts.has(i) else pile
	var back := world.cell_pos(from.x, from.y) - world.cell_pos(face.x, face.y)
	back = back.normalized() if back.length() > 0.01 else Vector3.BACK
	var basis := Basis(Vector3.UP, atan2(back.x, back.z))        # the pattern's +Z faces the digger
	var ctr := world.cell_pos(face.x, face.y, SLAB.y * 0.5 + 0.02) - back * rp.cell * 0.25
	var set_name := "weak" if weak > 0.66 else ("mid" if weak > 0.33 else "hard")
	var pattern: Array = slabs[set_name][rng.randi() % slabs[set_name].size()]
	var mat := _slab_mat(i)
	for p in pattern:
		var c: Vector3 = p.center
		var body := _add_body(p.mesh, p.points, mat, 1.0, pile)
		body.global_transform = Transform3D(basis, ctr + basis * c)
		body.freeze = true
		# the front of the slab lets go first, the back leans on it a moment longer
		var wait := 0.04 + 0.24 * (0.5 - c.z / SLAB.z) + rng.randf_range(0.0, 0.12)
		# undercut rock topples: the higher a piece sits, the further it is thrown toward the digger
		var high := c.y / SLAB.y + 0.5
		var vel := back * (0.3 + 1.3 * high) * rng.randf_range(0.7, 1.3) + Vector3(rng.randf_range(-0.15, 0.15), 0.0, rng.randf_range(-0.15, 0.15))
		_held.append([body, wait, vel])


var _chunk_size := Vector2(0.05, 0.11)


func _spawn_chunk(pos: Vector3, vel: Vector3, grade: float, pile: Vector2i) -> void:
	var k := rng.randi() % rock_meshes.size()
	var body := _add_body(rock_meshes[k], (rock_shapes[k] as ConvexPolygonShape3D).points, _mat_for(grade),
		rng.randf_range(_chunk_size.x, _chunk_size.y), pile)
	body.global_position = pos
	body.rotation = Vector3(rng.randf() * TAU, rng.randf() * TAU, rng.randf() * TAU)
	body.linear_velocity = vel
	body.angular_velocity = Vector3(rng.randf_range(-8, 8), rng.randf_range(-8, 8), rng.randf_range(-8, 8))


func _add_body(mesh: Mesh, points: PackedVector3Array, mat: Material, s: float, pile: Vector2i) -> RigidBody3D:
	while chunks.size() >= MAX_CHUNKS:
		var old: Dictionary = chunks.pop_front()
		if is_instance_valid(old.body):
			old.body.queue_free()
	var body := RigidBody3D.new()
	var mi := MeshInstance3D.new()
	mi.mesh = mesh
	mi.material_override = mat
	mi.scale = Vector3.ONE * s
	body.add_child(mi)
	var cs := CollisionShape3D.new()
	var shape := ConvexPolygonShape3D.new()
	var pts := PackedVector3Array()
	for p in points:
		pts.append(p * s)
	shape.points = pts
	cs.shape = shape
	body.add_child(cs)
	body.mass = 2.0
	var pmat := PhysicsMaterial.new()
	pmat.friction = 0.55
	pmat.bounce = 0.1
	body.physics_material_override = pmat
	body.contact_monitor = true
	body.max_contacts_reported = 1
	body.linear_damp = 0.02
	body.angular_damp = 0.8
	add_child(body)
	body.body_entered.connect(func(_other): _on_hit(body))
	chunks.append({"body": body, "pile": pile})
	return body


func _on_hit(body: RigidBody3D) -> void:
	var sp := body.linear_velocity.length()
	if sp > 0.8:
		chunk_hit.emit(body.global_position, clampf(sp / 4.0, 0.1, 1.0))


func _nearest_hauler(cell: Vector2i, rows: Array) -> int:
	var best := -1
	var best_d := 3.5
	for i in robots.views.size():
		if robots.views[i].role != "hauler":
			continue
		var row: Array = rows[i]
		var d := Vector2(int(row[1]) - cell.x, int(row[0]) - cell.y).length()
		if d < best_d:
			best_d = d
			best = i
	return best


func _load_chunks(cell: Vector2i, frac: float, rows: Array) -> void:
	var mine: Array = []
	for ch in chunks:
		if ch.pile == cell and is_instance_valid(ch.body):
			mine.append(ch)
	var n := mini(mine.size(), int(ceil(mine.size() * clampf(frac, 0.0, 1.0))))
	if n == 0:
		return
	var h := _nearest_hauler(cell, rows)
	var end := Vector3(0, -99, 0)
	if h >= 0:
		var bucket: Node3D = robots.views[h].get("bucket", robots.views[h].root)
		end = bucket.global_position + Vector3(0, 0.06, 0)
	for k in n:
		var ch: Dictionary = mine[k]
		chunks.erase(ch)
		var body: RigidBody3D = ch.body
		body.freeze = true
		body.collision_layer = 0
		body.collision_mask = 0
		var tw := create_tween()
		var start := body.global_position
		if h >= 0 and end.distance_to(start) < 1.3:
			# scooped into the hold: a short arc to where the bucket is now (a fixed point, so chunks
			# never chase a hauler that has already driven off)
			tw.tween_interval(minf(0.035 * k, 0.3))
			tw.tween_method(func(f: float):
				if is_instance_valid(body):
					body.global_position = start.lerp(end, f) + Vector3(0, sin(f * PI) * 0.18, 0), 0.0, 1.0, 0.32)
			tw.tween_property(body, "scale", Vector3.ONE * 0.01, 0.12)
			tw.tween_callback(body.queue_free)
		else:
			tw.tween_property(body, "scale", Vector3.ONE * 0.01, 0.4)
			tw.tween_callback(body.queue_free)
	loaded.emit(world.cell_pos(cell.x, cell.y, 0.2))


func _spill(v: Dictionary, pct: float, grade: float) -> void:
	var bucket: Node3D = v.get("bucket", v.root)
	var start: Vector3 = bucket.global_position + Vector3(0, 0.1, 0)
	# The log says the hauler emptied at the dump this minute, but at high replay speed the drawn hauler
	# can still be metres up the drift. Throwing from there launched stones down the drift toward the
	# portal, so only tip from the bucket when it is beside the hopper; otherwise drop into the hopper.
	if Vector2(start.x - hopper_pos.x, start.z - hopper_pos.z).length() > 0.9:
		start = hopper_pos + Vector3(0, 0.45, 0)
	var n := clampi(int(pct / 10.0), 3, 10)
	var t := 0.4   # flight time of a short arc into the hopper
	for k in n:
		var body_pos := start + Vector3(rng.randf_range(-0.08, 0.08), rng.randf_range(0, 0.06), rng.randf_range(-0.08, 0.08))
		var aim := hopper_pos + Vector3(rng.randf_range(-0.1, 0.1), 0.12, rng.randf_range(-0.1, 0.1))
		var vel := (aim - body_pos) / t + Vector3(0, 4.9 * t, 0)
		_spawn_chunk(body_pos, vel, grade, Vector2i(-1, -1))
		_dump_stones.append([chunks.back(), 0.0])
	dumped.emit(hopper_pos)


var _dump_stones: Array = []   # [chunk, seconds since thrown]: the hopper swallows them soon after they land


func _swallow_dump_stones(delta: float) -> void:
	## Timed in real seconds and capped, so a fast replay (many dumps a second) never heaps hundreds of
	## stones in the hopper.
	var keep: Array = []
	for k in _dump_stones.size():
		var e: Array = _dump_stones[k]
		e[1] += delta
		var ch: Dictionary = e[0]
		if not is_instance_valid(ch.body):
			continue
		if e[1] < 1.3 and _dump_stones.size() - k <= 30:
			keep.append(e)
			continue
		chunks.erase(ch)
		var body: RigidBody3D = ch.body
		body.freeze = true
		var tw := create_tween()
		tw.tween_property(body, "scale", Vector3.ONE * 0.01, 0.3)
		tw.tween_callback(body.queue_free)
	_dump_stones = keep


func _update_tools(t: float, speed: float) -> void:
	var show := speed <= 240.0
	for i in sparks:
		var v: Dictionary = robots.views[i]
		var working: bool = v.get("act", "") in ["dig", "probe"] and (v.root as Node3D).visible and show
		var root: Node3D = v.root
		var tip := root.global_transform * Vector3(0, 0.15, -0.38 if v.role == "digger" else -0.3)
		var sp: GPUParticles3D = sparks[i]
		sp.global_transform = Transform3D(root.global_transform.basis, tip)
		sp.emitting = working
		var face: Vector2i = v.get("face", Vector2i(-1, -1))
		if working and face.x >= 0:
			sp.amount_ratio = lerpf(0.2, 1.0, smoothstep(50.0, 190.0, rp.ucs[rp.idx(face.x, face.y)]))
		var du: GPUParticles3D = dust[i]
		du.global_position = tip
		du.emitting = working and v.role == "digger"
		if chips.has(i):
			var ch: GPUParticles3D = chips[i]
			ch.emitting = working and face.x >= 0
			if ch.emitting:
				var fi := rp.idx(face.x, face.y)
				var pm: ParticleProcessMaterial = ch.process_material
				var out := root.global_transform.basis.z
				pm.direction = out + Vector3(0, 0.45, 0)
				pm.color = world.rock_color(fi, rng).srgb_to_linear()
				ch.amount_ratio = lerpf(0.25, 1.0, 1.0 - smoothstep(40.0, 190.0, rp.ucs[fi]))   # weak rock sheds more
				ch.global_position = tip


func _update_dumps(delta: float) -> void:
	_swallow_dump_stones(delta)
	for i in _dump_anim.keys():
		var left: float = _dump_anim[i] - delta
		var v: Dictionary = robots.views[i]
		var bucket: Node3D = v.get("bucket", null)
		if left <= 0.0:
			_dump_anim.erase(i)
			if bucket:
				bucket.rotation.x = 0.0
			continue
		_dump_anim[i] = left
		if bucket:
			bucket.rotation.x = sin((1.0 - left / 0.9) * PI) * 1.1
