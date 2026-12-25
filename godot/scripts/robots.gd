class_name RobotViews
extends Node3D
## The fleet: scouts (probe drill mast), tethered diggers (cutter drum) and battery haulers (bucket).
## Each robot moves along the drifts between the cells the replay records for consecutive minutes.

const ACT_COLORS := {
	"idle": Color("#898781"), "travel": Color("#3987e5"), "dig": Color("#d95926"), "probe": Color("#d95926"),
	"haul": Color("#199e70"), "charging": Color("#c98500"), "queue": Color("#d55181"), "blocked": Color("#f0413e"),
}
const YELLOW := Color("#fab219")
const ROLE_TAG := {"scout": "S", "digger": "D", "hauler": "H"}

var rp: Replay
var world: World
var views: Array = []      # one Dictionary per robot
var font: Font
var show_labels := true
var mono: SystemFont


func build(replay: Replay, w: World) -> void:
	rp = replay
	world = w
	mono = SystemFont.new()
	mono.font_names = PackedStringArray(["SF Mono", "Menlo", "Monaco", "Courier New"])
	for meta in rp.robots:
		var v := _make_robot(str(meta.role), int(meta.id))
		v["tethered"] = bool(meta.tethered)
		views.append(v)


# ------------------------------------------------------------------ models (primitive placeholders)
func _mat(col: Color, metal := 0.2, rough := 0.55, emit := 0.0) -> StandardMaterial3D:
	var m := StandardMaterial3D.new()
	m.albedo_color = col
	m.metallic = metal
	m.roughness = rough
	if emit > 0.0:
		m.emission_enabled = true
		m.emission = col
		m.emission_energy_multiplier = emit
	return m


func _box(parent: Node3D, size: Vector3, pos: Vector3, mat: Material) -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	var bm := BoxMesh.new()
	bm.size = size
	bm.material = mat
	mi.mesh = bm
	mi.position = pos
	parent.add_child(mi)
	return mi


func _cyl(parent: Node3D, r: float, length: float, pos: Vector3, rot: Vector3, mat: Material, segs := 16) -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	var cm := CylinderMesh.new()
	cm.top_radius = r
	cm.bottom_radius = r
	cm.height = length
	cm.radial_segments = segs
	cm.material = mat
	mi.mesh = cm
	mi.position = pos
	mi.rotation = rot
	parent.add_child(mi)
	return mi


