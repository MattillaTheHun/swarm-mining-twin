class_name Hud
extends CanvasLayer
## Minimal industrial HUD: clock and controls, KPI readout, fleet list, layer toggles, timeline, legend.

signal layer_toggled(name: String, on: bool)
signal seek(t: float)
signal play_toggled
signal speed_changed(dir: int)
signal follow_robot(i: int)
signal switch_run

const AMBER := Color("#fab219")
const INK := Color(0.86, 0.86, 0.84)
const MUTED := Color(0.55, 0.56, 0.58)
const PANEL := Color(0.035, 0.037, 0.042, 0.82)
const LAYER_INFO := [
	["veins", "1", "True veins", "what's really in the rock (hidden from the robots)"],
	["map", "2", "Swarm belief", "the shared grade map the robots built from noisy readings"],
	["fog", "3", "Uncertainty", "fog where the swarm still doesn't know the grade"],
	["beacons", "4", "Beacons + pheromones", "dropped beacons; amber glow = to-ore trail strength"],
	["links", "5", "Radio links", "beacon mesh back to the portal; red X = cut off"],
	["holes", "6", "Probe holes", "scout drill holes; gold where they crossed ore"],
	["cables", "7", "Tether cables", "diggers run on cable power from the portal"],
	["xray", "8", "X-ray rock", "sink barren rock so the ore stands up"],
	["fill", "9", "Backfill", "mined-out drifts filled with waste rock or paste"],
	["labels", "0", "Robot tags", "id and battery"],
	["lidar", "L", "Lidar scan", "click a robot to see it (lidar run only); the bright ring is what the simulation uses"],
	["dark", "O", "Lights out", "only the robots' own lamps: they need no tunnel lights, and neither does lidar"],
]

var rp: Replay
var font: SystemFont
var root: Control
var clock_lbl: Label
var speed_lbl: Label
var kpi_lbl: RichTextLabel
var fleet_box: VBoxContainer
var fleet_rows: Array = []
var slider: HSlider
var play_btn: Button
var layer_btns := {}
var hint_lbl: Label
var timeline_box: VBoxContainer
var caption_lbl: Label
var _cap_tw: Tween
var follow_lbl: Label
var _dragging := false
var inspector: Inspector
var inspect_panel: PanelContainer
var layers_panel: PanelContainer
var feed_lbl: RichTextLabel
var _feed_key := ""
var film := false            # recording: only the clock, the inspector and the caption
var panels: Array = []       # side panels hidden while filming


func build(replay: Replay, layers: Dictionary) -> void:
	rp = replay
	font = SystemFont.new()
	font.font_names = PackedStringArray(["SF Mono", "Menlo", "Monaco", "Courier New"])
	root = Control.new()
	root.set_anchors_preset(Control.PRESET_FULL_RECT)
	root.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(root)
	var th := Theme.new()
	th.default_font = font
	th.default_font_size = 13
	th.set_color("font_color", "Label", INK)
	th.set_color("font_color", "Button", INK)
	th.set_color("font_color", "CheckButton", INK)
	th.set_color("font_hover_color", "CheckButton", Color.WHITE)
	th.set_color("font_pressed_color", "CheckButton", AMBER)
	th.set_color("font_hover_pressed_color", "CheckButton", AMBER)
	var flat := StyleBoxFlat.new()
	flat.bg_color = Color(1, 1, 1, 0.06)
	flat.set_corner_radius_all(3)
	flat.content_margin_left = 8
	flat.content_margin_right = 8
	flat.content_margin_top = 3
	flat.content_margin_bottom = 3
	var hover := flat.duplicate()
	hover.bg_color = Color(1, 1, 1, 0.13)
	for kind in ["Button"]:
		th.set_stylebox("normal", kind, flat)
		th.set_stylebox("hover", kind, hover)
		th.set_stylebox("pressed", kind, hover)
		th.set_stylebox("focus", kind, StyleBoxEmpty.new())
	th.set_stylebox("focus", "CheckButton", StyleBoxEmpty.new())
	root.theme = th
	_build_top_left()
	_build_kpis()
	_build_fleet()
	_build_layers(layers)
	_build_inspector()
	_build_feed()
	_build_timeline()
	_build_legend()
	_no_focus(root)
	caption_lbl = Label.new()
	caption_lbl.add_theme_font_size_override("font_size", 20)
	caption_lbl.add_theme_color_override("font_color", Color(1, 1, 1))
	caption_lbl.add_theme_color_override("font_outline_color", Color(0, 0, 0, 0.9))
	caption_lbl.add_theme_constant_override("outline_size", 8)
	caption_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	caption_lbl.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	root.add_child(caption_lbl)
	caption_lbl.set_anchors_preset(Control.PRESET_CENTER_BOTTOM)
	caption_lbl.offset_left = -520
	caption_lbl.offset_right = 520
	caption_lbl.offset_top = -170
	caption_lbl.offset_bottom = -110
	caption_lbl.modulate.a = 0.0


