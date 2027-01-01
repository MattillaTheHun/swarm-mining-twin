class_name Inspector
extends Control
## The robot inspector: click a robot to see why it chose its rock, where it thinks it is, who it can hear
## and the map it is working from. Every number comes from the log the Python run wrote; nothing is re-derived.

const AMBER := Color("#fab219")
const CYAN := Color("#59d9ff")
const INK := Color(0.86, 0.86, 0.84)
const MUTED := Color(0.60, 0.61, 0.63)
const GOOD := Color("#fab219")
const BAD := Color("#7f93ad")
const W := 318.0
const HISTORY := 240        # minutes of position history in the chart
const MAP_PX := 5.0

var rp: Replay
var font: Font
var robot := -1
var _t := -1
var _y := 0.0
var _map_tex: ImageTexture
var _map_key := ""


func build(replay: Replay, f: Font) -> void:
	rp = replay
	font = f
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	custom_minimum_size = Vector2(W, 400)


func show_robot(i: int, t: int) -> void:
	if i == robot and t == _t:
		return
	robot = i
	_t = t
	queue_redraw()


func _text(s: String, x: float, size := 12, col := INK, right := false) -> void:
	if right:
		draw_string(font, Vector2(0, _y), s, HORIZONTAL_ALIGNMENT_RIGHT, W, size, col)
	else:
		draw_string(font, Vector2(x, _y), s, HORIZONTAL_ALIGNMENT_LEFT, -1, size, col)


func _head(s: String, note := "") -> void:
	_y += 24.0
	draw_line(Vector2(0, _y - 16), Vector2(W, _y - 16), Color(1, 1, 1, 0.09))
	_text(s, 0, 12, AMBER)
	if note != "":
		_text(note, 0, 11, MUTED, true)


func _draw() -> void:
	if robot < 0:
		return
	_y = 13.0
	var row: Array = rp.robots_at(_t)[robot]
	var act: String = rp.activities[int(row[3])]
	_text(rp.robot_name(robot).to_upper(), 0, 15, AMBER)
	_text(act, 0, 12, RobotViews.ACT_COLORS.get(act, INK).lightened(0.25), true)
	_draw_why(act)
	if rp.has_estimates:
		_draw_position()
		_draw_radio()
	_draw_map()
	var want := Vector2(W, _y + 4.0)
	if custom_minimum_size != want:
		set_deferred("custom_minimum_size", want)


func _ago(minutes: int) -> String:
	return "%d min ago" % minutes if minutes < 90 else "%.1f h ago" % (minutes / 60.0)


func _draw_why(act: String) -> void:
	var w := rp.why_at(robot, _t)
	if w.is_empty():
		_head("WHY THIS ROCK")
		_y += 18.0
		_text("No choice made yet: waiting at the portal.", 0, 11, MUTED)
		return
	var d: Dictionary = w.w
	var age := _ago(_t - int(w.t)) if _t > int(w.t) else "just now"
	var current: bool = act in ["dig", "probe", "travel", "blocked"] or (d.kind == "haul" and act == "haul")
	_head("WHY THIS ROCK" if d.kind != "haul" else "WHY THIS PILE", ("chosen " if current else "last choice ") + age)
	_y += 18.0
	var cells := int(d.cells)
	match str(d.kind):
		"dig":
			_text("Cut a face %d m away. Its map says %.2f%% ± %.2f." % [roundi(cells * rp.cell), d.mean, d.std], 0, 11)
			_bars([["What the map promises", d.rock], ["Scent trail", d.scent], ["Distance", d.travel],
				["Slow, hard rock", d.digging], ["Others close by", d.crowd]], float(d.score))
		"probe":
			_text("Drill %.1f m into rock it is unsure of:" % (int(d.holes) * rp.cell), 0, 11)
			_y += 15.0
			_text("%.2f%% ± %.2f, %d m away." % [d.mean, d.std, roundi(cells * rp.cell)], 0, 11)
			_bars([["What it would learn", d.learn], ["Distance", d.travel]], float(d.score))
		"haul":
			_text("%d kg of broken rock waiting %d m away." % [roundi(float(d.tonnes) * 1000), roundi(cells * rp.cell)], 0, 11)
			_y += 15.0
			_text("Booked %d kg so no one else comes for it." % roundi(float(d["take"]) * 1000), 0, 11)
	var others: Array = d.get("others", [])
	if not others.is_empty():
		_y += 17.0
		var s := PackedStringArray()
		for o in others:
			s.append("%.2f" % float(o[2]))
		_text("Next best faces scored  " + "   ".join(s), 0, 11, MUTED)


func _bars(terms: Array, total: float) -> void:
	## Each term adds to or takes from the score (in % rare earth, the currency of the choice).
	var biggest := absf(total)
	for term in terms:
		biggest = maxf(biggest, absf(float(term[1])))
	var x0 := 190.0
	var scale := 72.0 / maxf(biggest, 0.01)
	for term in terms:
		var v := float(term[1])
		_y += 16.0
		_text(term[0], 0, 11, INK if absf(v) >= 0.005 else MUTED)
		var len := v * scale
		draw_rect(Rect2(x0 + minf(len, 0.0), _y - 9, maxf(absf(len), 1.0), 9), GOOD if v >= 0 else BAD)
		_text("%+.2f" % v if absf(v) >= 0.005 else "0", 0, 11, INK if absf(v) >= 0.005 else MUTED, true)
	_y += 17.0
	draw_line(Vector2(x0, _y - 13 - 16 * terms.size()), Vector2(x0, _y - 11), Color(1, 1, 1, 0.25))
	_text("Score", 0, 11)
	_text("%.2f" % total, 0, 12, AMBER, true)


