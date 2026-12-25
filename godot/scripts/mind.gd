class_name RobotMind
extends Node3D
## Drawn in the mine for the selected robot: the face it chose, the ones it turned down, the way there,
## where it thinks it is (an ellipse of doubt) and who it can hear.

const AMBER := Color("#fab219")
const CYAN := Color("#59d9ff")
const SCAN := Color("#7dff9b")
const TOP := 0.80           # just above the cut surface of the rock

var rp: Replay
var world: World
var robots: RobotViews
var mesh := ImmediateMesh.new()
var tags: Array[Label3D] = []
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


func update(t: float, i: int) -> void:
	visible = i >= 0 and (robots.views[i].root as Node3D).visible
	if not visible:
		return
	var ti := int(t)
	var here: Vector3 = (robots.views[i].root as Node3D).global_position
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
		if rp.localization in ["lidar", "fusion"]:
			_draw_scan(here, ti, t)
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


func _draw_scan(here: Vector3, ti: int, t: float) -> void:
	## The laser scan: the same 72 beams and 10 m reach as the simulation, cast through the same open drifts.
	var head := fmod(Time.get_ticks_msec() * 0.004, TAU)          # a bright sweep going round, for show
	for k in 72:
		var a := deg_to_rad(2.5 + 5.0 * k)
		var way := Vector3(cos(a), 0, sin(a))
		var hit := -1.0
		var s := 0.1
		while s < 10.0:
			var p := here + way * s
			var c := int(p.x / rp.cell)
			var r := int(p.z / rp.cell)
			if c < 0 or r < 0 or c >= rp.w or r >= rp.h or not rp.is_open(rp.idx(c, r), ti):
				hit = s
				break
			s += 0.05
		if hit < 0.0:
			continue
		var from := Vector3(here.x, 0.42, here.z)
		var to := from + way * hit
		var lag := fposmod(head - a, TAU) / TAU
		_ribbon(from, to, 0.008, Color(SCAN, 0.10 + 0.5 * pow(1.0 - lag, 6.0)))
		var d := 0.022 * _thin
		for q in [Vector3(-d, 0, 0), Vector3(0, 0, -d), Vector3(d, 0, 0), Vector3(-d, 0, 0), Vector3(d, 0, 0), Vector3(0, 0, d)]:
			mesh.surface_set_color(Color(SCAN, 0.95))
			mesh.surface_add_vertex(to + q)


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