func _panel(anchor: int, off: Vector2, min_size := Vector2.ZERO) -> PanelContainer:
	## A dark panel pinned to a screen corner/edge; `off` is the margin from that corner.
	var p := PanelContainer.new()
	var sb := StyleBoxFlat.new()
	sb.bg_color = PANEL
	sb.border_color = Color(1, 1, 1, 0.07)
	sb.set_border_width_all(1)
	sb.set_corner_radius_all(4)
	sb.content_margin_left = 14
	sb.content_margin_right = 14
	sb.content_margin_top = 10
	sb.content_margin_bottom = 10
	p.add_theme_stylebox_override("panel", sb)
	p.custom_minimum_size = min_size
	root.add_child(p)
	p.set_anchors_preset(anchor)
	match anchor:
		Control.PRESET_TOP_LEFT:
			p.offset_left = off.x
			p.offset_top = off.y
		Control.PRESET_TOP_RIGHT:
			p.grow_horizontal = Control.GROW_DIRECTION_BEGIN
			p.offset_right = -off.x
			p.offset_left = -off.x - min_size.x
			p.offset_top = off.y
		Control.PRESET_CENTER_LEFT:
			p.grow_vertical = Control.GROW_DIRECTION_BOTH
			p.offset_left = off.x
			p.offset_top = off.y
			p.offset_bottom = off.y
		Control.PRESET_BOTTOM_LEFT:
			p.grow_vertical = Control.GROW_DIRECTION_BEGIN
			p.offset_left = off.x
			p.offset_top = -off.y
			p.offset_bottom = -off.y
	return p


func _label(parent: Node, text: String, size := 13, col := INK) -> Label:
	var l := Label.new()
	l.text = text
	l.add_theme_font_size_override("font_size", size)
	l.add_theme_color_override("font_color", col)
	parent.add_child(l)
	return l


func _build_top_left() -> void:
	var p := _panel(Control.PRESET_TOP_LEFT, Vector2(16, 16))
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 2)
	p.add_child(v)
	var title := _label(v, "SWARM MINING TWIN", 15, AMBER)
	title.add_theme_constant_override("outline_size", 0)
	_label(v, "3D replay of the Python run · seed %d · %d robots" % [rp.run_seed, rp.robots.size()], 11, MUTED)
	var run := Button.new()
	run.text = "%s  ⇄" % rp.title
	run.tooltip_text = "Switch between the three runs of the same mine (R)"
	run.alignment = HORIZONTAL_ALIGNMENT_LEFT
	run.add_theme_font_size_override("font_size", 11)
	run.add_theme_color_override("font_color", Color("#59d9ff"))
	run.pressed.connect(func(): switch_run.emit())
	v.add_child(run)
	clock_lbl = _label(v, "", 26, INK)
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 6)
	v.add_child(row)
	play_btn = Button.new()
	play_btn.text = "❚❚"
	play_btn.custom_minimum_size = Vector2(38, 0)
	play_btn.pressed.connect(func(): play_toggled.emit())
	row.add_child(play_btn)
	var slow := Button.new()
	slow.text = "−"
	slow.pressed.connect(func(): speed_changed.emit(-1))
	row.add_child(slow)
	speed_lbl = _label(row, "", 13, INK)
	speed_lbl.custom_minimum_size = Vector2(120, 0)
	speed_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	var fast := Button.new()
	fast.text = "+"
	fast.pressed.connect(func(): speed_changed.emit(1))
	row.add_child(fast)
	follow_lbl = _label(v, "", 12, AMBER)


