class_name EnemyData
extends Resource

@export var name: String = "Clockwork Walker"
@export var speed: float = 140.0
@export var max_hp: int = 30
@export var reward: int = 15
@export var walk_fps: float = 8.0
@export var sprite_scale: Vector2 = Vector2(0.09, 0.09)
@export var foot_offset: Vector2 = Vector2(0.0, -408.0)
@export var walk_side_texture: Texture2D
@export var walk_front_texture: Texture2D
@export var walk_back_texture: Texture2D
