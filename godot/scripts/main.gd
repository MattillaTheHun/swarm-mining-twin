extends Node3D
## Swarm Mining Twin, 3D replay. Loads the Python run's replay file and plays it back.
## Python is the single source of truth: nothing here changes the numbers. Rock chunks, sparks,
## dust and cables are cosmetic effects layered on top of what the log says happened.
##
## Command-line options (after "--"):
##   --replay=res://data/seed42_7d.json.gz   which run to play
##   --tick=3000                            start at this minute
##   --speed=60                             minutes of mine time per real second
##   --shot=/abs/path.png                   render one frame to a PNG and quit (with --cam, --layers)
##   --frames=12                            frames to run before the shot (effects need a few)
##   --cam=overview|follow:3|orbit:yaw,pitch,dist,col,row
##   --dist=2.5                            camera distance, metres
##   --showroom          the three robot models on a lit pad (camera: --cam=orbit:yaw,pitch,dist,99.5,19.5)
##   --layers=veins,map,...                 exact set; or +name,-name to change the defaults
##   --nohud  --mute  --cinematic

const DEFAULT_REPLAY := "res://data/seed42_7d.json.gz"
# the same mine three ways: exact positions and a shared map; no GPS and no network; the same with lidar.
# Then 32 robots on a mine four times the size
const RUNS := [DEFAULT_REPLAY, "res://data/seed42_7d_nogps.json.gz", "res://data/seed42_7d_lidar.json.gz",
	"res://data/seed42_3d_colony.json.gz"]
static var chosen := ""         # set when the viewer switches runs
const SPEEDS := [0.5, 1.0, 2.0, 5.0, 10.0, 20.0, 30.0, 60.0, 120.0, 240.0, 480.0, 1440.0]

var rp := Replay.new()
var world: World
var robots: RobotViews
var overlays: Overlays
var effects: Effects
var audio: AudioRig
var hud: Hud
var mind: RobotMind
var rig: CameraRig
var env: WorldEnvironment
var clock_t := 1.0              # current minute (float)
var speed := 30.0               # minutes per second
var playing := true
var args := {}
var shot_frames := -1
var follow_i := -1
var _fps_t := 0.0
var lights: Array[Light3D] = []      # the studio lights: there so we can see, not part of the mine
var _dark := false
var layers := {
	"veins": false, "xray": false, "map": false, "fog": false, "beacons": true,
	"links": false, "holes": false, "cables": true, "fill": true, "labels": true, "lidar": true, "dark": false,
}