func _build_kpis() -> void:
	var p := _panel(Control.PRESET_TOP_RIGHT, Vector2(16, 16), Vector2(330, 0))
	var v := VBoxContainer.new()
	p.add_child(v)
	_label(v, "OPERATIONS", 12, AMBER)
	kpi_lbl = RichTextLabel.new()
	kpi_lbl.bbcode_enabled = true
	kpi_lbl.fit_content = true
	kpi_lbl.scroll_active = false
	kpi_lbl.custom_minimum_size = Vector2(300, 0)
	kpi_lbl.add_theme_font_override("normal_font", font)
	kpi_lbl.add_theme_font_override("bold_font", font)
	kpi_lbl.add_theme_font_size_override("normal_font_size", 13)
	kpi_lbl.add_theme_font_size_override("bold_font_size", 13)
	kpi_lbl.mouse_filter = Control.MOUSE_FILTER_IGNORE
	v.add_child(kpi_lbl)


func _build_fleet() -> void:
	var p := _panel(Control.PRESET_TOP_RIGHT, Vector2(16, 322), Vector2(330, 0))
	panels.append(p)
	fleet_box = VBoxContainer.new()
	fleet_box.add_theme_constant_override("separation", 1)
	if rp.robots.size() > 12:       # a colony's list scrolls
		var s := ScrollContainer.new()
		s.custom_minimum_size = Vector2(0, 230)
		s.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
		fleet_box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		s.add_child(fleet_box)
		p.add_child(s)
	else:
		p.add_child(fleet_box)
	_label(fleet_box, "FLEET  (click one to inspect it)", 12, AMBER)
	for i in rp.robots.size():
		var meta: Dictionary = rp.robots[i]
		var b := Button.new()
		b.alignment = HORIZONTAL_ALIGNMENT_LEFT
		b.flat = true
		b.add_theme_font_size_override("font_size", 12)
		b.pressed.connect(func(): follow_robot.emit(i))
		fleet_box.add_child(b)
		fleet_rows.append(b)


func _build_inspector() -> void:
	inspect_panel = _panel(Control.PRESET_TOP_LEFT, Vector2(16, 192))
	inspector = Inspector.new()
	inspect_panel.add_child(inspector)
	inspector.build(rp, font)
	inspect_panel.visible = false


func _build_feed() -> void:
	var p := _panel(Control.PRESET_BOTTOM_RIGHT, Vector2(16, 16), Vector2(330, 0))
	panels.append(p)
	p.grow_horizontal = Control.GROW_DIRECTION_BEGIN
	p.grow_vertical = Control.GROW_DIRECTION_BEGIN
	p.offset_right = -16
	p.offset_left = -346
	p.offset_bottom = -16
	p.offset_top = -16
	var v := VBoxContainer.new()
	p.add_child(v)
	_label(v, "EVENTS", 12, AMBER)
	feed_lbl = RichTextLabel.new()
	feed_lbl.bbcode_enabled = true
	feed_lbl.fit_content = true
	feed_lbl.scroll_active = false
	feed_lbl.custom_minimum_size = Vector2(300, 0)
	feed_lbl.add_theme_font_override("normal_font", font)
	feed_lbl.add_theme_font_size_override("normal_font_size", 11)
	feed_lbl.mouse_filter = Control.MOUSE_FILTER_IGNORE
	v.add_child(feed_lbl)


func _update_feed(t: int) -> void:
	var lo := 0
	for k in rp.events.size():
		if int(rp.events[k].t) <= t:
			lo = k + 1
	var key := str(lo)
	if key == _feed_key:
		return
	_feed_key = key
	var out := PackedStringArray()
	for k in range(maxi(0, lo - 7), lo):
		var e: Dictionary = rp.events[k]
		var m := int(e.t)
		var col: String = {"ore": "#fab219", "radio": "#59d9ff", "queue": "#e587ad"}.get(e.kind, "#a5a6a8")
		out.append("[color=#8c8d90]%d  %02d:%02d[/color]  [color=%s]%s[/color]" % [m / 1440 + 1, (m % 1440) / 60, m % 60, col, e.text])
	feed_lbl.text = "\n".join(out)


