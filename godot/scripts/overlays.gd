class_name Overlays
extends Node3D
## Game-style map layers drawn over the diorama:
##  beacons + pheromone glow · radio links (and cut-off beacons) · probe holes · tether cables ·
##  the swarm's belief map and uncertainty fog (painted onto the rock by the rock shader).

const CABLE_COL := Color("#6e3a22")
const LINK_COL := Color(0.35, 0.85, 1.0)

var rp: Replay
var world: World
var robots: RobotViews
var beacon_mm: MultiMesh
var halo_mm: MultiMesh
var links_mesh := ImmediateMesh.new()
var links_mi: MeshInstance3D
var holes_mesh := ImmediateMesh.new()
var holes_mi: MeshInstance3D
var cables: Dictionary = {}          # robot index -> {mi, mesh, key}
var belief_img: Image
var belief_tex: ImageTexture
var _map_i := -1
var _links_t := -1
var _holes_t := -1
var _pher_t := -1
var show := {}


func build(replay: Replay, w: World, r: RobotViews) -> void:
	rp = replay
	world = w
	robots = r
	_build_beacons()
	_build_lines()
	belief_img = Image.create(rp.w, rp.h, false, Image.FORMAT_RG8)
	belief_tex = ImageTexture.create_from_image(belief_img)
	world.rock_mat.set_shader_parameter("belief_tex", belief_tex)
	world.rock_mat.set_shader_parameter("map_size", Vector2(rp.w * rp.cell, rp.h * rp.cell))
	for i in robots.views.size():
		if robots.views[i].tethered:
			var mi := MeshInstance3D.new()
			mi.material_override = World.worn(CABLE_COL, 0.0, 0.8, 0.0, 0.0, 0.8)      # dusty rubber
			add_child(mi)
			cables[i] = {"mi": mi, "key": ""}


func _unshaded(col: Color, additive := false, no_depth := false) -> StandardMaterial3D:
	var m := StandardMaterial3D.new()
	m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	m.albedo_color = col
	m.vertex_color_use_as_albedo = true
	m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	if additive:
		m.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	m.no_depth_test = no_depth
	m.cull_mode = BaseMaterial3D.CULL_DISABLED
	return m


func _build_beacons() -> void:
	# a dark puck with one small lamp on top
	var puck := CylinderMesh.new()
	puck.top_radius = 0.045
	puck.bottom_radius = 0.06
	puck.height = 0.06
	puck.radial_segments = 14
	var led := SphereMesh.new()
	led.radius = 0.02
	led.height = 0.04
	led.radial_segments = 10
	led.rings = 5
	var pm := StandardMaterial3D.new()
	pm.albedo_color = Color(0.35, 0.85, 1.0)
	pm.emission_enabled = true
	pm.emission = Color(0.35, 0.85, 1.0)
	pm.emission_energy_multiplier = 2.2
	var beacon := ArrayMesh.new()
	for part in [[puck, 0.0, World.worn(Color(0.14, 0.145, 0.15), 0.4, 0.6, 0.0, 0.4, 0.7)], [led, 0.032, pm]]:
		var st := SurfaceTool.new()
		st.append_from(part[0], 0, Transform3D(Basis(), Vector3(0, part[1], 0)))
		st.set_material(part[2])
		st.commit(beacon)
	beacon_mm = MultiMesh.new()
	beacon_mm.transform_format = MultiMesh.TRANSFORM_3D
	beacon_mm.mesh = beacon
	beacon_mm.instance_count = maxi(rp.beacons.size(), 1)
	var bmi := MultiMeshInstance3D.new()
	bmi.name = "Beacons"
	bmi.multimesh = beacon_mm
	add_child(bmi)
	# pheromone trail: a thin amber ring round the beacon, wider and brighter where the to-ore trail is strong
	# (a ring, not a glow: a glowing floor made the muck heaps on top look radioactive)
	var disc := QuadMesh.new()
	disc.size = Vector2(1, 1)
	disc.orientation = PlaneMesh.FACE_Y
	var hm := ShaderMaterial.new()
	hm.shader = Shader.new()
	hm.shader.code = """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled;
void fragment() {
	float d = length(UV - 0.5) * 2.0;
	float w = max(fwidth(d) * 1.2, 0.05);
	float ring = 1.0 - smoothstep(0.0, w, abs(d - 0.88));
	float a = ring * 0.8 + 0.05 * (1.0 - smoothstep(0.0, 0.88, d));
	ALBEDO = COLOR.rgb * 0.9;
	ALPHA = a * COLOR.a;
}
"""
	disc.material = hm
	halo_mm = MultiMesh.new()
	halo_mm.transform_format = MultiMesh.TRANSFORM_3D
	halo_mm.use_colors = true
	halo_mm.mesh = disc
	halo_mm.instance_count = maxi(rp.beacons.size(), 1)
	var hmi := MultiMeshInstance3D.new()
	hmi.name = "PheromoneGlow"
	hmi.multimesh = halo_mm
	hmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(hmi)


