@tool
class_name DecoProp
extends Node2D

enum PropType {
	GAS_LANTERN = 0,
	RUSTED_GEAR = 1,
	STEAM_VALVE = 2,
	CRATE_STACK = 3,
	MOSS_BUSH = 4,
	PRESSURE_TANK = 5,
}

const DEKO_PROPS_TEXTURE_PATH: String = "res://assets/sprites/deko-props.png"

# Exact padded Atlas-Regions (Rect2), foot offsets (in texture px), base scales, and lantern light heights
const PROP_CONFIGS: Dictionary = {
	PropType.GAS_LANTERN: {
		"region": Rect2(94.0, 408.0, 216.0, 684.0),
		"offset": Vector2(0.0, -330.0),
		"scale": 0.15,
		"shadow_squash": 0.38,
		"shadow_skew": 0.52,
		"light_y": -88.0,
	},
	PropType.RUSTED_GEAR: {
		"region": Rect2(344.0, 616.0, 568.0, 472.0),
		"offset": Vector2(0.0, -206.0),
		"scale": 0.14,
		"shadow_squash": 0.36,
		"shadow_skew": 0.50,
	},
	PropType.STEAM_VALVE: {
		"region": Rect2(930.0, 640.0, 388.0, 456.0),
		"offset": Vector2(0.0, -214.0),
		"scale": 0.14,
		"shadow_squash": 0.38,
		"shadow_skew": 0.50,
	},
	PropType.CRATE_STACK: {
		"region": Rect2(1366.0, 688.0, 404.0, 400.0),
		"offset": Vector2(0.0, -180.0),
		"scale": 0.145,
		"shadow_squash": 0.38,
		"shadow_skew": 0.50,
	},
	PropType.MOSS_BUSH: {
		"region": Rect2(1832.0, 778.0, 416.0, 310.0),
		"offset": Vector2(0.0, -135.0),
		"scale": 0.145,
		"shadow_squash": 0.36,
		"shadow_skew": 0.48,
	},
	PropType.PRESSURE_TANK: {
		"region": Rect2(2300.0, 634.0, 290.0, 458.0),
		"offset": Vector2(0.0, -218.0),
		"scale": 0.14,
		"shadow_squash": 0.38,
		"shadow_skew": 0.50,
	},
}

@export var prop_type: PropType = PropType.GAS_LANTERN:
	set(value):
		prop_type = value
		_apply_prop_type()

@export var prop_scale_multiplier: float = 1.0:
	set(value):
		prop_scale_multiplier = maxf(0.25, value)
		_apply_prop_type()

@export var flip_prop_h: bool = false:
	set(value):
		flip_prop_h = value
		_apply_prop_type()

@onready var shadow_sprite: Sprite2D = get_node_or_null("ShadowSprite") as Sprite2D
@onready var main_sprite: Sprite2D = get_node_or_null("MainSprite") as Sprite2D
@onready var lantern_light: PointLight2D = get_node_or_null("LanternLight") as PointLight2D

func _ready() -> void:
	_apply_prop_type()

func _apply_prop_type() -> void:
	if not is_node_ready():
		return

	var cfg: Dictionary = PROP_CONFIGS.get(prop_type, PROP_CONFIGS[PropType.GAS_LANTERN])
	var region: Rect2 = cfg["region"] as Rect2
	var foot_offset: Vector2 = cfg["offset"] as Vector2
	var base_scale: float = float(cfg["scale"]) * prop_scale_multiplier
	var shadow_squash: float = float(cfg["shadow_squash"])
	var shadow_skew: float = float(cfg["shadow_skew"])

	var tex: Texture2D = null
	if main_sprite != null and main_sprite.texture != null:
		tex = main_sprite.texture
	elif ResourceLoader.exists(DEKO_PROPS_TEXTURE_PATH):
		tex = load(DEKO_PROPS_TEXTURE_PATH) as Texture2D

	if main_sprite != null:
		if tex != null:
			main_sprite.texture = tex
		main_sprite.region_enabled = true
		main_sprite.region_rect = region
		main_sprite.offset = foot_offset
		main_sprite.scale = Vector2(base_scale, base_scale)
		main_sprite.flip_h = flip_prop_h

	if shadow_sprite != null:
		if tex != null:
			shadow_sprite.texture = tex
		shadow_sprite.region_enabled = true
		shadow_sprite.region_rect = region
		shadow_sprite.offset = foot_offset
		shadow_sprite.scale = Vector2(base_scale, base_scale * shadow_squash)
		shadow_sprite.skew = shadow_skew
		shadow_sprite.flip_h = flip_prop_h

	if lantern_light != null:
		var is_lantern: bool = prop_type == PropType.GAS_LANTERN
		lantern_light.visible = is_lantern
		if is_lantern:
			var light_y: float = float(cfg.get("light_y", -88.0)) * prop_scale_multiplier
			lantern_light.position = Vector2(0.0, light_y)
