class_name DecoProp3D
extends Node3D

const PROP_SCENES: Dictionary = {
	DecoProp.PropType.GAS_LANTERN: "res://assets/models/props/prop_gas_lantern.glb",
	DecoProp.PropType.RUSTED_GEAR: "res://assets/models/props/prop_rusted_gear.glb",
	DecoProp.PropType.STEAM_VALVE: "res://assets/models/props/prop_steam_valve.glb",
	DecoProp.PropType.CRATE_STACK: "res://assets/models/props/prop_crate_stack.glb",
	DecoProp.PropType.MOSS_BUSH: "res://assets/models/props/prop_moss_bush.glb",
	DecoProp.PropType.PRESSURE_TANK: "res://assets/models/props/prop_pressure_tank.glb",
}

@export var prop_type: DecoProp.PropType = DecoProp.PropType.GAS_LANTERN
@export var prop_scale_multiplier: float = 1.0
@export var yaw_degrees: float = 0.0
@export var enable_steam_fx: bool = true

var _model_instance: Node3D = null
var _lantern_light: OmniLight3D = null
var _flicker_phase: float = 0.0

func setup(p_type: DecoProp.PropType, scale_mult: float = 1.0, p_yaw_degrees: float = 0.0) -> void:
	prop_type = p_type
	prop_scale_multiplier = maxf(0.25, scale_mult)
	yaw_degrees = p_yaw_degrees
	if is_node_ready():
		_rebuild_visuals()

func _ready() -> void:
	_flicker_phase = randf_range(0.0, TAU)
	_rebuild_visuals()

func _process(delta: float) -> void:
	if _lantern_light != null:
		_flicker_phase += delta * 5.2
		_lantern_light.light_energy = 1.35 + sin(_flicker_phase) * 0.12 + sin(_flicker_phase * 2.3) * 0.06

func _rebuild_visuals() -> void:
	for child: Node in get_children():
		child.queue_free()
	_model_instance = null
	_lantern_light = null

	var scene_path: String = PROP_SCENES.get(prop_type, PROP_SCENES[DecoProp.PropType.GAS_LANTERN])
	if ResourceLoader.exists(scene_path):
		var packed: PackedScene = load(scene_path) as PackedScene
		if packed != null:
			_model_instance = packed.instantiate() as Node3D
			if _model_instance != null:
				_model_instance.name = "Model"
				_model_instance.scale = Vector3.ONE * prop_scale_multiplier
				_model_instance.rotation_degrees = Vector3(0.0, yaw_degrees, 0.0)
				add_child(_model_instance)

	if prop_type == DecoProp.PropType.GAS_LANTERN:
		_lantern_light = OmniLight3D.new()
		_lantern_light.name = "LanternOmniLight"
		_lantern_light.position = Vector3(0.0, 1.00 * prop_scale_multiplier, 0.0)
		_lantern_light.light_color = Color(1.0, 0.74, 0.34, 1.0)
		_lantern_light.light_energy = 1.35
		_lantern_light.omni_range = 2.6
		_lantern_light.omni_attenuation = 1.5
		_lantern_light.shadow_enabled = false
		add_child(_lantern_light)
	elif enable_steam_fx and (prop_type == DecoProp.PropType.STEAM_VALVE or prop_type == DecoProp.PropType.PRESSURE_TANK):
		var vent: GPUParticles3D = Fx25D.create_steam_vent()
		var vent_y: float = (0.68 if prop_type == DecoProp.PropType.STEAM_VALVE else 0.78) * prop_scale_multiplier
		vent.position = Vector3(0.04 * prop_scale_multiplier, vent_y, 0.0)
		add_child(vent)
