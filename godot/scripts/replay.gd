class_name Replay
extends RefCounted
## Loads the replay exported by scripts/export_replay.py and answers "what was true at minute t?".
## The 3D view never simulates: Python is the single source of truth.

var w := 0
var h := 0
var cell := 0.5           # metres per grid cell
var drift_h := 0.7        # metres, drift height
var ticks := 0
var run_seed := 0
var cutoff := 0.3
var grade_max := 3.0
var std_max := 0.6

var grade := PackedFloat32Array()     # % TREO, row-major [r * w + c]
var ucs := PackedFloat32Array()       # MPa
var leach := PackedFloat32Array()     # 0..1
var ore := PackedByteArray()
var dug_tick := PackedInt32Array()    # -1 = never dug
var fill_tick := PackedInt32Array()   # -1 = never filled
var fill_type := PackedByteArray()    # 2 = waste rock, 3 = cemented paste
var initial := PackedByteArray()      # open at minute 0 (access drift + yard)
var yard := PackedByteArray()

var robots: Array = []                # [{id, role, tethered}]
var entrance := Vector2i.ZERO         # (col, row)
var dump := Vector2i.ZERO
var bays: Array[Vector2i] = []
var tick_data: Array = []             # per minute: {r: [[row, col, state, activity, batt, load%, grade*100, offmap]], d, m, b+, b-}
var pheromones: Array = []            # every 10 min: {t, b: [[row, col, strength]]}
var links: Array = []                 # every 30 min: {t, l: [[r0, c0, r1, c1]], cut: [[r, c]]}
var maps: Array = []                  # every 60 min: {t, mean, std} as base64 uint8 grids
var kpis: Array = []                  # every 60 min
var probe_holes: Array = []           # [tick, r0, c0, r1, c1]
var summary: Dictionary = {}
var states: Array = []
var activities: Array = []
var beacons: Array = []               # [{cell: Vector2i, t0, t1}] built from drop/bury events
var dig_events: Array = []            # [[t, row, col]] in time order
var cuts := {}                        # cell index -> [first minute of cutting, minute it broke, digger's cell]


func load_file(path: String) -> bool:
	var bytes := FileAccess.get_file_as_bytes(path)
	if bytes.is_empty():
		push_error("replay not found: " + path)
		return false
	var raw := bytes.decompress_dynamic(-1, FileAccess.COMPRESSION_GZIP)
	var d = JSON.parse_string(raw.get_string_from_utf8())
	if typeof(d) != TYPE_DICTIONARY:
		push_error("replay is not valid JSON: " + path)
		return false
	w = int(d.width)
	h = int(d.height)
	cell = float(d.cell_m)
	drift_h = float(d.drift_h_m)
	ticks = int(d.ticks)
	run_seed = int(d.seed)
	cutoff = float(d.cutoff)
	grade_max = float(d.grade_max)
	std_max = float(d.std_max)
	states = d.states
	activities = d.activities
	robots = d.robots
	summary = d.summary
	var n := w * h
	grade.resize(n); ucs.resize(n); leach.resize(n); ore.resize(n)
	dug_tick.resize(n); fill_tick.resize(n); fill_type.resize(n); initial.resize(n); yard.resize(n)
	for r in h:
		for c in w:
			var i := r * w + c
			grade[i] = float(d.grade[r][c])
			leach[i] = float(d.leach[r][c])
			ucs[i] = float(d.ucs[r][c]) if d.ucs != null else 120.0
			ore[i] = int(d.ore[r][c])
			dug_tick[i] = int(d.dug_tick[r][c])
			fill_tick[i] = int(d.fill_tick[r][c])
			fill_type[i] = int(d.fill_type[r][c])
	for rc in d.initial_tunnel:
		initial[int(rc[0]) * w + int(rc[1])] = 1
	for rc in d.portal.yard:
		yard[int(rc[0]) * w + int(rc[1])] = 1
		initial[int(rc[0]) * w + int(rc[1])] = 1
	entrance = Vector2i(int(d.portal.entrance[1]), int(d.portal.entrance[0]))
	dump = Vector2i(int(d.portal.dump[1]), int(d.portal.dump[0]))
	for b in d.portal.bays:
		bays.append(Vector2i(int(b[1]), int(b[0])))
	tick_data = d.ticks_data
	pheromones = d.pheromones
	links = d.links
	maps = d.maps
	kpis = d.kpis
	probe_holes = d.probe_holes
	_build_events()
	return true