func _build_lines() -> void:
	links_mi = MeshInstance3D.new()
	links_mi.mesh = links_mesh
	links_mi.material_override = _unshaded(Color.WHITE, true, true)
	links_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(links_mi)
	holes_mi = MeshInstance3D.new()
	holes_mi.mesh = holes_mesh
	holes_mi.material_override = _unshaded(Color.WHITE, true, true)
	holes_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(holes_mi)


func update(t: float, layers: Dictionary) -> void:
	var ti := int(t)
	_update_beacons(ti, layers.beacons, t)
	links_mi.visible = layers.links
	if layers.links:
		_update_links(ti)
	holes_mi.visible = layers.holes
	if layers.holes:
		_update_holes(ti)
	_update_cables(layers.cables)
	_update_maps(ti, layers.map, layers.fog)


func _update_beacons(t: int, on: bool, tf: float) -> void:
	var hidden := Transform3D(Basis().scaled(Vector3.ONE * 0.001), Vector3(0, -50, 0))
	var strength := {}
	if on:
		for b in rp.pheromones_at(t):
			strength[Vector2i(int(b[1]), int(b[0]))] = float(b[2])
	var pulse := 0.85 + 0.15 * sin(tf * 0.8)
	for i in rp.beacons.size():
		var b: Dictionary = rp.beacons[i]
		var alive: bool = on and t >= int(b.t0) and t < int(b.t1)
		if not alive:
			beacon_mm.set_instance_transform(i, hidden)
			halo_mm.set_instance_transform(i, hidden)
			continue
		var c: Vector2i = b.cell
		var p := world.cell_pos(c.x, c.y, 0.03)
		beacon_mm.set_instance_transform(i, Transform3D(Basis(), p))
		var s: float = strength.get(c, 0.0)
		if s <= 0.01:
			halo_mm.set_instance_transform(i, hidden)
			continue
		var size := 0.22 + 0.28 * clampf(s, 0.0, 1.0)      # stays inside the drift
		halo_mm.set_instance_transform(i, Transform3D(Basis().scaled(Vector3(size, 1, size)), p + Vector3(0, 0.01, 0)))
		halo_mm.set_instance_color(i, Color(1.0, 0.62, 0.12, clampf(0.2 + 0.7 * s, 0.2, 0.9) * pulse))


