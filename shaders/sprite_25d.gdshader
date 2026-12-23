shader_type spatial;
render_mode depth_draw_opaque, cull_disabled, diffuse_lambert, specular_schlick_ggx;

uniform sampler2D albedo_texture : source_color, filter_linear_mipmap, repeat_disable;
uniform vec2 sheet_frames = vec2(1.0, 1.0);
uniform float tilt_toward_camera : hint_range(0.0, 1.0) = 0.28;
uniform float alpha_scissor : hint_range(0.05, 0.95) = 0.42;
uniform float z_layer_bias : hint_range(-0.1, 0.1) = 0.0;

uniform vec4 outline_color : source_color = vec4(0.07, 0.06, 0.06, 1.0);
uniform float outline_width_px : hint_range(0.0, 8.0) = 2.2;

uniform vec4 rim_color : source_color = vec4(1.0, 0.88, 0.64, 1.0);
uniform float rim_strength : hint_range(0.0, 2.0) = 0.42;
uniform float rim_offset_px : hint_range(0.5, 10.0) = 3.5;

uniform vec4 hit_flash_color : source_color = vec4(1.0, 0.96, 0.86, 1.0);
uniform float hit_flash_emission : hint_range(0.0, 5.0) = 2.4;

instance uniform float hit_flash : hint_range(0.0, 1.0) = 0.0;
instance uniform vec4 tint_color : source_color = vec4(1.0, 1.0, 1.0, 1.0);

void vertex() {
	vec3 world_pos = MODEL_MATRIX[3].xyz;
	float sx = length(MODEL_MATRIX[0].xyz);
	float sy = length(MODEL_MATRIX[1].xyz);
	float sz = length(MODEL_MATRIX[2].xyz);

	vec3 cam_right_xz = vec3(INV_VIEW_MATRIX[0].x, 0.0, INV_VIEW_MATRIX[0].z);
	if (dot(cam_right_xz, cam_right_xz) < 0.0001) {
		cam_right_xz = vec3(1.0, 0.0, 0.0);
	}
	vec3 bb_right = normalize(cam_right_xz);
	vec3 bb_up = normalize(mix(vec3(0.0, 1.0, 0.0), INV_VIEW_MATRIX[1].xyz, tilt_toward_camera));
	vec3 bb_forward = normalize(cross(bb_right, bb_up));
	bb_right = normalize(cross(bb_up, bb_forward));

	mat4 bb_model = mat4(
		vec4(bb_right * sx, 0.0),
		vec4(bb_up * sy, 0.0),
		vec4(bb_forward * sz, 0.0),
		vec4(world_pos + bb_forward * z_layer_bias, 1.0)
	);

	MODELVIEW_MATRIX = VIEW_MATRIX * bb_model;
	MODELVIEW_NORMAL_MATRIX = mat3(MODELVIEW_MATRIX);
	NORMAL = vec3(0.0, 0.0, 1.0);
}

vec4 sample_clamped(vec2 uv, vec2 cell_min, vec2 cell_max) {
	vec2 clamped = clamp(uv, cell_min, cell_max);
	return texture(albedo_texture, clamped);
}

void fragment() {
	vec2 tex_size = vec2(textureSize(albedo_texture, 0));
	vec2 texel = 1.0 / max(tex_size, vec2(1.0));
	vec2 frames = max(sheet_frames, vec2(1.0));
	vec2 cell_size = 1.0 / frames;
	vec2 cell_index = clamp(floor(UV * frames), vec2(0.0), frames - vec2(1.0));
	vec2 cell_min = cell_index * cell_size + texel * 0.5;
	vec2 cell_max = (cell_index + vec2(1.0)) * cell_size - texel * 0.5;

	vec4 base = sample_clamped(UV, cell_min, cell_max);
	float alpha = base.a * tint_color.a;
	vec3 col = base.rgb * tint_color.rgb;
	float is_outline = 0.0;

	// Frame-safe silhouette outline (never bleeds across sprite sheet cells)
	if (outline_width_px > 0.01 && alpha < alpha_scissor) {
		vec2 off = texel * outline_width_px;
		float a_n = max(
			max(sample_clamped(UV + vec2(off.x, 0.0), cell_min, cell_max).a,
				sample_clamped(UV - vec2(off.x, 0.0), cell_min, cell_max).a),
			max(sample_clamped(UV + vec2(0.0, off.y), cell_min, cell_max).a,
				sample_clamped(UV - vec2(0.0, off.y), cell_min, cell_max).a)
		);
		if (a_n >= alpha_scissor) {
			alpha = outline_color.a * tint_color.a;
			col = outline_color.rgb;
			is_outline = 1.0;
		}
	}

	// Directional top-left rim light along inner contour of sprite silhouette
	float rim_mask = 0.0;
	if (rim_strength > 0.001 && is_outline < 0.5 && alpha >= alpha_scissor) {
		vec2 rim_uv = UV + vec2(-1.0, -1.0) * texel * rim_offset_px;
		float outer_a = (rim_uv.x < cell_min.x || rim_uv.y < cell_min.y)
			? 0.0
			: texture(albedo_texture, rim_uv).a;
		rim_mask = clamp((alpha - outer_a) * 1.4, 0.0, 1.0) * rim_strength;
	}

	float flash = clamp(hit_flash, 0.0, 1.0);
	vec3 final_albedo = mix(col, hit_flash_color.rgb, flash * 0.85);
	vec3 final_emission = rim_color.rgb * rim_mask * (1.0 - flash * 0.5)
		+ hit_flash_color.rgb * (flash * hit_flash_emission);

	ALBEDO = final_albedo;
	EMISSION = final_emission;
	ROUGHNESS = 0.78;
	SPECULAR = 0.18;
	ALPHA = alpha;
	ALPHA_SCISSOR_THRESHOLD = alpha_scissor;
}