func _build_events() -> void:
	var open := {}
	var dig := activities.find("dig")
	for t in tick_data.size():
		var e: Dictionary = tick_data[t]
		var tick := t + 1
		for row in e.r:
			if int(row[3]) == dig and row.size() > 9 and int(row[8]) >= 0:
				var i := idx(int(row[9]), int(row[8]))
				if not cuts.has(i) and dug_tick[i] >= tick:
					cuts[i] = [tick, dug_tick[i], Vector2i(int(row[1]), int(row[0]))]
		if e.has("d"):
			for rc in e.d:
				dig_events.append([tick, int(rc[0]), int(rc[1])])
		if e.has("b+"):
			for rc in e["b+"]:
				var k := Vector2i(int(rc[1]), int(rc[0]))
				open[k] = beacons.size()
				beacons.append({"cell": k, "t0": tick, "t1": 1 << 30})
		if e.has("b-"):
			for rc in e["b-"]:
				var k := Vector2i(int(rc[1]), int(rc[0]))
				if open.has(k):
					beacons[open[k]].t1 = tick
					open.erase(k)


func idx(c: int, r: int) -> int:
	return r * w + c


func is_open(i: int, t: int) -> bool:
	## Is cell i open tunnel (or yard) at minute t?
	if fill_tick[i] >= 0 and fill_tick[i] <= t:
		return false
	return initial[i] == 1 or (dug_tick[i] >= 0 and dug_tick[i] <= t)


func cut_frac(i: int, t: float) -> float:
	## How far through cell i the digger is at minute t: 0 untouched, 1 about to break.
	if not cuts.has(i):
		return 0.0
	var c: Array = cuts[i]
	return clampf((t - (c[0] - 1)) / float(c[1] - c[0] + 1), 0.0, 1.0)


func is_filled(i: int, t: int) -> bool:
	return fill_tick[i] >= 0 and fill_tick[i] <= t


func robots_at(t: int) -> Array:
	## Per-robot rows at minute t (t = 0 uses minute 1).
	return tick_data[clampi(t - 1, 0, tick_data.size() - 1)].r


func _latest(arr: Array, t: int) -> int:
	## Index of the last entry with entry.t <= t (binary search), or -1.
	var lo := 0
	var hi := arr.size() - 1
	var best := -1
	while lo <= hi:
		var mid := (lo + hi) >> 1
		if int(arr[mid].t) <= t:
			best = mid
			lo = mid + 1
		else:
			hi = mid - 1
	return best


func kpi_at(t: int) -> Dictionary:
	var i := _latest(kpis, t)
	return kpis[i] if i >= 0 else {}


func map_index(t: int) -> int:
	return maxi(_latest(maps, t), 0)


func decode_map(i: int, key: String) -> PackedByteArray:
	return Marshalls.base64_to_raw(maps[i][key])


func pheromones_at(t: int) -> Array:
	var i := _latest(pheromones, t)
	return pheromones[i].b if i >= 0 else []


func links_at(t: int) -> Dictionary:
	var i := _latest(links, t)
	return links[i] if i >= 0 else {"l": [], "cut": []}


func muck_at(t: int) -> Dictionary:
	## Muck piles at minute t: Vector2i(col,row) -> [tonnes, grade]. Rebuilt from the deltas.
	var piles := {}
	for k in mini(t, tick_data.size()):
		var e: Dictionary = tick_data[k]
		if e.has("m"):
			for m in e.m:
				var key := Vector2i(int(m[1]), int(m[0]))
				if float(m[2]) <= 0.0:
					piles.erase(key)
				else:
					piles[key] = [float(m[2]), float(m[3])]
	return piles
