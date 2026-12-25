// Rock dust: ragged puffs that face the camera, catch the lamps, and thin out where they meet a surface.
shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, shadows_disabled, diffuse_lambert_wrap, specular_disabled;

uniform sampler2D depth_tex : hint_depth_texture, filter_nearest;
varying float seed;

float hash2(vec2 p) {
	p = fract(p * vec2(123.34, 456.21));
	p += dot(p, p + 45.32);
	return fract(p.x * p.y);
}

float vnoise(vec2 x) {
	vec2 i = floor(x);
	vec2 f = fract(x);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(hash2(i), hash2(i + vec2(1, 0)), f.x), mix(hash2(i + vec2(0, 1)), hash2(i + vec2(1, 1)), f.x), f.y);
}

void vertex() {
	mat4 bb = mat4(INV_VIEW_MATRIX[0], INV_VIEW_MATRIX[1], INV_VIEW_MATRIX[2], MODEL_MATRIX[3]);
	float sc = length(MODEL_MATRIX[0].xyz);
	seed = fract(float(INSTANCE_ID) * 0.618) * 40.0;
	MODELVIEW_MATRIX = VIEW_MATRIX * bb * mat4(vec4(sc, 0, 0, 0), vec4(0, sc, 0, 0), vec4(0, 0, sc, 0), vec4(0, 0, 0, 1));
}

void fragment() {
	float d = length(UV - 0.5) * 2.0;
	vec2 q = UV * 3.0 + seed;
	float n = vnoise(q) * 0.6 + vnoise(q * 2.3 + 7.0) * 0.4;
	float a = smoothstep(1.0, 0.15, d + (n - 0.5) * 0.9);
	vec4 behind = INV_PROJECTION_MATRIX * vec4(SCREEN_UV * 2.0 - 1.0, texture(depth_tex, SCREEN_UV).r, 1.0);
	float gap = VERTEX.z - behind.z / behind.w;
	ALBEDO = COLOR.rgb;
	EMISSION = COLOR.rgb * 0.05;         // light bounced round the drift
	ROUGHNESS = 1.0;
	NORMAL = normalize((VIEW_MATRIX * vec4(0.0, 1.0, 0.0, 0.0)).xyz + vec3(0.0, 0.0, 0.6));
	ALPHA = a * COLOR.a * clamp(gap / 0.12, 0.0, 1.0);
}
