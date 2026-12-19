class_name AudioRig
extends Node
## Sound: music loop, mine room tone, cutter/drill loops on the machines (3D), rock breaks,
## chunk clacks, loading and dumping, leach-column bubbles. All synthesized by tools/make_audio.py.

const DIR := "res://assets/audio/"

var robots: RobotViews
var effects: Effects
var music: AudioStreamPlayer
var room: AudioStreamPlayer
var tool_players := {}            # robot index -> AudioStreamPlayer3D
var pool: Array = []              # one-shot 3D players
var _pool_i := 0
var ui: AudioStreamPlayer
var clacks: Array = []
var s_break: AudioStream
var s_load: AudioStream
var s_dump: AudioStream
var bubbles: AudioStreamPlayer3D
var muted := false
var music_on := true
var _budget := 0.0                # limits one-shots per second at high playback speed
var _speed := 30.0


func _loop(name: String) -> AudioStream:
	var s = load(DIR + name)
	if s is AudioStreamWAV:
		var w := s as AudioStreamWAV
		w.loop_mode = AudioStreamWAV.LOOP_FORWARD
		w.loop_begin = 0
		w.loop_end = int(w.get_length() * w.mix_rate)
	return s


func build(_rp: Replay, r: RobotViews, fx: Effects, start_muted: bool) -> void:
	robots = r
	effects = fx
	if not ResourceLoader.exists(DIR + "music_loop.wav"):
		muted = true
		return
	music = AudioStreamPlayer.new()
	music.stream = _loop("music_loop.wav")
	music.volume_db = -11.0
	add_child(music)
	room = AudioStreamPlayer.new()
	room.stream = _loop("room_loop.wav")
	room.volume_db = -16.0
	add_child(room)
	ui = AudioStreamPlayer.new()
	ui.stream = load(DIR + "click.wav")
	ui.volume_db = -14.0
	add_child(ui)
	for k in 4:
		clacks.append(load(DIR + "clack_%d.wav" % k))
	s_break = load(DIR + "break.wav")
	s_load = load(DIR + "load.wav")
	s_dump = load(DIR + "dump.wav")
	var cutter := _loop("cutter_loop.wav")
	var drill := _loop("drill_loop.wav")
	for i in robots.views.size():
		var v: Dictionary = robots.views[i]
		if v.role == "digger" or v.role == "scout":
			var p := AudioStreamPlayer3D.new()
			p.stream = cutter if v.role == "digger" else drill
			p.unit_size = 6.0 if v.role == "digger" else 4.0
			p.max_db = 0.0
			p.volume_db = -80.0
			p.attenuation_model = AudioStreamPlayer3D.ATTENUATION_INVERSE_DISTANCE
			(v.root as Node3D).add_child(p)
			tool_players[i] = p
	for k in 12:
		var p := AudioStreamPlayer3D.new()
		p.unit_size = 7.0
		p.max_polyphony = 1
		add_child(p)
		pool.append(p)
	bubbles = AudioStreamPlayer3D.new()
	bubbles.stream = _loop("bubbles_loop.wav")
	bubbles.unit_size = 4.0
	bubbles.volume_db = -8.0
	bubbles.position = effects.column_liquid.position
	add_child(bubbles)
	effects.rock_broken.connect(func(pos, _ore): _shot(s_break, pos, -2.0, randf_range(0.9, 1.1), 0.35))
	effects.chunk_hit.connect(func(pos, k): _shot(clacks[randi() % clacks.size()], pos, lerpf(-22.0, -6.0, k), randf_range(0.85, 1.25), 0.06))
	effects.loaded.connect(func(pos): _shot(s_load, pos, -4.0, randf_range(0.9, 1.1), 0.2))
	effects.dumped.connect(func(pos): _shot(s_dump, pos, -2.0, 1.0, 0.3))
	muted = start_muted
	if not muted:
		_start()


func _start() -> void:
	if music_on:
		music.play()
	room.play()
	bubbles.play()
	for i in tool_players:
		tool_players[i].play()


func _stop() -> void:
	music.stop()
	room.stop()
	bubbles.stop()
	for i in tool_players:
		tool_players[i].stop()


func _shot(stream: AudioStream, pos: Vector3, db: float, pitch: float, cost: float) -> void:
	if muted or stream == null or _budget < cost:
		return
	_budget -= cost
	var p: AudioStreamPlayer3D = pool[_pool_i]
	_pool_i = (_pool_i + 1) % pool.size()
	p.stream = stream
	p.global_position = pos
	p.volume_db = db
	p.pitch_scale = pitch
	p.play()


func click() -> void:
	if not muted and ui:
		ui.play()


func toggle_music() -> void:
	music_on = not music_on
	if muted or music == null:
		return
	if music_on:
		music.play()
	else:
		music.stop()


func toggle_all() -> void:
	if music == null:
		return
	muted = not muted
	if muted:
		_stop()
	else:
		_start()


func update(_t: float, speed: float, delta: float, _cam: Camera3D) -> void:
	_speed = speed
	_budget = minf(_budget + delta * 2.5, 1.2)
	if muted:
		return
	for i in tool_players:
		var v: Dictionary = robots.views[i]
		var working: bool = v.get("act", "") in ["dig", "probe"] and (v.root as Node3D).visible and speed <= 240.0
		var p: AudioStreamPlayer3D = tool_players[i]
		var want := (-6.0 if v.role == "digger" else -12.0) if working else -80.0
		p.volume_db = lerpf(p.volume_db, want, 1.0 - exp(-delta * 8.0))
