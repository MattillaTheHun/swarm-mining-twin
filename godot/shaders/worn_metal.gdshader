// Machines that work in rock: painted steel with chips down to bare metal, scrapes along the direction
// of travel, grime in the low parts, and drill dust lying on everything that faces up.
shader_type spatial;

uniform vec3 tint : source_color = vec3(0.4);
uniform float metal = 0.5;
uniform float rough = 0.5;
uniform float stripes = 0.0;       // 1 = hazard stripes (ochre on black)
uniform float chips = 0.5;         // how much paint is gone
uniform float dust_amt = 0.6;

varying vec3 op;
varying vec3 wpos;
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
	op = VERTEX;
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	wn = normalize(mat3(MODEL_MATRIX) * NORMAL);
}

void fragment() {
	vec3 p = op + 3.0;      // keep the noise away from the origin, where its lattice would show
	float big = vnoise(p * 14.0);
	float n = vnoise(p * 45.0) * 0.6 + vnoise(p * 110.0) * 0.4;
	vec3 paint = tint;
	if (stripes > 0.5) {
		float s = step(0.5, fract((op.x + op.y + op.z) * 22.0));
		paint = mix(vec3(0.42, 0.24, 0.025), vec3(0.012), s);
	}
	paint *= 0.75 + 0.35 * big;
	// paint gone in patches, and in long thin scrapes
	float chip = smoothstep(0.70, 0.76, n * 0.6 + big * 0.55 + (chips - 0.5) * 0.3);
	float scrape = smoothstep(0.80, 0.86, vnoise(p * vec3(150.0, 90.0, 9.0))) * smoothstep(0.45, 0.65, vnoise(p * 8.0 + 5.0)) * chips;
	float bare = max(chip, scrape);
	vec3 col = mix(paint, vec3(0.16, 0.155, 0.15) * (0.7 + 0.6 * n), bare);
	float rust = smoothstep(0.55, 0.8, vnoise(p * 30.0 + 9.0)) * chip;
	col = mix(col, vec3(0.10, 0.045, 0.02), rust * 0.6);
	// grime low down; pale rock dust on top faces and splashed up the sides
	float low = 1.0 - smoothstep(0.02, 0.2, wpos.y);
	col *= 1.0 - 0.45 * low * (0.5 + 0.5 * big);
	float up = smoothstep(0.35, 0.95, normalize(wn).y);
	float dust = clamp(up * (0.35 + 0.65 * vnoise(p * 20.0 + 2.0)) + low * 0.55 * n, 0.0, 1.0) * dust_amt;
	col = mix(col, vec3(0.155, 0.135, 0.11) * (0.8 + 0.4 * n), dust * 0.75);
	ALBEDO = col;
	METALLIC = mix(mix(metal, 0.85, bare), 0.0, max(dust, rust));
	ROUGHNESS = clamp(mix(rough + 0.12 + 0.2 * (n - 0.5), 0.45, bare) + dust * 0.5, 0.2, 1.0);
	SPECULAR = 0.4;
}
