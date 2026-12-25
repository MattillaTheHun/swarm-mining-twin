class_name RobotMind
extends Node3D
## Drawn in the mine for the selected robot: the face it chose, the ones it turned down, the way there,
## where it thinks it is (an ellipse of doubt) and who it can hear.

const AMBER := Color("#fab219")
const CYAN := Color("#59d9ff")
const SCAN := Color("#7dff9b")
const AZIMUTHS := 360
const SCAN_REACH := 10.0       # metres, as in the simulation
const SCAN_Y := 0.36           # height of the scanner on the robot
const TOP := 0.80           # just above the cut surface of the rock

var rp: Replay
var world: World
var robots: RobotViews
var mesh := ImmediateMesh.new()
var tags: Array[Label3D] = []
var scan_mesh := ArrayMesh.new()
var scan_mi: MeshInstance3D
var _scan_ms := -1000
var _thin := 1.0            # line widths follow the camera, so markers look the same near and far


func build(replay: Replay, w: World, r: RobotViews) -> void:
	rp = replay
	world = w
	robots = r
	var mi := MeshInstance3D.new()
	mi.mesh = mesh
	var m := StandardMaterial3D.new()
	m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	m.vertex_color_use_as_albedo = true
	m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	m.cull_mode = BaseMaterial3D.CULL_DISABLED
	m.no_depth_test = true
	m.disable_fog = true
	mi.material_override = m
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(mi)
	scan_mi = MeshInstance3D.new()
	scan_mi.mesh = scan_mesh
	var sm := ShaderMaterial.new()
	sm.shader = load("res://shaders/lidar_points.gdshader")
	scan_mi.material_override = sm
	scan_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(scan_mi)
	for k in 4:
		var l := Label3D.new()
		l.font = r.mono
		l.font_size = 40
		l.fixed_size = true
		l.pixel_size = 0.00042
		l.outline_size = 10
		l.billboard = BaseMaterial3D.BILLBOARD_ENABLED
		l.no_depth_test = true
		add_child(l)
		tags.append(l)


func _ribbon(a: Vector3, b: Vector3, width: float, col: Color) -> void:
	var d := b - a
	d.y = 0.0
	if d.length() < 1e-4:
		return
	var s := Vector3(-d.z, 0, d.x).normalized() * width * 0.5 * _thin
	for p in [a - s, a + s, b + s, a - s, b + s, b - s]:
		mesh.surface_set_color(col)
		mesh.surface_add_vertex(p)


func _square(c: Vector2i, half: float, width: float, col: Color) -> void:
	var o := world.cell_pos(c.x, c.y, TOP)
	var q := [Vector3(-half, 0, -half), Vector3(half, 0, -half), Vector3(half, 0, half), Vector3(-half, 0, half)]
	for k in 4:
		_ribbon(o + q[k], o + q[(k + 1) % 4], width, col)


func update(t: float, i: int, lidar := true) -> void:
	visible = i >= 0 and (robots.views[i].root as Node3D).visible
	if not visible:
		return
	var ti := int(t)
	var here: Vector3 = (robots.views[i].root as Node3D).global_position
	_update_scan(here, lidar and rp.localization in ["lidar", "fusion"] and not rp.in_yard(i, ti))
	_thin = clampf(get_viewport().get_camera_3d().global_position.distance_to(here) / 9.0, 0.3, 3.0)
	mesh.clear_surfaces()
	mesh.surface_begin(Mesh.PRIMITIVE_TRIANGLES)
	_ribbon(here, here + Vector3(0.001, 0, 0), 0.001, Color(0, 0, 0, 0))     # never an empty surface
	for l in tags:
		l.visible = false
	var act: String = rp.activities[int(rp.robots_at(ti)[i][3])]
	var got := rp.why_at(i, ti)
	if not got.is_empty() and (act in ["dig", "probe", "travel", "blocked"]):
		var d: Dictionary = got.w
		var c := Vector2i(int(d.cell[1]), int(d.cell[0]))
		_square(c, 0.24, 0.035, AMBER)
		if d.has("score"):
			_tag(0, c, "%.2f" % float(d.score), AMBER)
		var k := 1
		for o in d.get("others", []):
			var oc := Vector2i(int(o[1]), int(o[0]))
			_square(oc, 0.2, 0.018, Color(0.85, 0.87, 0.9, 0.65))
			_tag(k, oc, "%.2f" % float(o[2]), Color(0.8, 0.82, 0.85))
			k += 1
		if act == "travel":
			var near := _doorstep(c, ti)
			if near.x >= 0:
				var way := world.path(robots.views[i].cell, near)
				for j in way.size() - 1:
					_ribbon(world.cell_pos(way[j].x, way[j].y, 0.06), world.cell_pos(way[j + 1].x, way[j + 1].y, 0.06), 0.03, Color(AMBER, 0.55))
	if rp.has_estimates and not rp.in_yard(i, ti):
		var e := rp.estimate_at(i, ti)
		var o := here + Vector3(e.off.x, 0.0, e.off.y)
		o.y = 0.34
		var u := Vector3(cos(e.tilt), 0, sin(e.tilt)) * maxf(2.0 * e.a, 0.03)
		var v := Vector3(-sin(e.tilt), 0, cos(e.tilt)) * maxf(2.0 * e.b, 0.03)
		var last := o + u
		for s in range(1, 41):
			var p := o + u * cos(TAU * s / 40.0) + v * sin(TAU * s / 40.0)
			_ribbon(last, p, 0.02, Color(CYAN, 0.95))
			for q in [o, last, p]:
				mesh.surface_set_color(Color(CYAN, 0.10))
				mesh.surface_add_vertex(q)
			last = p
		_ribbon(o - Vector3(0.05, 0, 0), o + Vector3(0.05, 0, 0), 0.015, CYAN)
		_ribbon(o - Vector3(0, 0, 0.05), o + Vector3(0, 0, 0.05), 0.015, CYAN)
		for h in rp.hears(i, ti):
			if h == i:
				continue
			var there: Vector3 = world.cell_pos(rp.entrance.x, rp.entrance.y, 1.0)
			if h >= 0:
				if not (robots.views[h].root as Node3D).visible:
					continue
				there = (robots.views[h].root as Node3D).global_position
			_ribbon(Vector3(here.x, 1.0, here.z), Vector3(there.x, 1.0, there.z), 0.015, Color(CYAN, 0.35))
	mesh.surface_end()