func _update_links(t: int) -> void:
	var d := rp.links_at(t)
	var key := int(d.get("t", -1))
	if key == _links_t:
		return
	_links_t = key
	links_mesh.clear_surfaces()
	var ls: Array = d.get("l", [])
	var cut: Array = d.get("cut", [])
	if ls.is_empty() and cut.is_empty():
		return
	links_mesh.surface_begin(Mesh.PRIMITIVE_LINES)
	for l in ls:
		links_mesh.surface_set_color(Color(LINK_COL, 0.75))
		links_mesh.surface_add_vertex(world.cell_pos(float(l[1]), float(l[0]), 1.05))
		links_mesh.surface_set_color(Color(LINK_COL, 0.75))
		links_mesh.surface_add_vertex(world.cell_pos(float(l[3]), float(l[2]), 1.05))
	# beacons that cannot reach the portal: a red X
	for c in cut:
		var p := world.cell_pos(float(c[1]), float(c[0]), 1.05)
		for dd in [Vector3(0.12, 0, 0.12), Vector3(0.12, 0, -0.12)]:
			links_mesh.surface_set_color(Color(1, 0.25, 0.2, 0.9))
			links_mesh.surface_add_vertex(p - dd)
			links_mesh.surface_set_color(Color(1, 0.25, 0.2, 0.9))
			links_mesh.surface_add_vertex(p + dd)
	links_mesh.surface_end()


const PROBE_MIN_PER_CELL := 4       # the simulation's drilling rate


func _drilled(h: Array, t: int) -> int:
	## How many cells of this hole are drilled by minute t. The log stamps a hole when its first cell is done.
	if int(h[0]) > t:
		return 0
	var cells := maxi(absi(int(h[3]) - int(h[1])), absi(int(h[4]) - int(h[2]))) + 1
	return mini(1 + (t - int(h[0])) / PROBE_MIN_PER_CELL, cells)


func _update_holes(t: int) -> void:
	# redraw only when a hole has got deeper
	var n := 0
	for h in rp.probe_holes:
		n += _drilled(h, t)
	if n == _holes_t:
		return
	_holes_t = n
	holes_mesh.clear_surfaces()
	if n == 0:
		return
	holes_mesh.surface_begin(Mesh.PRIMITIVE_LINES)
	for h in rp.probe_holes:
		var done := _drilled(h, t)
		if done == 0:
			continue
		var way := Vector2(signi(int(h[4]) - int(h[2])), signi(int(h[3]) - int(h[1])))
		var a := world.cell_pos(float(h[2]) - 0.5 * way.x, float(h[1]) - 0.5 * way.y, 0.35)     # the rock face
		var b := world.cell_pos(float(h[2]) + (done - 0.5) * way.x, float(h[1]) + (done - 0.5) * way.y, 0.35)
		# colour along the hole by the true grade it passed through (what the probe assays)
		var steps := maxi(int(a.distance_to(b) / 0.25), 1)
		for k in steps:
			var p0 := a.lerp(b, float(k) / steps)
			var p1 := a.lerp(b, float(k + 1) / steps)
			var mid := (p0 + p1) * 0.5
			var c := clampi(int(mid.x / rp.cell), 0, rp.w - 1)
			var r := clampi(int(mid.z / rp.cell), 0, rp.h - 1)
			var g := rp.grade[rp.idx(c, r)]
			var col := Color(0.78, 0.7, 1.0, 0.55) if g < rp.cutoff else Color(1.0, 0.78, 0.15, 1.0)
			holes_mesh.surface_set_color(col)
			holes_mesh.surface_add_vertex(p0)
			holes_mesh.surface_set_color(col)
			holes_mesh.surface_add_vertex(p1)
	holes_mesh.surface_end()


func _update_cables(on: bool) -> void:
	for i in cables:
		var cab: Dictionary = cables[i]
		var v: Dictionary = robots.views[i]
		var mi: MeshInstance3D = cab.mi
		mi.visible = on and (v.root as Node3D).visible
		if not mi.visible or not v.has("cell"):
			continue
		var cell: Vector2i = v.cell
		var key := "%d,%d,%d" % [cell.x, cell.y, world.applied_t]
		if key == cab.key:
			continue
		cab.key = key
		mi.mesh = _cable_mesh(i, cell)