func _ready() -> void:
	for a in OS.get_cmdline_user_args():
		var kv := a.trim_prefix("--").split("=", true, 1)
		args[kv[0]] = kv[1] if kv.size() > 1 else "1"
	if chosen == "":
		chosen = args.get("replay", {"story": RUNS[2], "colony": RUNS[3]}.get(args.get("reel", ""), DEFAULT_REPLAY))
	if not rp.load_file(chosen):
		get_tree().quit(1)
		return
	_setup_environment()
	world = World.new()
	world.name = "World"
	add_child(world)
	world.build(rp)
	robots = RobotViews.new()
	robots.name = "Robots"
	add_child(robots)
	robots.build(rp, world)
	overlays = Overlays.new()
	overlays.name = "Overlays"
	add_child(overlays)
	overlays.build(rp, world, robots)
	mind = RobotMind.new()
	mind.name = "Mind"
	add_child(mind)
	mind.build(rp, world, robots)
	effects = Effects.new()
	effects.name = "Effects"
	add_child(effects)
	effects.build(rp, world, robots)
	audio = AudioRig.new()
	audio.name = "Audio"
	add_child(audio)
	audio.build(rp, robots, effects, args.has("mute") or args.has("shot"))
	rig = CameraRig.new()
	rig.name = "CameraRig"
	add_child(rig)
	var big := rp.w / 60.0         # a bigger mine needs the camera further back
	rig.set_home(world.center() + Vector3(-2.6, 0.3, 1.2) * big, 34.0 * big)
	(lights[0] as DirectionalLight3D).directional_shadow_max_distance = 60.0 * big
	rig.cinematic = args.has("cinematic")
	clock_t = float(args.get("tick", "1"))
	speed = float(args.get("speed", str(speed)))
	_apply_layer_args()
	hud = Hud.new()
	hud.name = "Hud"
	add_child(hud)
	hud.build(rp, layers)
	hud.visible = not args.has("nohud")
	hud.layer_toggled.connect(_set_layer)
	hud.seek.connect(_seek)
	hud.play_toggled.connect(func(): playing = not playing)
	hud.speed_changed.connect(_step_speed)
	hud.follow_robot.connect(_follow)
	hud.switch_run.connect(_switch_run)
	if args.has("debug_no"):     # A/B checks: --debug_no=dust,sparks,head,lamp
		var off: String = args.debug_no
		for node in get_tree().root.find_children("*", "GPUParticles3D", true, false):
			if off.contains("dust") and (node as GPUParticles3D).amount in [14, 30, 40]:
				node.visible = false
			if off.contains("sparks") and (node as GPUParticles3D).amount in [18, 48]:
				node.visible = false
		for node in get_tree().root.find_children("*", "Light3D", true, false):
			if off.contains("head") and node is SpotLight3D:
				node.visible = false
			if off.contains("lamp") and node is OmniLight3D:
				node.visible = false
	if args.has("showroom"):
		var room := Showroom.new()
		add_child(room)
		room.build(robots.mono)
	_apply(int(clock_t))
	if args.has("cam"):
		_apply_cam_arg(args.cam)
	if args.has("dist"):
		rig.dist = float(args.dist)
	if args.has("reel"):
		reel_t = 0.0
		if args.reel in ["story", "colony"]:
			hud.set_film(true)
		_run_reel(0.0)
	if args.has("shot"):
		playing = args.has("play")
		shot_frames = int(args.get("frames", "12"))
		rig.snap()


func _setup_environment() -> void:
	env = WorldEnvironment.new()
	var e := Environment.new()
	e.background_mode = Environment.BG_COLOR
	e.background_color = Color(0.02, 0.021, 0.024)
	e.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	e.ambient_light_color = Color(0.62, 0.62, 0.64)
	e.ambient_light_energy = 0.3
	e.tonemap_mode = Environment.TONE_MAPPER_AGX
	e.tonemap_exposure = 1.75
	e.glow_enabled = true
	e.glow_intensity = 0.45
	e.glow_bloom = 0.02
	e.glow_hdr_threshold = 1.2
	e.ssao_enabled = true
	e.ssao_radius = 0.6
	e.ssao_intensity = 1.6
	e.ssr_enabled = true
	e.ssr_max_steps = 48
	e.ssr_depth_tolerance = 0.3
	e.adjustment_enabled = true
	e.adjustment_contrast = 1.12
	e.adjustment_saturation = 1.08
	# dusty air: headlamps show as beams
	e.volumetric_fog_enabled = true
	e.volumetric_fog_density = 0.008
	e.volumetric_fog_albedo = Color(0.75, 0.70, 0.62)
	e.volumetric_fog_length = 40.0
	e.volumetric_fog_ambient_inject = 0.0
	e.volumetric_fog_sky_affect = 0.0
	env.environment = e
	add_child(env)
	var key := DirectionalLight3D.new()
	key.name = "KeyLight"
	key.rotation = Vector3(deg_to_rad(-33.0), deg_to_rad(-62.0), 0)
	key.light_energy = 1.7
	key.light_volumetric_fog_energy = 0.15
	key.light_color = Color(1.0, 0.95, 0.88)
	key.shadow_enabled = true
	key.directional_shadow_max_distance = 60.0
	add_child(key)
	lights.append(key)
	var fill := DirectionalLight3D.new()
	fill.name = "FillLight"
	fill.rotation = Vector3(deg_to_rad(-30.0), deg_to_rad(140.0), 0)
	fill.light_energy = 0.22
	fill.light_color = Color(0.80, 0.86, 1.0)
	fill.light_specular = 0.0
	fill.light_volumetric_fog_energy = 0.0
	add_child(fill)
	lights.append(fill)


func _apply_layer_args() -> void:
	if not args.has("layers"):
		return
	var spec: String = args.layers
	var absolute := not (spec.begins_with("+") or spec.begins_with("-"))
	if absolute:
		for k in layers:
			layers[k] = false
	for item in spec.split(","):
		item = item.strip_edges()
		if item.begins_with("-"):
			layers[item.substr(1)] = false
		elif item != "":
			layers[item.trim_prefix("+")] = true