func _make_robot(role: String, id: int) -> Dictionary:
	var root := Node3D.new()
	root.name = "%s_%d" % [role, id]
	add_child(root)
	var body := Node3D.new()      # model faces -Z
	root.add_child(body)
	var yellow := _mat(YELLOW, 0.3, 0.45)
	var dark := _mat(Color(0.06, 0.06, 0.065), 0.1, 0.8)
	var steel := _mat(Color(0.55, 0.56, 0.58), 0.85, 0.35)
	var v := {"root": root, "body": body, "role": role, "id": id, "heading": 0.0, "seg_t": -999,
		"pts": [], "lens": [], "total": 0.0, "last_pos": Vector3.ZERO}
	var light_y := 0.3
	var lamp_mat := _mat(Color.WHITE, 0.0, 0.3, 1.4)
	var has_strips := false
	var model_path := "res://assets/models/%s.glb" % role
	if ResourceLoader.exists(model_path):
		var inst: Node3D = load(model_path).instantiate()
		dress(inst)
		body.add_child(inst)
		v["drum"] = inst.find_child("drum", true, false)
		v["drill"] = inst.find_child("drill", true, false)
		v["bucket"] = inst.find_child("bucket", true, false)
		v["load"] = inst.find_child("load", true, false)
		for k in ["drum", "drill", "bucket", "load"]:
			if v[k] == null:
				v.erase(k)
		if v.has("load"):
			var lm := StandardMaterial3D.new()
			lm.roughness = 0.95
			(v.load as MeshInstance3D).material_override = lm
			v["load_mat"] = lm
		# status strips on the hull glow in the robot's state colour
		for n in inst.find_children("status*", "MeshInstance3D", true, false):
			(n as MeshInstance3D).material_override = lamp_mat
			has_strips = true
		light_y = {"scout": 0.39, "digger": 0.25, "hauler": 0.215}.get(role, 0.3)
		role = "_model"   # skip the primitive build below
	match role:
		"_model":
			pass
		"scout":
			_box(body, Vector3(0.26, 0.10, 0.34), Vector3(0, 0.11, 0), yellow)
			_box(body, Vector3(0.20, 0.03, 0.26), Vector3(0, 0.175, 0.02), dark)
			for sx in [-0.15, 0.15]:
				for sz in [-0.11, 0.11]:
					_cyl(body, 0.055, 0.04, Vector3(sx, 0.055, sz), Vector3(0, 0, PI / 2), dark)
			var mast := Node3D.new()
			mast.position = Vector3(0, 0.16, -0.12)
			body.add_child(mast)
			_box(mast, Vector3(0.04, 0.22, 0.04), Vector3(0, 0.11, 0), steel)
			var drill := _cyl(mast, 0.018, 0.22, Vector3(0, 0.06, -0.12), Vector3(PI / 2, 0, 0), steel, 8)
			v["drill"] = drill
			var eye := _box(body, Vector3(0.09, 0.05, 0.05), Vector3(0, 0.15, -0.17), _mat(Color(0.3, 0.7, 1.0), 0, 0.3, 2.5))
			v["eye"] = eye
			light_y = 0.42
		"digger":
			for sx in [-0.17, 0.17]:
				_box(body, Vector3(0.08, 0.1, 0.42), Vector3(sx, 0.05, 0), dark)
			_box(body, Vector3(0.28, 0.13, 0.38), Vector3(0, 0.15, 0.02), yellow)
			_box(body, Vector3(0.2, 0.05, 0.12), Vector3(0, 0.24, 0.1), dark)
			var arm := Node3D.new()
			arm.position = Vector3(0, 0.15, -0.2)
			body.add_child(arm)
			_box(arm, Vector3(0.08, 0.06, 0.16), Vector3(0, 0, -0.06), yellow)
			var drum := Node3D.new()
			drum.position = Vector3(0, 0.0, -0.16)
			arm.add_child(drum)
			_cyl(drum, 0.075, 0.30, Vector3.ZERO, Vector3(0, 0, PI / 2), steel, 12)
			for k in 8:
				var a := TAU * k / 8.0
				_box(drum, Vector3(0.28, 0.03, 0.03), Vector3(0, sin(a) * 0.08, cos(a) * 0.08), dark)
			v["drum"] = drum
			_cyl(body, 0.07, 0.16, Vector3(0, 0.27, 0.16), Vector3(0, 0, PI / 2), _mat(Color("#e8611a"), 0.1, 0.6))
			light_y = 0.36
		_:  # hauler
			_box(body, Vector3(0.28, 0.10, 0.40), Vector3(0, 0.11, 0), yellow)
			for sx in [-0.16, 0.16]:
				for sz in [-0.13, 0.13]:
					_cyl(body, 0.06, 0.045, Vector3(sx, 0.06, sz), Vector3(0, 0, PI / 2), dark)
			_box(body, Vector3(0.18, 0.08, 0.08), Vector3(0, 0.2, -0.15), dark)   # cab
			var bucket := Node3D.new()
			bucket.position = Vector3(0, 0.17, 0.05)
			body.add_child(bucket)
			_box(bucket, Vector3(0.26, 0.015, 0.26), Vector3(0, 0, 0), steel)
			_box(bucket, Vector3(0.26, 0.09, 0.015), Vector3(0, 0.045, 0.13), steel)
			_box(bucket, Vector3(0.26, 0.09, 0.015), Vector3(0, 0.045, -0.13), steel)
			_box(bucket, Vector3(0.015, 0.09, 0.26), Vector3(0.13, 0.045, 0), steel)
			_box(bucket, Vector3(0.015, 0.09, 0.26), Vector3(-0.13, 0.045, 0), steel)
			var ld := _box(bucket, Vector3(0.24, 0.08, 0.24), Vector3(0, 0.04, 0), _mat(Color(0.5, 0.48, 0.45), 0, 0.95))
			v["bucket"] = bucket
			v["load"] = ld
			v["load_mat"] = (ld.mesh as BoxMesh).material
			light_y = 0.33
	if v.role == "digger":
		# loose rock slides off the hull instead of falling through it
		var hull := AnimatableBody3D.new()
		hull.sync_to_physics = false
		var hs := CollisionShape3D.new()
		var hb := BoxShape3D.new()
		hb.size = Vector3(0.34, 0.24, 0.34)
		hs.shape = hb
		hs.position = Vector3(0, 0.13, 0.06)
		hull.add_child(hs)
		var ds := CollisionShape3D.new()        # and off the cutter head
		var db := BoxShape3D.new()
		db.size = Vector3(0.4, 0.22, 0.18)
		ds.shape = db
		ds.position = Vector3(0, 0.12, -0.28)
		hull.add_child(ds)
		root.add_child(hull)
	# state light on a short stalk
	if not has_strips:
		_box(body, Vector3(0.03, 0.03, 0.03), Vector3(0, light_y, 0.06), lamp_mat)
	v["lamp_mat"] = lamp_mat
	# a faint pool of status colour on the floor around the robot (kept above it so it doesn't paint the body)
	var glow := OmniLight3D.new()
	glow.position = Vector3(0, light_y + 0.45, 0.0)
	glow.omni_range = 1.1
	glow.omni_attenuation = 1.5
	glow.light_energy = 0.04
	body.add_child(glow)
	v["glow"] = glow
	# headlamp
	var head := SpotLight3D.new()
	head.position = Vector3(0, 0.2, -0.2)
	head.spot_range = 4.5
	head.spot_angle = 42.0
	head.spot_angle_attenuation = 1.2
	head.spot_attenuation = 1.3
	head.light_energy = 1.6
	head.light_volumetric_fog_energy = 2.5
	head.shadow_bias = 0.02
	head.light_color = Color(1.0, 0.95, 0.85)
	body.add_child(head)
	v["head"] = head
	# floating tag (labels layer)
	var tag := Label3D.new()
	tag.text = "%s%d" % [ROLE_TAG.get(role, "?"), id]
	tag.font = mono
	tag.font_size = 30
	tag.pixel_size = 0.00045
	tag.outline_size = 8
	tag.billboard = BaseMaterial3D.BILLBOARD_ENABLED
	tag.no_depth_test = true
	tag.fixed_size = true
	tag.position = Vector3(0, 0.55, 0)
	root.add_child(tag)
	v["tag"] = tag
	return v