func _cable_mesh(i: int, cell: Vector2i) -> ArrayMesh:
	## The trailing cable: from the power point at the portal, along the drifts, to the digger's back.
	var path := world.path(rp.entrance, cell)
	var side := 0.13 * (1.0 if i % 2 == 0 else -1.0)   # each digger's cable hugs its own wall
	var pts := PackedVector3Array()
	pts.append(world.decline_point(0.0) + Vector3(0, 0.02, 0))
	for k in path.size():
		var c: Vector2i = path[k]
		var p := world.cell_pos(c.x, c.y, 0.025)
		# offset sideways from the direction of travel so the cable lies along the wall
		var dir := Vector3.ZERO
		if k + 1 < path.size():
			dir = world.cell_pos(path[k + 1].x, path[k + 1].y) - world.cell_pos(c.x, c.y)
		elif k > 0:
			dir = world.cell_pos(c.x, c.y) - world.cell_pos(path[k - 1].x, path[k - 1].y)
		if dir.length() > 0.0:
			p += Vector3(-dir.z, 0, dir.x).normalized() * side
		pts.append(p)
	var root: Node3D = robots.views[i].root
	var back := root.global_position + root.global_transform.basis * Vector3(0, 0.27, 0.22)
	pts.append(back)
	# smooth the polyline (Chaikin) so corners look like a heavy cable, then sweep a tube along it
	for _pass in 2:
		var sm := PackedVector3Array()
		sm.append(pts[0])
		for k in pts.size() - 1:
			sm.append(pts[k].lerp(pts[k + 1], 0.25))
			sm.append(pts[k].lerp(pts[k + 1], 0.75))
		sm.append(pts[-1])
		pts = sm
	# it lies where it was dragged, not along a ruler
	for k in range(1, pts.size() - 1):
		var p := pts[k]
		pts[k] = p + Vector3(sin(p.z * 5.1 + p.x * 2.3 + i), 0.0, sin(p.x * 4.7 - p.z * 1.9 + 2.0 * i)) * 0.022
	return _tube(pts, 0.014, 7)


func _tube(pts: PackedVector3Array, radius: float, sides: int) -> ArrayMesh:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var rings: Array = []
	for k in pts.size():
		var fwd: Vector3
		if k + 1 < pts.size():
			fwd = pts[k + 1] - pts[k]
		else:
			fwd = pts[k] - pts[k - 1]
		if fwd.length() < 1e-5:
			fwd = Vector3.FORWARD
		fwd = fwd.normalized()
		var up := Vector3.UP if absf(fwd.y) < 0.95 else Vector3.RIGHT
		var right := fwd.cross(up).normalized()
		up = right.cross(fwd).normalized()
		var ring: Array = []
		for s in sides:
			var a := TAU * s / sides
			ring.append([pts[k] + (right * cos(a) + up * sin(a)) * radius, (right * cos(a) + up * sin(a))])
		rings.append(ring)
	for k in rings.size() - 1:
		for s in sides:
			var s2 := (s + 1) % sides
			var a0: Array = rings[k][s]
			var a1: Array = rings[k][s2]
			var b0: Array = rings[k + 1][s]
			var b1: Array = rings[k + 1][s2]
			for q in [a0, b0, a1, a1, b0, b1]:
				st.set_normal(q[1])
				st.add_vertex(q[0])
	return st.commit()


func _update_maps(t: int, map_on: bool, fog_on: bool) -> void:
	world.rock_mat.set_shader_parameter("belief_amt", 1.0 if map_on else 0.0)
	world.rock_mat.set_shader_parameter("fog_amt", 1.0 if fog_on else 0.0)
	if not (map_on or fog_on):
		return
	var mi := rp.map_index(t)
	if mi == _map_i:
		return
	_map_i = mi
	var mean := rp.decode_map(mi, "mean")
	var std := rp.decode_map(mi, "std")
	var data := PackedByteArray()
	data.resize(rp.w * rp.h * 2)
	for k in rp.w * rp.h:
		data[k * 2] = mean[k]
		data[k * 2 + 1] = std[k]
	belief_img.set_data(rp.w, rp.h, false, Image.FORMAT_RG8, data)
	belief_tex.update(belief_img)