func _apply_cam_arg(spec: String) -> void:
	if spec == "overview":
		rig.overview()
	elif spec.begins_with("follow:"):
		_follow(int(spec.substr(7)))
	elif spec.begins_with("orbit:"):
		var v := spec.substr(6).split_floats(",")
		rig.yaw = deg_to_rad(v[0])
		rig.pitch = deg_to_rad(v[1])
		rig.dist = v[2]
		if v.size() >= 5:
			rig.target = world.cell_pos(v[3], v[4], 0.3)


func _set_layer(name: String, on: bool) -> void:
	layers[name] = on
	hud.show_layer(name, on)
	audio.click()


func _seek(t: float) -> void:
	clock_t = clampf(t, 1.0, float(rp.ticks))
	effects.on_seek(int(clock_t))


func _step_speed(dir: int) -> void:
	var i := 0
	for k in SPEEDS.size():
		if SPEEDS[k] <= speed + 1e-6:
			i = k
	speed = SPEEDS[clampi(i + dir, 0, SPEEDS.size() - 1)]
	audio.click()


func _follow(i: int) -> void:
	follow_i = i
	if i < 0:
		rig.overview()
	else:
		rig.follow_node(robots.views[i].root)
		if speed > 10.0:
			speed = 5.0     # slow down so the work is watchable up close
	audio.click()


func _switch_run() -> void:
	chosen = RUNS[(RUNS.find(chosen) + 1) % RUNS.size()]
	get_tree().reload_current_scene()


func _pick(at: Vector2) -> void:
	## Click a robot to inspect it: the nearest one on screen, within reach of the pointer.
	var best := -1
	var best_d := 45.0
	for i in robots.views.size():
		var n: Node3D = robots.views[i].root
		if not n.visible or rig.cam.is_position_behind(n.global_position):
			continue
		var d := rig.cam.unproject_position(n.global_position + Vector3(0, 0.15, 0)).distance_to(at)
		if d < best_d:
			best_d = d
			best = i
	if best >= 0 and best != follow_i:
		_follow(best)


func _unhandled_input(ev: InputEvent) -> void:
	if ev is InputEventMouseButton and ev.pressed and ev.button_index == MOUSE_BUTTON_LEFT:
		_pick(ev.position)
		return
	if not (ev is InputEventKey and ev.pressed and not ev.echo):
		return
	var k := (ev as InputEventKey).keycode
	match k:
		KEY_SPACE:
			playing = not playing
		KEY_LEFT:
			_seek(clock_t - 60.0)
		KEY_RIGHT:
			_seek(clock_t + 60.0)
		KEY_BRACKETLEFT, KEY_MINUS:
			_step_speed(-1)
		KEY_BRACKETRIGHT, KEY_EQUAL:
			_step_speed(1)
		KEY_F, KEY_TAB:
			_follow((follow_i + 1) % robots.views.size())
		KEY_ESCAPE:
			_follow(-1)
		KEY_H:
			hud.visible = not hud.visible
		KEY_C:
			rig.cinematic = not rig.cinematic
		KEY_R:
			_switch_run()
		KEY_M:
			audio.toggle_music()
		KEY_N:
			audio.toggle_all()
		KEY_HOME:
			_seek(1.0)
		_:
			for info in Hud.LAYER_INFO:
				if OS.get_keycode_string(k) == info[1]:
					_set_layer(info[0], not layers[info[0]])


func _apply(t: int) -> void:
	world.apply(t)
	world.set_layers(1.0 if layers.veins else 0.0, 1.0 if layers.xray else 0.0)
	world.fill_visible(layers.fill)
	robots.show_labels = layers.labels
	if layers.dark != _dark:
		_dark = layers.dark
		for l in lights:
			l.visible = not _dark
		env.environment.ambient_light_energy = 0.09 if _dark else 0.3
		for v in robots.views:
			(v.head as SpotLight3D).light_energy = 5.0 if _dark else 1.6