func _draw_position() -> void:
	var e := rp.estimate_at(robot, _t)
	_head("WHERE IT THINKS IT IS", "no GPS: " + {"beacons": "beacons", "lidar": "lidar", "fusion": "lidar + beacons"}.get(rp.localization, "wheels only"))
	_y += 18.0
	if int(rp.robots_at(_t)[robot][7]) == 1 or rp.in_yard(robot, _t):
		_text("At the portal, where its position is known.", 0, 11)
	else:
		_text("Unsure by ±%.2f m. Really off by %.2f m." % [e.sd, e.off.length()], 0, 11)
	# doubt (shaded, about 95% of the time the error should be inside) and the real error (line)
	var h := 46.0
	var top := _y + 8.0
	var n := mini(HISTORY, _t - 1)
	if n < 5:
		_y = top + h
		return
	var peak := 0.5
	var sds := PackedFloat32Array()
	var errs := PackedFloat32Array()
	for k in n + 1:
		var q := rp.estimate_at(robot, _t - n + k)
		sds.append(2.0 * q.sd)
		errs.append(q.off.length())
		peak = maxf(peak, maxf(2.0 * q.sd, q.off.length()))
	var line := PackedVector2Array()
	for k in n + 1:
		var x := W * k / n
		var up := top + h - h * sds[k] / peak
		if k > 0:
			var x0 := W * (k - 1) / n
			draw_rect(Rect2(x0, up, x - x0, top + h - up), Color(CYAN, 0.22))
		line.append(Vector2(x, top + h - h * errs[k] / peak))
	draw_polyline(line, INK, 1.2, true)
	draw_line(Vector2(0, top + h), Vector2(W, top + h), Color(1, 1, 1, 0.2))
	_y = top + 9
	_text("%.1f m" % peak, 0, 10, MUTED)
	_y = top + h + 14
	_text("shaded: its own doubt · line: real error · last %d h" % int(ceil(n / 60.0)), 0, 10, MUTED)


func _draw_radio() -> void:
	var g := rp.hears(robot, _t)
	_head("WHO IT CAN HEAR", "no network")
	_y += 18.0
	if g.is_empty():
		_text("Nobody. It decides alone, from what it knows.", 0, 11)
		return
	var names := PackedStringArray()
	for o in g:
		if o != robot:
			names.append("portal" if o < 0 else rp.robot_name(o))
	var line := ""
	for s in names:
		if (line + s).length() > 42:
			_text(line, 0, 11)
			_y += 15.0
			line = ""
		line += ("" if line == "" else ", ") + s
	_text(line, 0, 11)


func _draw_map() -> void:
	var own: bool = rp.has_estimates and rp.robots[robot].role != "hauler"
	var m := rp.own_map_at(robot, _t) if own else rp.shared_map_at(_t)
	_head("ITS OWN MAP" if own else ("MAP AT THE ENTRANCE" if rp.has_estimates else "THE SHARED MAP"), "gold = thinks it's ore")
	var top := _y + 8.0
	var key := "%s|%d|%d" % [m.t, robot if own else -1, _t / 10]
	if key != _map_key:
		_map_key = key
		var img := Image.create(rp.w, rp.h, false, Image.FORMAT_RGB8)
		for r in rp.h:
			for c in rp.w:
				var i := rp.idx(c, r)
				var g := (float(m.data[i]) / 255.0 * rp.grade_max) if m.data.size() > i else 0.0
				var col := Color(0.075, 0.08, 0.09).lerp(AMBER, clampf((g - 0.1) / 1.2, 0.0, 1.0))
				if rp.is_open(i, _t):
					col = Color(0.34, 0.36, 0.40)
				img.set_pixel(c, r, col)
		_map_tex = ImageTexture.create_from_image(img)
	texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
	var s := W / rp.w
	draw_texture_rect(_map_tex, Rect2(0, top, W, rp.h * s), false)
	draw_rect(Rect2(0, top, W, rp.h * s), Color(1, 1, 1, 0.12), false)
	var rows := rp.robots_at(_t)
	var w := rp.why_at(robot, _t)
	if not w.is_empty():
		var c: Array = w.w.cell
		draw_rect(Rect2(float(c[1]) * s - 1.5, top + float(c[0]) * s - 1.5, s + 3, s + 3), Color.WHITE, false, 1.5)
	var at := Vector2((float(rows[robot][1]) + 0.5) * s, top + (float(rows[robot][0]) + 0.5) * s)
	draw_circle(at, 4.0, Color.BLACK)
	draw_circle(at, 3.0, CYAN)
	_y = top + rp.h * s + 14
	_text("dot: robot · square: its choice · grey: dug out", 0, 10, MUTED)