func _build_layers(layers: Dictionary) -> void:
	var p := _panel(Control.PRESET_TOP_LEFT, Vector2(16, 192))
	layers_panel = p
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 0)
	p.add_child(v)
	_label(v, "MAP LAYERS", 12, AMBER)
	for info in LAYER_INFO:
		var cb := CheckButton.new()
		cb.text = "%s  %s" % [info[1], info[2]]
		cb.tooltip_text = info[3]
		cb.button_pressed = layers.get(info[0], false)
		cb.add_theme_font_size_override("font_size", 12)
		var key: String = info[0]
		cb.toggled.connect(func(on): layer_toggled.emit(key, on))
		v.add_child(cb)
		layer_btns[key] = cb
	hint_lbl = _label(v, "", 11, MUTED)
	hint_lbl.custom_minimum_size = Vector2(250, 0)
	hint_lbl.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART


func _build_timeline() -> void:
	var p := _panel(Control.PRESET_BOTTOM_WIDE, Vector2(0, 0))
	panels.append(p)
	p.grow_vertical = Control.GROW_DIRECTION_BEGIN
	p.offset_left = 380
	p.offset_right = -380
	p.offset_top = -16
	p.offset_bottom = -16
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 3)
	p.add_child(v)
	timeline_box = v
	slider = HSlider.new()
	slider.min_value = 1
	slider.max_value = rp.ticks
	slider.step = 1
	slider.custom_minimum_size = Vector2(0, 18)
	slider.drag_started.connect(func(): _dragging = true)
	slider.drag_ended.connect(func(_c): _dragging = false)
	slider.value_changed.connect(func(val): if _dragging: seek.emit(val))
	var grab := StyleBoxFlat.new()
	grab.bg_color = AMBER
	var track := StyleBoxFlat.new()
	track.bg_color = Color(1, 1, 1, 0.12)
	track.content_margin_top = 2
	track.content_margin_bottom = 2
	var fill := StyleBoxFlat.new()
	fill.bg_color = Color(AMBER, 0.55)
	fill.content_margin_top = 2
	fill.content_margin_bottom = 2
	slider.add_theme_stylebox_override("slider", track)
	slider.add_theme_stylebox_override("grabber_area", fill)
	slider.add_theme_stylebox_override("grabber_area_highlight", fill)
	v.add_child(slider)
	var days := Control.new()
	days.custom_minimum_size = Vector2(0, 14)
	v.add_child(days)
	# "day N" sits at the minute day N starts, matching the clock
	for d in int(ceil(rp.ticks / 1440.0)):
		var l := _label(days, "day %d" % (d + 1), 10, MUTED)
		l.anchor_left = d * 1440.0 / rp.ticks
		l.anchor_right = l.anchor_left


func _build_legend() -> void:
	# compact status legend + controls, in the timeline panel (keeps the corners free for the scene)
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 10)
	timeline_box.add_child(row)
	for pair in [["dig", "digging/probing"], ["travel", "to face"], ["haul", "hauling"],
			["charging", "charging"], ["queue", "queued"], ["blocked", "blocked"], ["idle", "idle"]]:
		var sw := ColorRect.new()
		sw.color = RobotViews.ACT_COLORS[pair[0]]
		sw.custom_minimum_size = Vector2(9, 9)
		sw.size_flags_vertical = Control.SIZE_SHRINK_CENTER
		row.add_child(sw)
		_label(row, pair[1], 11, INK)
	var sp := Control.new()
	sp.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	row.add_child(sp)
	_label(row, "S/D/H = scout/digger/hauler", 11, MUTED)
	var help := _label(timeline_box, "Space play · ←/→ ±1 h · [ ] speed · F/Tab follow · Esc overview · C cinematic · M music · N sound · H hide HUD · right-drag orbit · shift-drag pan · wheel zoom", 10, MUTED)
	help.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	help.custom_minimum_size = Vector2(200, 0)


func _no_focus(node: Node) -> void:
	if node is Control:
		(node as Control).focus_mode = Control.FOCUS_NONE
	for c in node.get_children():
		_no_focus(c)


func set_film(on: bool) -> void:
	film = on
	for p in panels:
		p.visible = not on
	caption_lbl.offset_top = -96 if on else -170
	caption_lbl.offset_bottom = -36 if on else -110
	caption_lbl.add_theme_font_size_override("font_size", 25 if on else 20)
	if on:
		caption_lbl.offset_left = -420
		caption_lbl.offset_right = 760


