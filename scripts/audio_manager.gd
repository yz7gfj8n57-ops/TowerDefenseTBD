class_name AudioManager
extends Node

const AUDIO_PATHS: Dictionary = {
	"shoot": "res://assets/audio/shoot.wav",
	"hit": "res://assets/audio/hit.wav",
	"enemy_die": "res://assets/audio/enemy_die.wav",
	"place_tower": "res://assets/audio/place_tower.wav",
	"wave_start": "res://assets/audio/wave_start.wav",
}

const SAMPLE_RATE: int = 22050
const POOL_SIZE: int = 6

@export var sfx_volume_db: float = -8.0
@export var muted: bool = false

var _players: Array[AudioStreamPlayer] = []
var _next_player_idx: int = 0
var _streams: Dictionary = {}

static func get_from_tree(tree: SceneTree) -> AudioManager:
	if tree == null:
		return null
	var node: Node = tree.get_first_node_in_group("audio_manager")
	return node as AudioManager

func _ready() -> void:
	add_to_group("audio_manager")
	_init_player_pool()
	_load_or_generate_streams()

func play_shoot() -> void:
	_play_sfx("shoot", 0.96, 1.06)

func play_hit() -> void:
	_play_sfx("hit", 0.95, 1.08)

func play_enemy_die() -> void:
	_play_sfx("enemy_die", 0.92, 1.05)

func play_place_tower() -> void:
	_play_sfx("place_tower", 1.0, 1.0)

func play_wave_start() -> void:
	_play_sfx("wave_start", 1.0, 1.0)

func has_stream(sfx_name: String) -> bool:
	return _streams.has(sfx_name) and _streams[sfx_name] != null

func _init_player_pool() -> void:
	if not _players.is_empty():
		return
	for i: int in range(POOL_SIZE):
		var player: AudioStreamPlayer = AudioStreamPlayer.new()
		player.name = "SfxPlayer_%d" % i
		player.volume_db = sfx_volume_db
		add_child(player)
		_players.append(player)

func _load_or_generate_streams() -> void:
	_streams["shoot"] = _load_or_fallback("shoot", 620.0, 260.0, 0.065, 0.25)
	_streams["hit"] = _load_or_fallback("hit", 300.0, 140.0, 0.045, 0.22)
	_streams["enemy_die"] = _load_or_fallback("enemy_die", 420.0, 110.0, 0.13, 0.28)
	_streams["place_tower"] = _load_or_fallback("place_tower", 330.0, 520.0, 0.095, 0.26)
	_streams["wave_start"] = _load_or_fallback("wave_start", 350.0, 560.0, 0.18, 0.28)

func _load_or_fallback(
	sfx_name: String,
	start_freq: float,
	end_freq: float,
	duration: float,
	amplitude: float
) -> AudioStream:
	var asset_path: String = AUDIO_PATHS.get(sfx_name, "")
	if asset_path != "" and ResourceLoader.exists(asset_path):
		var loaded: AudioStream = load(asset_path) as AudioStream
		if loaded != null:
			return loaded
	return _generate_tone_wav(start_freq, end_freq, duration, amplitude)

func _play_sfx(sfx_name: String, min_pitch: float, max_pitch: float) -> void:
	if muted or _players.is_empty():
		return
	var stream: AudioStream = _streams.get(sfx_name, null) as AudioStream
	if stream == null:
		return

	var player: AudioStreamPlayer = _players[_next_player_idx]
	_next_player_idx = (_next_player_idx + 1) % _players.size()
	player.stream = stream
	player.volume_db = sfx_volume_db
	player.pitch_scale = randf_range(min_pitch, max_pitch)
	player.play()

func _generate_tone_wav(
	start_freq: float,
	end_freq: float,
	duration: float,
	amplitude: float
) -> AudioStreamWAV:
	var sample_count: int = maxi(1, int(roundf(float(SAMPLE_RATE) * duration)))
	var data: PackedByteArray = PackedByteArray()
	data.resize(sample_count * 2)

	var phase: float = 0.0
	for i: int in range(sample_count):
		var t: float = float(i) / float(sample_count)
		var freq: float = lerpf(start_freq, end_freq, t)
		phase += TAU * freq / float(SAMPLE_RATE)

		# Smooth attack + exponential-like decay envelope for crisp retro sound
		var attack: float = minf(1.0, t * 18.0)
		var decay: float = (1.0 - t) * (1.0 - t)
		var envelope: float = attack * decay

		# Soft retro square/sine blend
		var sine_val: float = sin(phase)
		var square_val: float = 1.0 if sine_val >= 0.0 else -1.0
		var sample_f: float = (sine_val * 0.65 + square_val * 0.35) * amplitude * envelope
		var sample_i: int = clampi(int(roundf(sample_f * 32767.0)), -32768, 32767)

		var byte_idx: int = i * 2
		data[byte_idx] = sample_i & 0xFF
		data[byte_idx + 1] = (sample_i >> 8) & 0xFF

	var wav: AudioStreamWAV = AudioStreamWAV.new()
	wav.format = AudioStreamWAV.FORMAT_16_BITS
	wav.mix_rate = SAMPLE_RATE
	wav.stereo = false
	wav.data = data
	return wav