# ------------------------------------------------------------------ demo reel (--reel)
# [seconds, {action: value}] ; actions: seek, speed, cam, layers, caption, cinematic, play
const REEL := [
	[0.0, {"seek": 30, "speed": 90, "cam": "overview", "layers": "beacons,cables,fill,labels", "cinematic": true,
		"caption": "A swarm of small robots mines a hidden rare-earth vein · replayed from the Python simulation"}],
	[6.5, {"seek": 2653, "speed": 0.4, "cam": "follow:1", "cinematic": false,
		"caption": "A tethered digger cuts the face: sparks, dust, rock breaking off (cosmetic physics)"}],
	[13.5, {"seek": 2661.7, "speed": 0.25, "cam": "follow:3",
		"caption": "A battery hauler pulls up to the muck pile and loads the broken rock for the portal"}],
	[19.0, {"seek": 2700, "speed": 75, "cam": "overview", "layers": "beacons,cables,fill,links",
		"caption": "Beacons dropped in the drifts: amber glow = pheromone trail to ore · cyan = radio mesh to the portal"}],
	[26.0, {"seek": 1200, "speed": 600, "layers": "map,cables,fill",
		"caption": "What the swarm believes: a shared grade map fused from noisy sensor readings"}],
	[32.0, {"layers": "fog,cables,fill", "caption": "Uncertainty fog lifts as scouts probe and diggers cut"}],
	[37.0, {"seek": 6000, "speed": 120, "layers": "veins,xray,holes",
		"caption": "The truth it was hunting: the real vein (x-ray), with scout probe holes (gold = hit ore)"}],
	[43.0, {"seek": 9300, "speed": 240, "layers": "beacons,cables,fill,labels", "cinematic": true,
		"caption": "One week: the swarm found most of the vein · illustrative model, not fitted to a real mine"}],
	[49.0, {"end": true}],
]
# --reel=story: no GPS, no network, nobody in charge (played on the lidar run)
const STORY := [
	[0.0, {"seek": 20, "speed": 75, "cam": "overview", "layers": "beacons,cables,fill,labels,lidar", "cinematic": true,
		"caption": "Eight robots, a hidden rare-earth vein. No GPS, no network, nobody controlling them"}],
	[8.0, {"seek": 1143, "speed": 0.8, "cam": "follow:4", "dist": 3.6, "cinematic": false,
		"caption": "This scout drills where its map is least sure: what it would learn, minus the trip"}],
	[16.0, {"seek": 3860, "speed": 0.8, "cam": "follow:2", "dist": 4.6,
		"caption": "This digger scores every face it knows. Gold is its choice, white came close"}],
	[24.0, {"seek": 3896, "speed": 0.6, "cam": "follow:1",
		"caption": "Out of radio range, it works alone. Lidar on the tunnel walls corrects its drifting wheels (Kalman filter)"}],
	[32.0, {"seek": 3879.6, "speed": 0.35, "cam": "follow:2", "dist": 3.0, "mind": false, "caption": "The last slab lets go. The pace comes from rock strength; the falling pieces are for show"}],
	[40.0, {"seek": 600, "speed": 600, "cam": "overview", "layers": "map,cables,fill",
		"caption": "Noisy readings become an ore map (a Gaussian process). This is the portal's copy; each scout and digger carries its own"}],
	[48.0, {"seek": 5400, "speed": 300, "layers": "veins,xray,holes",
		"caption": "The truth they never see: the real vein, and the probe holes that found it"}],
	[55.0, {"seek": 9000, "speed": 120, "layers": "beacons,cables,fill,labels", "cinematic": true,
		"caption": "One week: 86% of this slice's ore mined. A simulation with illustrative numbers, not a real mine"}],
	[62.0, {"end": true}],
]
# --reel=colony: 32 robots on a mine four times the size
const COLONY := [
	[0.0, {"seek": 1, "speed": 330, "cam": "overview", "layers": "beacons,cables,fill", "cinematic": true,
		"caption": "32 robots start from one entrance. No GPS, no network, nobody in charge"}],
	[13.0, {"seek": 3838, "speed": 0.45, "cam": "follow:18", "dist": 7.0, "cinematic": false, "mind": false,
		"caption": "Haulers meet in a tunnel one robot wide. Nobody directs the traffic: they wait, turn back or squeeze past"}],
	[21.0, {"seek": 60, "speed": 560, "cam": "overview", "layers": "map,cables,fill",
		"caption": "Each scout and digger carries its own map of the ore. This is the copy at the entrance"}],
	[29.0, {"seek": 3900, "speed": 60, "layers": "veins,xray,holes", "cinematic": true,
		"caption": "The real veins, which they never see. Three days in. A simulation with illustrative numbers"}],
	[36.0, {"end": true}],
]
var reel_t := -1.0
var show_mind := true
var _reel_i := 0


