class_name Showroom
extends Node3D
## "Meet the fleet": the three robot models side by side on a lit pad, away from the mine.
## Used for stills (--showroom with --cam=orbit:yaw,pitch,dist,99.5,19.5).

const SPOT := Vector3(50.0, 0.0, 10.0)
const ROLES := [
	["scout", "SCOUT", "probe drill + gamma sensor", "probe"],
	["digger", "DIGGER", "tethered cutter", "dig"],
	["hauler", "HAULER", "battery ore carrier, 0.1 t", "haul"],
]


func build(font: Font) -> void:
	position = SPOT
	var steel := StandardMaterial3D.new()
	steel.albedo_color = Color(0.07, 0.072, 0.08)
	steel.metallic = 0.7
	steel.roughness = 0.6
	var pad := MeshInstance3D.new()
	var pm := CylinderMesh.new()
	pm.top_radius = 1.25
	pm.bottom_radius = 1.3
	pm.height = 0.06
	pm.radial_segments = 64
	pm.material = steel
	pad.mesh = pm
	pad.position = Vector3(0, -0.03, 0)
	add_child(pad)
	var ring := MeshInstance3D.new()
	var tm := TorusMesh.new()
	tm.inner_radius = 1.24
	tm.outer_radius = 1.265
	tm.rings = 96
	var amber := StandardMaterial3D.new()
	amber.albedo_color = Color(0.98, 0.70, 0.10)
	amber.emission_enabled = true
	amber.emission = Color(0.98, 0.62, 0.08)
	amber.emission_energy_multiplier = 1.2
	tm.material = amber
	ring.mesh = tm
	ring.position = Vector3(0, 0.0, 0)
	add_child(ring)
	for k in ROLES.size():
		var spec: Array = ROLES[k]
		var x := (k - 1) * 0.58
		var inst: Node3D = load("res://assets/models/%s.glb" % spec[0]).instantiate()
		RobotViews.dress(inst)
		inst.position = Vector3(x, 0.0, 0.0)
		inst.rotation.y = deg_to_rad(-25.0)
		add_child(inst)
		var col: Color = RobotViews.ACT_COLORS.get(spec[3], Color.WHITE)
		var lamp := StandardMaterial3D.new()
		lamp.albedo_color = col
		lamp.emission_enabled = true
		lamp.emission = col
		lamp.emission_energy_multiplier = 1.6
		for n in inst.find_children("status*", "MeshInstance3D", true, false):
			(n as MeshInstance3D).material_override = lamp
		var ld := inst.find_child("load", true, false)
		if ld:
			var lm := StandardMaterial3D.new()
			lm.albedo_color = Color(0.45, 0.355, 0.21)
			lm.roughness = 0.9
			(ld as MeshInstance3D).material_override = lm
		var title := Label3D.new()
		title.text = spec[1]
		title.font = font
		title.font_size = 56
		title.pixel_size = 0.0008
		title.outline_size = 10
		title.modulate = Color(0.98, 0.70, 0.10)
		title.billboard = BaseMaterial3D.BILLBOARD_ENABLED
		title.position = Vector3(x, 0.075, -0.5)
		add_child(title)
		var sub := Label3D.new()
		sub.text = spec[2]
		sub.font = font
		sub.font_size = 36
		sub.pixel_size = 0.0008
		sub.outline_size = 8
		sub.modulate = Color(0.82, 0.84, 0.86)
		sub.billboard = BaseMaterial3D.BILLBOARD_ENABLED
		sub.position = Vector3(x, 0.035, -0.5)
		add_child(sub)
	# studio lighting: warm key, cool rim, soft fill
	var key := SpotLight3D.new()
	key.position = Vector3(-1.2, 1.6, 1.6)
	key.look_at_from_position(key.position, Vector3(0, 0.15, 0))
	key.spot_range = 5.0
	key.spot_angle = 40.0
	key.light_energy = 4.0
	key.light_color = Color(1.0, 0.94, 0.86)
	key.shadow_enabled = true
	add_child(key)
	var rim := SpotLight3D.new()
	rim.position = Vector3(1.4, 1.2, -1.6)
	rim.look_at_from_position(rim.position, Vector3(0, 0.2, 0))
	rim.spot_range = 5.0
	rim.spot_angle = 45.0
	rim.light_energy = 2.5
	rim.light_color = Color(0.6, 0.78, 1.0)
	add_child(rim)
	var fill := OmniLight3D.new()
	fill.position = Vector3(1.2, 0.8, 1.4)
	fill.omni_range = 4.0
	fill.light_energy = 0.6
	add_child(fill)
