// Drift floor: dark broken rock, wheel-worn in places, with standing water that catches the headlamps.
shader_type spatial;

uniform sampler2D tracks_tex : filter_nearest, repeat_disable;     // how driven-on each side of each cell is: E, W, S, N
uniform vec2 grid = vec2(60.0, 40.0);
uniform float cell = 0.5;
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

// One pair of wheel ruts. u runs along the drive, v across it; use is 0..1. Returns (pressed, tread, berm).
vec3 ruts(float u, float v, float use) {
	if (use < 0.01 || u < -0.13) {
		return vec3(0.0);
	}
	float wide = 0.020 + 0.022 * use;                     // more passes, wider and more smeared
	float off = abs(abs(v) - 0.115);
	float in_rut = 1.0 - smoothstep(wide * 0.75, wide, off);
	float berm = smoothstep(wide * 0.8, wide * 1.15, off) * (1.0 - smoothstep(wide * 1.2, wide * 1.8, off));
	float chev = smoothstep(0.35, 0.5, abs(fract((u + (abs(v) - 0.115) * 0.9 * sign(v)) / 0.028) - 0.5) * 2.0);
	return vec3(in_rut, in_rut * chev, berm) * smoothstep(0.0, 0.25, use);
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
	// ruts where the log says wheels have passed
	vec2 g = wp.xz / cell;
	vec4 use = texture(tracks_tex, (floor(g) + 0.5) / grid);
	vec2 l = (fract(g) - 0.5) * cell;
	l += (vec2(vnoise(p * 3.0), vnoise(p * 3.0 + 40.0)) - 0.5) * 0.10;      // nobody drives a perfect line
	l += (vec2(vnoise(p * 0.9 + 60.0), vnoise(p * 0.9 + 90.0)) - 0.5) * 0.12;
	float ew = max(use.r, use.g);
	float ns = max(use.b, use.a);
	float used = max(ew, ns);
	vec3 rt;
	if (min(ew, ns) > 0.1 && min(use.r, use.g) < 0.1 && min(use.b, use.a) < 0.1) {
		// a bend: the ruts swing round the cell's inside corner
		vec2 way = l * vec2(use.r > use.g ? 1.0 : -1.0, use.b > use.a ? 1.0 : -1.0);
		vec2 q = vec2(cell * 0.5) - way;
		float rad = length(q);
		rt = ruts(atan(q.y, q.x) * rad, rad - cell * 0.5, used) * (1.0 - 0.45 * smoothstep(0.5, 1.0, used));
	} else {
		// the busier way across the cell shows; where both are as busy, wheels have churned it flat
		vec4 seen = use * vec4(vec2(smoothstep(0.7, 1.0, ew / max(used, 0.01))), vec2(smoothstep(0.7, 1.0, ns / max(used, 0.01))));
		rt = max(max(ruts(l.x, l.y, seen.r), ruts(-l.x, l.y, seen.g)), max(ruts(l.y, l.x, seen.b), ruts(-l.y, l.x, seen.a)));
		float both = max(min(ew, ns) / max(used, 0.01) - 0.7, 0.0) / 0.3;
		rt *= 1.0 - 0.95 * max(both, 0.45 * smoothstep(0.5, 1.0, used));
	}
	rt *= (1.0 - 0.75 * water) * (0.55 + 0.45 * smoothstep(0.3, 0.6, vnoise(p * 6.0 + 17.0)));
	col = mix(col, vec3(0.235, 0.215, 0.185) * (0.75 + 0.5 * m), 0.55 * used * (1.0 - water));       // ground-up pale dust
	float tread = rt.y * (1.0 - smoothstep(0.003, 0.012, fw));
	col *= 1.0 - 0.42 * rt.x - 0.22 * tread;
	col *= 1.0 + 0.30 * rt.z;
	float hgt = (m - 0.5) * 0.006 + (grit - 0.5) * 0.002 * fine - 0.006 * rt.x - 0.002 * tread + 0.004 * rt.z;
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