# ------------------------------------------------------------------ motion
func _set_segment(v: Dictionary, a: Vector2i, b: Vector2i, detailed: bool) -> void:
	var cells: Array = world.path(a, b) if detailed and a != b else [a, b]
	var pts: Array = []
	for c in cells:
		pts.append(world.cell_pos(c.x, c.y))
	var lens: Array = [0.0]
	var total := 0.0
	for k in range(1, pts.size()):
		total += (pts[k] - pts[k - 1]).length()
		lens.append(total)
	v.pts = pts
	v.lens = lens
	v.total = total


func _along(v: Dictionary, f: float) -> Vector3:
	var pts: Array = v.pts
	if pts.size() == 1 or v.total <= 0.0:
		return pts[0]
	var d: float = clampf(f, 0.0, 1.0) * v.total
	var lens: Array = v.lens
	for k in range(1, pts.size()):
		if d <= lens[k]:
			var seg: float = lens[k] - lens[k - 1]
			return pts[k - 1].lerp(pts[k], (d - lens[k - 1]) / maxf(seg, 1e-6))
	return pts[-1]


func _update_lamps() -> void:
	## Only lamps near the camera cast shadows: each one costs a render of the rock around it.
	var cam := get_viewport().get_camera_3d()
	if cam == null:
		return
	for v in views:
		var near: float = cam.global_position.distance_to((v.root as Node3D).global_position)
		(v.head as SpotLight3D).shadow_enabled = near < 6.0


