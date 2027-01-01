class_name CameraRig
extends Node3D
## Orbit camera for the diorama, plus a chase camera that follows one robot through the drifts.
## Right-drag: orbit · middle-drag or Shift+right-drag: pan · wheel: zoom.

var cam: Camera3D
var yaw := deg_to_rad(-24.0)
var pitch := deg_to_rad(-48.0)
var dist := 27.0
var target := Vector3.ZERO
var home_target := Vector3.ZERO
var home_dist := 34.0
var follow: Node3D = null
var _drag := 0          # 0 none, 1 orbit, 2 pan
var _cur_target := Vector3.ZERO
var _cur_dist := 27.0
var _cur_yaw := 0.0
var _cur_pitch := 0.0
var cinematic := false  # slow automatic orbit (for the demo reel)


func _ready() -> void:
	cam = Camera3D.new()
	cam.fov = 38.0
	cam.near = 0.03
	cam.far = 300.0
	add_child(cam)
	_cur_target = target
	_cur_dist = dist
	_cur_yaw = yaw
	_cur_pitch = pitch


func set_home(p: Vector3, d: float) -> void:
	home_target = p
	target = p
	home_dist = d
	dist = d
	_cur_target = p
	_cur_dist = d


func overview() -> void:
	follow = null
	target = home_target
	dist = home_dist
	yaw = deg_to_rad(-24.0)
	pitch = deg_to_rad(-48.0)


func follow_node(n: Node3D) -> void:
	follow = n
	dist = 4.6
	pitch = deg_to_rad(-58.0)


func _unhandled_input(ev: InputEvent) -> void:
	if ev is InputEventMouseButton:
		var mb := ev as InputEventMouseButton
		if mb.button_index == MOUSE_BUTTON_WHEEL_UP and mb.pressed:
			dist = maxf(dist * 0.9, 0.8)
		elif mb.button_index == MOUSE_BUTTON_WHEEL_DOWN and mb.pressed:
			dist = minf(dist * 1.1, maxf(80.0, 2.2 * home_dist))
		elif mb.button_index == MOUSE_BUTTON_RIGHT:
			_drag = (2 if mb.shift_pressed else 1) if mb.pressed else 0
		elif mb.button_index == MOUSE_BUTTON_MIDDLE:
			_drag = 2 if mb.pressed else 0
	elif ev is InputEventMouseMotion and _drag != 0:
		var mm := ev as InputEventMouseMotion
		if _drag == 1:
			yaw -= mm.relative.x * 0.006
			pitch = clampf(pitch - mm.relative.y * 0.005, deg_to_rad(-88.0), deg_to_rad(-6.0))
		else:
			if follow != null:
				follow = null
			var right := cam.global_transform.basis.x
			var fwd := Vector3(-sin(yaw), 0, -cos(yaw))
			target -= right * mm.relative.x * dist * 0.0016
			target += fwd * mm.relative.y * dist * 0.0016


func _process(delta: float) -> void:
	if cinematic and follow == null:
		yaw += delta * 0.05
	if follow != null and is_instance_valid(follow):
		target = follow.global_position + Vector3(0, 0.2, 0)
		# chase from behind the robot's heading, gently
		var fwd := -follow.global_transform.basis.z
		var want_yaw := atan2(-fwd.x, -fwd.z) + PI
		yaw = lerp_angle(yaw, want_yaw, 1.0 - exp(-delta * 0.8))
	var k := 1.0 - exp(-delta * 6.0)
	_cur_target = _cur_target.lerp(target, k)
	_cur_dist = lerpf(_cur_dist, dist, k)
	_cur_yaw = lerp_angle(_cur_yaw, yaw, k)
	_cur_pitch = lerpf(_cur_pitch, pitch, k)
	var b := Basis(Vector3.UP, _cur_yaw) * Basis(Vector3.RIGHT, _cur_pitch)
	cam.global_position = _cur_target + b * Vector3(0, 0, _cur_dist)
	cam.look_at(_cur_target, Vector3.UP)


func snap() -> void:
	## Jump straight to the target view (no smoothing): used for screenshots.
	_cur_target = target
	_cur_dist = dist
	_cur_yaw = yaw
	_cur_pitch = pitch
	_process(0.0)