func show_layer(name: String, on: bool) -> void:
	if layer_btns.has(name):
		layer_btns[name].set_pressed_no_signal(on)
		for info in LAYER_INFO:
			if info[0] == name:
				hint_lbl.text = ("%s: %s" % [info[2], info[3]]) if on else ""


func _fmt_clock(t: float) -> String:
	var m := int(t)
	return "DAY %d  %02d:%02d" % [m / 1440 + 1, (m % 1440) / 60, m % 60]


func update(t: float, speed: float, playing: bool, robots: RobotViews, follow_i: int) -> void:
	clock_lbl.text = _fmt_clock(t)
	play_btn.text = "❚❚" if playing else "▶"
	speed_lbl.text = ("%s min/s" % (str(int(speed)) if speed >= 1 else "%.1f" % speed)) if speed < 60 \
		else ("%.1f h/s" % (speed / 60.0) if speed < 1440 else "%.1f d/s" % (speed / 1440.0))
	if not _dragging:
		slider.set_value_no_signal(t)
	follow_lbl.text = ("● following %s  (Esc: overview)" % fleet_name(follow_i)) if follow_i >= 0 else ""
	inspect_panel.visible = follow_i >= 0
	layers_panel.visible = follow_i < 0 and not film
	inspector.show_robot(follow_i, int(t))
	_update_feed(int(t))
	var k := rp.kpi_at(int(t))
	if k.is_empty():
		kpi_lbl.text = "[color=#8c8d90]waiting for the first hour…[/color]"
	else:
		var ore: float = k.ore_t
		var out: float = k.waste_t                       # to the surface dump
		var back: float = k.get("waste_fill_t", 0.0)    # tipped back underground as fill
		var share := 100.0 * (out + back) / maxf(ore + out + back, 1e-6)
		kpi_lbl.text = "\n".join([
			_kv("Oxide recovered", "%.1f kg" % k.oxide_kg, "#fab219"),
			_kv("Ore to plant", "%.1f t" % ore),
			_kv("Waste hauled out", "%.1f t" % out),
			_kv("Waste backfilled", "%.1f t" % back),
			_kv("Waste share", "%.0f%%" % share),
			_kv("Cells dug", "%d" % k.cells_dug),
			_kv("Plant recovery", "%.0f%%" % k.recovery_pct),
			_kv("Map known", "%.0f%%" % k.map_known_pct),
			_kv("Ore found", "%.0f%%" % k.ore_found_pct),
			_kv("Charger queue", "%d" % k.queue),
			_kv("Beacons placed", "%d" % k.beacons),
			_kv("Robots in contact", "%d of %d" % [k.in_contact, rp.robots.size()]),
		])
	for i in fleet_rows.size():
		var v: Dictionary = robots.views[i]
		var act: String = v.get("act", "idle")
		var b: Button = fleet_rows[i]
		var batt := "cable" if v.tethered else "%3d%%" % int(v.get("batt", 0))
		var cargo := ""
		if v.role == "hauler":
			cargo = "  load %3d%%" % int(v.get("load_pct", 0))
		b.text = "%-8s %-9s %s%s" % [fleet_name(i), act, batt, cargo]
		b.add_theme_color_override("font_color", RobotViews.ACT_COLORS.get(act, INK).lightened(0.3))
		b.add_theme_color_override("font_hover_color", Color.WHITE)
		b.modulate = Color(1, 1, 1, 1.0 if (i == follow_i or follow_i < 0) else 0.75)


func fleet_name(i: int) -> String:
	if i < 0:
		return ""
	return rp.robot_name(i)


func _kv(k: String, v: String, col := "#dcdcd6") -> String:
	return "[color=#8c8d90]%s[/color]%s[color=%s]%s[/color]" % [k, " ".repeat(maxi(1, 19 - k.length())), col, v]


func caption(text: String) -> void:
	caption_lbl.text = text
	if _cap_tw:
		_cap_tw.kill()
	caption_lbl.modulate.a = 0.0
	_cap_tw = create_tween()
	_cap_tw.tween_property(caption_lbl, "modulate:a", 1.0, 0.4)
