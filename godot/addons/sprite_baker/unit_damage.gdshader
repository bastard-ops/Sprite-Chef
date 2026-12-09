shader_type canvas_item;
// Runtime effects driven by the baked model-position buffer.
// pos_tex: RGB = model position (normalised to pos_lo..pos_hi), A = part id + 1 (0 = none).

uniform sampler2D pos_tex : filter_nearest;
uniform sampler2D nrm_tex : filter_nearest;
uniform vec3 pos_lo;
uniform vec3 pos_hi;
uniform float height_offset = 0.0;            // anchor height above ground (turrets)
uniform vec4 damage[16];                       // xyz model point, w radius (m)
uniform int damage_count = 0;
uniform float part_spent[64];                  // 1 = part used up (reactive armour)
uniform float mud_height = 0.0;                // metres of mud from the ground up
uniform vec3 mud_color : source_color = vec3(0.32, 0.26, 0.18);
uniform float wet = 0.0;
uniform int gun_part = -1;
uniform vec2 recoil_uv = vec2(0.0);

float hash3(vec3 p) {
	return fract(sin(dot(floor(p), vec3(127.1, 311.7, 74.7))) * 43758.5453);
}
float vnoise(vec3 p) {
	vec3 i = floor(p), f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(mix(hash3(i), hash3(i + vec3(1, 0, 0)), f.x), mix(hash3(i + vec3(0, 1, 0)), hash3(i + vec3(1, 1, 0)), f.x), f.y),
	           mix(mix(hash3(i + vec3(0, 0, 1)), hash3(i + vec3(1, 0, 1)), f.x), mix(hash3(i + vec3(0, 1, 1)), hash3(i + vec3(1, 1, 1)), f.x), f.y), f.z);
}
int part_at(vec4 P) { return int(P.a * 255.0 + 0.5) - 1; }

void fragment() {
	vec2 uv = UV;
	vec4 P = texture(pos_tex, uv);
	int part = part_at(P);
	if (gun_part >= 0 && dot(recoil_uv, recoil_uv) > 0.0) {
		vec4 Ps = texture(pos_tex, uv + recoil_uv);
		if (part_at(Ps) == gun_part) { uv += recoil_uv; P = Ps; part = gun_part; }
		else if (part == gun_part) { discard; }
	}
	vec4 c = texture(TEXTURE, uv);
	if (part >= 0) {
		vec3 mp = mix(pos_lo, pos_hi, P.rgb);
		float h = mp.z + height_offset;
		if (part < 64 && part_spent[part] > 0.5) {
			c.rgb = mix(c.rgb * 0.3, vec3(0.08, 0.07, 0.06), 0.5);
		}
		if (mud_height > 0.0) {
			float m = smoothstep(mud_height, mud_height * 0.4, h + (vnoise(mp * 6.0) - 0.5) * 0.25);
			c.rgb = mix(c.rgb, mud_color, m * 0.9);
		}
		for (int i = 0; i < damage_count; i++) {
			float d = distance(mp, damage[i].xyz) / damage[i].w + (vnoise(mp * 9.0) - 0.5) * 0.5;
			float scorch = 1.0 - smoothstep(0.2, 1.0, d);
			c.rgb = mix(c.rgb, vec3(0.04, 0.035, 0.03), scorch * 0.9);
			// grey ash / bare-metal ring so marks read on dark, shadowed faces too
			c.rgb = mix(c.rgb, vec3(0.5, 0.46, 0.41), (1.0 - smoothstep(0.0, 0.2, abs(d - 0.45))) * 0.75);
		}
		if (wet > 0.0) {
			vec3 n = texture(nrm_tex, uv).rgb * 2.0 - 1.0;
			c.rgb *= 1.0 - 0.3 * wet;
			c.rgb += wet * 0.2 * pow(max(n.z, 0.0), 6.0);
		}
	}
	COLOR = c;
}
