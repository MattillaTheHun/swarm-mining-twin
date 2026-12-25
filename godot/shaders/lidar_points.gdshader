// The laser scan of the selected robot: one dot where each beam landed. The scanner turns, so dots are
// bright just after the beam passes and fade until it comes round again.
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, shadows_disabled, fog_disabled;

uniform float head = 0.0;       // where the scanner points now, 0..1 of a turn

void vertex() {
	vec4 v = MODELVIEW_MATRIX * vec4(VERTEX, 1.0);
	float d = length(v.xyz);
	v.xyz *= 1.0 - 0.06 / d;                       // a touch toward the eye, so rough rock doesn't swallow the dots
	POSITION = PROJECTION_MATRIX * v;
	POINT_SIZE = clamp(16.0 / d, 2.0, 5.0) * (0.8 + 0.5 * COLOR.a);
}

void fragment() {
	float r = length(POINT_COORD - 0.5) * 2.0;
	float lag = fract(head - UV.x);
	float glow = 0.35 + 1.3 * exp(-lag * 7.0);
	ALBEDO = COLOR.rgb * glow;
	ALPHA = (1.0 - smoothstep(0.6, 1.0, r)) * COLOR.a * clamp(glow, 0.0, 1.0);
}
