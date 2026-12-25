// Cast concrete that has had machines on it: blotches, hairline cracks, oil stains, rubber smears and rock dust.
shader_type spatial;

uniform vec3 tint : source_color = vec3(0.42, 0.42, 0.41);
uniform float dust_amt = 0.6;
uniform float joints = 0.0;       // metres between cast joints (0 = none)

varying vec3 wp;
varying vec3 wn;

float hash3(vec3 p) {
	p = fract(p * 0.3183099 + 0.1);
	p *= 17.0;
	return fract(p.x * p.y * p.z * (p.x + p.y + p.z));
}

float vnoise(vec3 x) {
	vec3 i = floor(x);
	vec3 f = fract(x);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(mix(hash3(i), hash3(i + vec3(1, 0, 0)), f.x), mix(hash3(i + vec3(0, 1, 0)), hash3(i + vec3(1, 1, 0)), f.x), f.y),
		mix(mix(hash3(i + vec3(0, 0, 1)), hash3(i + vec3(1, 0, 1)), f.x), mix(hash3(i + vec3(0, 1, 1)), hash3(i + vec3(1, 1, 1)), f.x), f.y), f.z);
}

void vertex() {
	wp = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz + 30.0;
	wn = normalize(mat3(MODEL_MATRIX) * NORMAL);
}

void fragment() {
	float big = vnoise(wp * 1.7) * 0.6 + vnoise(wp * 5.0) * 0.4;
	float grit = vnoise(wp * 60.0);
	float up = smoothstep(0.5, 0.9, normalize(wn).y);
	vec3 col = tint * (0.62 + 0.5 * big) * (0.9 + 0.2 * grit);
	float crack = 1.0 - smoothstep(0.0, 0.02, abs(vnoise(wp * 2.3 + 11.0) + 0.25 * vnoise(wp * 9.0) - 0.62));
	col *= 1.0 - 0.5 * crack * smoothstep(0.45, 0.6, vnoise(wp * 0.8 + 4.0));
	float oil = smoothstep(0.70, 0.80, vnoise(wp * 2.6 + 21.0)) * up;
	col *= 1.0 - 0.6 * oil;
	col *= 1.0 - 0.35 * smoothstep(0.55, 0.8, vnoise(wp * vec3(1.2, 9.0, 14.0) + 3.0)) * up;      // rubber, along the way in
	col *= 1.0 - 0.4 * (1.0 - up) * smoothstep(0.4, 0.8, vnoise(wp * vec3(9.0, 0.9, 9.0)));        // rain runs down the sides
	if (joints > 0.0) {
		vec2 j = abs(fract(wp.xz / joints) - 0.5) * joints;
		col *= 1.0 - 0.6 * up * (1.0 - smoothstep(0.004, 0.012, joints * 0.5 - max(j.x, j.y)));
	}
	float dust = up * smoothstep(0.35, 0.75, vnoise(wp * 3.1 + 8.0)) * dust_amt;
	col = mix(col, vec3(0.20, 0.175, 0.14) * (0.8 + 0.4 * grit), dust * 0.6);
	ALBEDO = col;
	ROUGHNESS = mix(0.92, 0.4, oil);
	SPECULAR = 0.3;
}
