// Drift floor: dark broken rock, wheel-worn in places, with standing water that catches the headlamps.
shader_type spatial;

varying vec3 wp;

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

float fbm(vec3 p) {
	float a = 0.5;
	float s = 0.0;
	for (int k = 0; k < 4; k++) {
		s += a * vnoise(p);
		p = p * 2.03 + vec3(1.7, 9.2, 3.1);
		a *= 0.5;
	}
	return s / 0.9375;
}

void vertex() {
	wp = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	vec3 p = vec3(wp.x, 0.0, wp.z);
	float fw = length(fwidth(wp));
	float fine = 1.0 - smoothstep(0.004, 0.02, fw);
	float m = fbm(p * 2.2);
	float grit = vnoise(p * 40.0);
	vec3 col = vec3(0.15, 0.142, 0.132) * (0.65 + 0.7 * m) * mix(1.0, 0.8 + 0.4 * grit, fine);
	col = mix(col, vec3(0.04, 0.038, 0.036), smoothstep(0.7, 0.85, vnoise(p * 23.0 + 9.0)) * fine * 0.6);   // dark chips
	float water = smoothstep(0.66, 0.72, fbm(p * 0.9 + vec3(3.0, 0.0, 7.0)));
	col *= 1.0 - 0.45 * water;
	float hgt = (m - 0.5) * 0.006 + (grit - 0.5) * 0.002 * fine;
	vec3 dpdx = dFdx(VERTEX);
	vec3 dpdy = dFdy(VERTEX);
	vec3 n = NORMAL;
	vec3 r1 = cross(dpdy, n);
	vec3 r2 = cross(n, dpdx);
	float det = dot(dpdx, r1);
	vec3 grad = sign(det) * (dFdx(hgt) * r1 + dFdy(hgt) * r2);
	NORMAL = normalize(mix(normalize(abs(det) * n - grad), n, water));
	ALBEDO = pow(col, vec3(2.2));
	ROUGHNESS = mix(0.95, 0.35, water);
	SPECULAR = mix(0.3, 0.25, water);
}