func update(t: float, speed: float, delta: float) -> void:
	_update_lamps()
	var t0 := int(floor(t))
	var f := t - float(t0)
	var rows0: Array = rp.robots_at(t0)
	var rows1: Array = rp.robots_at(t0 + 1)
	var detailed := speed <= 600.0
	for i in views.size():
		var v: Dictionary = views[i]
		var a: Array = rows0[i]
		var b: Array = rows1[i]
		var ca := Vector2i(int(a[1]), int(a[0]))
		var cb := Vector2i(int(b[1]), int(b[0]))
		if v.seg_t != t0:
			v.seg_t = t0
			_set_segment(v, ca, cb, detailed)
		var pos: Vector3 = _along(v, f)
		var off0 := int(a[7]) == 1
		var off1 := int(b[7]) == 1
		var root: Node3D = v.root
		root.visible = true
		if off0 and off1:
			pos = world.decline_point(1.0)
			root.visible = false
		elif not off0 and off1:
			pos = pos.lerp(world.decline_point(1.0), f)
			root.visible = f < 0.9
		elif off0 and not off1:
			pos = world.decline_point(1.0).lerp(pos, f)
			root.visible = f > 0.1
		# heading: face the way it moves; diggers and scouts at work face their rock
		var act: String = rp.activities[int(b[3])]
		var move: Vector3 = pos - v.last_pos
		move.y = 0.0
		var want: float = v.heading
		if act in ["dig", "probe"]:
			# the log says which face it is working on; older replay files only let us infer it from what is dug next
			var face := Vector2i(int(b[9]), int(b[8])) if b.size() > 9 else _work_face(cb, t0)
			v["face"] = face
			if face != Vector2i(-1, -1):
				var dv := world.cell_pos(face.x, face.y) - world.cell_pos(cb.x, cb.y)
				want = atan2(-dv.x, -dv.z)
		elif move.length() > 0.002:
			want = atan2(-move.x, -move.z)
		v.heading = lerp_angle(v.heading, want, 1.0 - exp(-delta * 10.0))
		# a digger pushes into the rock as it cuts, then settles back to its spot
		var push := 0.0
		if act == "dig" and v.get("face", Vector2i(-1, -1)).x >= 0:
			push = lerpf(-0.1, 0.12, rp.cut_frac(rp.idx(v.face.x, v.face.y), t))
		v["push"] = lerpf(v.get("push", 0.0), push, 1.0 - exp(-delta * 6.0))
		root.position = pos + Vector3(-sin(v.heading), 0, -cos(v.heading)) * float(v.push)
		root.rotation = Vector3(0, v.heading, 0)
		v.last_pos = pos
		# state colour on the lamp and glow
		var col: Color = ACT_COLORS.get(act, Color.WHITE)
		(v.lamp_mat as StandardMaterial3D).albedo_color = col
		(v.lamp_mat as StandardMaterial3D).emission = col
		(v.glow as OmniLight3D).light_color = col
		var tag: Label3D = v.tag
		tag.visible = show_labels and root.visible
		tag.modulate = col.lightened(0.25)
		tag.text = "%s%d %d%%" % [ROLE_TAG.get(v.role, "?"), v.id, int(b[4])] if v.role != "digger" else "%s%d" % [ROLE_TAG.get(v.role, "?"), v.id]
		# moving parts
		var working := act == "dig" or act == "probe"
		if v.has("drum"):
			(v.drum as Node3D).rotate_x(-delta * (25.0 if working else 0.0))
		if v.has("drill"):
			(v.drill as Node3D).rotate_object_local(Vector3(0, 0, 1), delta * (30.0 if working else 0.0))
		if v.has("load"):
			var pct := float(b[5]) / 100.0
			var ld: MeshInstance3D = v.load
			ld.visible = pct > 0.01
			ld.scale = Vector3(1, maxf(pct, 0.15), 1)
			var ore := float(b[6]) / 100.0 >= rp.cutoff
			var lm: StandardMaterial3D = v.load_mat
			lm.albedo_color = Color(0.45, 0.355, 0.21) if ore else Color(0.3, 0.3, 0.31)
		v["act"] = act
		v["cell"] = cb
		v["load_pct"] = float(b[5])
		v["cargo_ore"] = float(b[6]) / 100.0 >= rp.cutoff
		v["batt"] = int(b[4])