func _run_reel(delta: float) -> void:
	var reel: Array = {"story": STORY, "colony": COLONY}.get(args.reel, REEL)
	reel_t += delta
	while _reel_i < reel.size() and reel_t >= float(reel[_reel_i][0]):
		var act: Dictionary = reel[_reel_i][1]
		_reel_i += 1
		if act.has("end"):
			get_tree().quit()
			return
		if act.has("seek"):
			_seek(float(act.seek))
		if act.has("speed"):
			speed = float(act.speed)
		if act.has("layers"):
			for k in layers:
				layers[k] = false
			for item in str(act.layers).split(","):
				layers[item] = true
			for k in layers:
				hud.show_layer(k, layers[k])
		if act.has("cinematic"):
			rig.cinematic = act.cinematic
		if act.has("cam"):
			var c: String = act.cam
			if c == "overview":
				_follow(-1)
			elif c.begins_with("follow:"):
				follow_i = int(c.substr(7))
				rig.follow_node(robots.views[follow_i].root)
		if act.has("dist"):
			rig.dist = act.dist
		show_mind = act.get("mind", true)
		if act.has("caption"):
			hud.caption(act.caption)
	playing = true


var _smoke := -1


func _run_smoke() -> void:
	## --smoke: exercise every control once per step (seek, speed, layers, follow) and quit.
	_smoke += 1
	var step := _smoke / 20
	if _smoke % 20 != 0:
		return
	var names: Array = layers.keys()
	match step % 6:
		0: _seek(randf_range(1, rp.ticks))
		1: _step_speed(1 if randf() < 0.5 else -1)
		2: _set_layer(names[step % names.size()], not layers[names[step % names.size()]])
		3: _follow(step % robots.views.size())
		4: _follow(-1)
		5: _seek(clock_t - randf_range(0, 600))
	if step > 150:
		print("smoke done: t=%d chunks=%d" % [int(clock_t), effects.chunks.size()])
		get_tree().quit()


func _process(delta: float) -> void:
	if args.has("smoke"):
		_run_smoke()
	if reel_t >= 0.0:
		_run_reel(delta)
	if shot_frames >= 0:
		var step := 1.0 / 30.0
		if playing:
			clock_t = minf(clock_t + speed * step, float(rp.ticks))
		_tick(step)
		rig.snap()
		shot_frames -= 1
		if shot_frames == 0:
			var img := get_viewport().get_texture().get_image()
			img.save_png(args.shot)
			print("shot saved: ", args.shot)
			get_tree().quit()
		return
	if playing:
		clock_t = minf(clock_t + speed * delta, float(rp.ticks))
		if clock_t >= rp.ticks:
			playing = false
	_tick(delta)
	if args.has("fps"):
		_fps_t += delta
		if _fps_t > 2.0:
			_fps_t = 0.0
			print("fps %d  t=%d  chunks=%d" % [Engine.get_frames_per_second(), int(clock_t), effects.chunks.size()])
		if args.has("quit_after") and Time.get_ticks_msec() / 1000.0 > float(args.quit_after):
			get_tree().quit()


func _tick(delta: float) -> void:
	var prev_applied := world.applied_t
	_apply(int(clock_t))
	world.update_cuts(clock_t)
	robots.update(clock_t, speed, delta)
	world.update_bays(rp.robots_at(int(clock_t) + 1), rp.activities)
	effects.update(clock_t, prev_applied, speed, delta)
	overlays.update(clock_t, layers)
	mind.update(clock_t, follow_i if show_mind and (hud.visible or args.has("mind")) else -1, layers.lidar)
	audio.update(clock_t, speed, delta, rig.cam)
	hud.update(clock_t, speed, playing, robots, follow_i)