func _update_scan(here: Vector3, on: bool) -> void:
	## The laser scan. The simulation casts 72 beams in ONE level ring, because its mine is one level: that ring
	## is drawn bright. The dimmer rings above and below are only drawn, the way a real 16-ring scanner would see
	## the same drift. Beams that would hit the roof are left out, since the roof is cut away here.
	scan_mi.visible = on
	if not on:
		return
	var turn := fmod(Time.get_ticks_msec() * 0.0009, 1.0)
	(scan_mi.material_override as ShaderMaterial).set_shader_parameter("head", turn)
	var now := Time.get_ticks_msec()
	if now - _scan_ms < 120:
		return
	_scan_ms = now
	var pts := PackedVector3Array()
	var cols := PackedColorArray()
	var uvs := PackedVector2Array()
	for k in AZIMUTHS:
		var a := TAU * k / AZIMUTHS
		var way := Vector3(cos(a), 0, sin(a))
		var hit := _reach(here, way)
		for ring in 17:
			var level := ring == 8
			var tilt := tan(deg_to_rad((ring - 8) * 2.0))
			var d := hit
			if tilt < 0.0:
				d = minf(d, SCAN_Y / -tilt)               # lands on the floor first
			if d < 0.15 or d >= SCAN_REACH or SCAN_Y + d * tilt > rp.drift_h:
				continue
			if level and k % 5 != 0 or not level and k % 2 != 0:
				continue
			d += 0.012 * sin(k * 12.9898 + ring * 78.233 + _scan_ms * 0.01)       # about a centimetre of noise
			pts.append(Vector3(here.x, SCAN_Y + d * tilt + 0.004, here.z) + way * d)
			cols.append(Color(SCAN, 1.0) if level else Color(0.35, 0.75, 0.62, 0.5))
			uvs.append(Vector2(float(k) / AZIMUTHS, 0))
	scan_mesh.clear_surfaces()
	if pts.is_empty():
		return
	var arr := []
	arr.resize(Mesh.ARRAY_MAX)
	arr[Mesh.ARRAY_VERTEX] = pts
	arr[Mesh.ARRAY_COLOR] = cols
	arr[Mesh.ARRAY_TEX_UV] = uvs
	scan_mesh.add_surface_from_arrays(Mesh.PRIMITIVE_POINTS, arr)


func _reach(from: Vector3, way: Vector3) -> float:
	## Metres to the first rock or fill along a level beam: hop from cell border to cell border.
	var c := int(from.x / rp.cell)
	var r := int(from.z / rp.cell)
	var sx := 1 if way.x > 0.0 else -1
	var sz := 1 if way.z > 0.0 else -1
	var dx := rp.cell / maxf(absf(way.x), 1e-6)
	var dz := rp.cell / maxf(absf(way.z), 1e-6)
	var tx := ((c + (1 if sx > 0 else 0)) * rp.cell - from.x) / (way.x if absf(way.x) > 1e-6 else 1e-6 * sx)
	var tz := ((r + (1 if sz > 0 else 0)) * rp.cell - from.z) / (way.z if absf(way.z) > 1e-6 else 1e-6 * sz)
	var d := 0.0
	while d < SCAN_REACH:
		if tx < tz:
			d = tx
			tx += dx
			c += sx
		else:
			d = tz
			tz += dz
			r += sz
		if c < 0 or r < 0 or c >= rp.w or r >= rp.h or world.open_now[rp.idx(c, r)] != 1:
			return d
	return SCAN_REACH


func _tag(k: int, c: Vector2i, text: String, col: Color) -> void:
	var l := tags[k]
	l.visible = true
	l.text = text
	l.modulate = col
	l.position = world.cell_pos(c.x, c.y, TOP + 0.14)


func _doorstep(c: Vector2i, t: int) -> Vector2i:
	for d in [Vector2i(1, 0), Vector2i(-1, 0), Vector2i(0, 1), Vector2i(0, -1)]:
		var n: Vector2i = c + d
		if n.x >= 0 and n.y >= 0 and n.x < rp.w and n.y < rp.h and rp.is_open(rp.idx(n.x, n.y), t):
			return n
	return Vector2i(-1, -1)
