// Backfill in mined-out drifts: cemented paste (light, smooth with pores) or loose waste rock
// (dark, packed stones). Vertex colour carries the fill type's base colour.
shader_type spatial;

varying vec3 wp;
varying vec3 vcol;

float hash3(vec3 p) {
	p = fract(p * 0.3183099 + 0.1);
	p *= 17.0;
	return fract(p.x * p.y * p.z * (p.x + p.y + p.z));
}

vec3 hash33(vec3 p) {
	p = vec3(dot(p, vec3(127.1, 311.7, 74.7)), dot(p, vec3(269.5, 183.3, 246.1)), dot(p, vec3(113.5, 271.9, 124.6)));
	return fract(sin(p) * 43758.5453123);
}

float vnoise(vec3 x) {
	vec3 i = floor(x);
	vec3 f = fract(x);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(mix(hash3(i), hash3(i + vec3(1, 0, 0)), f.x), mix(hash3(i + vec3(0, 1, 0)), hash3(i + vec3(1, 1, 0)), f.x), f.y),
		mix(mix(hash3(i + vec3(0, 0, 1)), hash3(i + vec3(1, 0, 1)), f.x), mix(hash3(i + vec3(0, 1, 1)), hash3(i + vec3(1, 1, 1)), f.x), f.y), f.z);
}

// x = distance to nearest stone centre, y = distance to the gap between stones
vec2 stones(vec3 p) {
	vec3 ip = floor(p);
	vec3 fp = fract(p);
	float f1 = 8.0;
	float f2 = 8.0;
	for (int z = -1; z <= 1; z++)
	for (int y = -1; y <= 1; y++)
	for (int x = -1; x <= 1; x++) {
		vec3 g = vec3(float(x), float(y), float(z));
		vec3 r = g + hash33(ip + g) - fp;
		float d = dot(r, r);
		if (d < f1) { f2 = f1; f1 = d; } else if (d < f2) { f2 = d; }
	}
	return vec2(sqrt(f1), sqrt(f2) - sqrt(f1));
}

void vertex() {
	wp = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	if (VERTEX.y > 0.0) {
		VERTEX.y += (vnoise(vec3(wp.x, 0.0, wp.z) * 2.2) - 0.5) * 0.03;
	}
	wp = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	vcol = COLOR.rgb;
}

void fragment() {
	float paste = step(0.4, vcol.r);
	float fw = length(fwidth(wp));
	float fine = 1.0 - smoothstep(0.004, 0.02, fw);
	float big = vnoise(wp * 2.5) * 0.6 + vnoise(wp * 7.0) * 0.4;
	vec3 col = vcol * (0.8 + 0.35 * big);
	// waste fill: packed stones with dark gaps
	vec2 st = stones(wp * 16.0);
	float gap = (1.0 - smoothstep(0.0, 0.12 + fw * 16.0, st.y)) * fine;
	float stone_tone = hash3(floor(wp * 16.0 + 0.5));
	col = mix(col, col * (0.75 + 0.5 * stone_tone) * (1.0 - 0.7 * gap), (1.0 - paste));
	// paste: smooth with fine pores and faint pour lines
	float pore = smoothstep(0.82, 0.9, vnoise(wp * 70.0)) * fine;
	float pour = sin(wp.y * 60.0 + vnoise(wp * 2.0) * 4.0) * 0.5 + 0.5;
	col = mix(col, col * (0.92 + 0.08 * pour) * (1.0 - 0.45 * pore), paste);
	float hgt = mix(-gap * 0.008 + (1.0 - st.x) * 0.004, -pore * 0.002, paste) * fine;
	vec3 dpdx = dFdx(VERTEX);
	vec3 dpdy = dFdy(VERTEX);
	vec3 n = normalize(cross(dpdy, dpdx));
	vec3 r1 = cross(dpdy, n);
	vec3 r2 = cross(n, dpdx);
	float det = dot(dpdx, r1);
	vec3 grad = sign(det) * (dFdx(hgt) * r1 + dFdy(hgt) * r2);
	NORMAL = normalize(abs(det) * n - grad);
	ALBEDO = pow(col, vec3(2.2));
	ROUGHNESS = mix(0.95, 0.8, paste);
}