func _work_face(c: Vector2i, t: int) -> Vector2i:
	## The neighbouring rock cell this robot will break next (smallest dig time still ahead).
	var best := Vector2i(-1, -1)
	var best_t := 1 << 30
	for d in [Vector2i(1, 0), Vector2i(-1, 0), Vector2i(0, 1), Vector2i(0, -1)]:
		var n: Vector2i = c + d
		if n.x < 0 or n.y < 0 or n.x >= rp.w or n.y >= rp.h:
			continue
		var dt := rp.dug_tick[rp.idx(n.x, n.y)]
		if dt >= t and dt < best_t:
			best_t = dt
			best = n
	return best


func work_point(v: Dictionary) -> Vector3:
	## World position of the tool tip (where sparks and dust come from).
	var root: Node3D = v.root
	return root.global_position + root.global_transform.basis * Vector3(0, 0.15, -0.36)


static var _worn := {}       # material name -> ShaderMaterial, shared by all robots

# how each painted or bare part wears: [colour, metal, roughness, stripes, chips, dust]
const WEAR := {
	"hull_gunmetal": [Color(0.27, 0.285, 0.30), 0.45, 0.5, 0.0, 0.55, 0.65],
	"plate_blackened": [Color(0.12, 0.125, 0.135), 0.5, 0.5, 0.0, 0.5, 0.6],
	"paint_yellow": [Color(0.66, 0.46, 0.10), 0.1, 0.55, 0.0, 0.7, 0.6],
	"trim_hazard": [Color(0.66, 0.46, 0.10), 0.1, 0.55, 1.0, 0.7, 0.55],
	"hazard_decal": [Color(0.66, 0.46, 0.10), 0.1, 0.55, 1.0, 0.75, 0.6],
	"brass": [Color(0.36, 0.29, 0.16), 0.8, 0.45, 0.0, 0.3, 0.6],
	"rubber": [Color(0.11, 0.108, 0.105), 0.0, 0.85, 0.0, 0.0, 0.8],
	"steel": [Color(0.50, 0.51, 0.52), 0.85, 0.35, 0.0, 0.2, 0.45],
	"dark_steel": [Color(0.20, 0.205, 0.21), 0.8, 0.42, 0.0, 0.3, 0.55],
	"cable_orange": [Color(0.62, 0.26, 0.10), 0.0, 0.7, 0.0, 0.0, 0.55],
}


static func dress(model: Node) -> void:
	## Swap the clean model materials for worn ones; lamps, lenses and status strips keep their own.
	for mi in model.find_children("*", "MeshInstance3D", true, false):
		var m: Mesh = (mi as MeshInstance3D).mesh
		if m == null:
			continue
		for k in m.get_surface_count():
			var sm := m.surface_get_material(k)
			if sm == null:
				continue
			for name in WEAR:
				if sm.resource_name.begins_with(name):
					if not _worn.has(name):
						var w: Array = WEAR[name]
						var mat := ShaderMaterial.new()
						mat.shader = load("res://shaders/worn_metal.gdshader")
						var keys := ["tint", "metal", "rough", "stripes", "chips", "dust_amt"]
						for j in keys.size():
							mat.set_shader_parameter(keys[j], w[j])
						_worn[name] = mat
					(mi as MeshInstance3D).set_surface_override_material(k, _worn[name])
					break
