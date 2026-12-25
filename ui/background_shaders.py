"""The programs that run on the graphics card to draw the live background.

They are written in GLSL, the graphics card's own language. The steps are:

  1. SIMULATION moves a small invisible sheet of liquid, pushed by the mouse.
  2. GRADIENT draws the coloured lights, bent by that liquid.
  3. STYLE turns the gradient into dots, letters, tiles or stitches.
"""

STYLES = ("Original", "Microdots", "Codestyle", "Headliner", "Stitch")

# The letters used by Codestyle, from the darkest to the brightest.
RAMP = " .:-=+*o#@"
FRAGMENTS = ("glow", "speed *", "strength);", "wave +=", "light(x)", "mix(a, b)")
BLOCK = 14  # Codestyle hides at most one fragment in every block of this many letters

HEADER = "#version 330 core\n"

# One large triangle that covers everything. It needs no other data.
VERTEX = HEADER + """
out vec2 uv;
void main() {
    vec2 corner = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2);
    uv = corner;
    gl_Position = vec4(corner * 2.0 - 1.0, 0.0, 1.0);
}
"""

# Each pixel stores: push sideways, push upwards, wave height, wave speed.
# Distances are measured in "short sides": 1 is the window's shorter side.
SIMULATION = HEADER + """
in vec2 uv;
out vec4 result;
uniform sampler2D state;
uniform vec2 aspect;    // The window's size, in short sides
uniform vec4 stroke;    // Where the pointer was, and where it is now
uniform vec2 push;      // The pointer's speed
uniform float radius;
uniform float decay;    // Seconds until a wave has almost gone
uniform float speed;    // How fast waves spread
uniform float dt;

void main() {
    vec2 texel = 1.0 / vec2(textureSize(state, 0));
    vec4 here  = texture(state, uv);
    vec4 left  = texture(state, uv - vec2(texel.x, 0.0));
    vec4 right = texture(state, uv + vec2(texel.x, 0.0));
    vec4 below = texture(state, uv - vec2(0.0, texel.y));
    vec4 above = texture(state, uv + vec2(0.0, texel.y));
    vec4 around = left + right + below + above - 4.0 * here;

    // The trail: a push that softens and fades.
    vec2 trail = here.xy + around.xy * 0.06;
    trail *= exp(-dt * 2.4 / decay);

    // The wave: a height that spreads outwards like a ripple on water.
    float cell = aspect.x * texel.x;
    float rise = here.w + dt * speed * speed * around.z / (cell * cell);
    rise += around.w * 0.02;
    rise *= exp(-dt * 3.6 / decay);

    // The pointer pushes along its whole path since last time, leaving no gaps.
    vec2 path = stroke.zw - stroke.xy;
    vec2 away = uv * aspect - stroke.xy;
    float along = clamp(dot(away, path) / max(dot(path, path), 1e-9), 0.0, 1.0);
    vec2 offset = away - path * along;
    float reach = exp(-2.0 * dot(offset, offset) / (radius * radius));
    trail += (push - trail) * reach * (1.0 - exp(-dt * 14.0)) * step(1e-5, dot(push, push));
    // Liquid piles up in front of the pointer and dips behind it.
    rise += dt * 24.0 * dot(push, offset) / radius * reach / radius;

    float height = (here.z + dt * rise) * exp(-dt * 1.6 / decay);
    result = vec4(trail, height, rise);
}
"""

GRADIENT = HEADER + """
in vec2 uv;
out vec4 result;
uniform sampler2D state;
uniform vec2 aspect;
uniform float time;
uniform float strength;
uniform vec3 glow;      // The soft light by the pointer: place and brightness

const vec3 BASE   = vec3(0.031, 0.020, 0.047);  // #08050C
uniform vec3 YELLOW;
uniform vec3 ORANGE;
uniform vec3 PINK;
uniform vec3 VIOLET;
uniform vec3 CORAL;

float hash(vec3 p) {
    p = fract(p * vec3(0.1031, 0.1030, 0.0973));
    p += dot(p, p.yzx + 33.33);
    return fract((p.x + p.y) * p.z);
}

// Soft random hills, from -1 to 1. The third number is time, so it never loops.
float noise(vec3 p) {
    vec3 cell = floor(p), f = fract(p);
    f = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
    vec2 e = vec2(0.0, 1.0);
    float low = mix(mix(hash(cell), hash(cell + e.yxx), f.x),
                    mix(hash(cell + e.xyx), hash(cell + e.yyx), f.x), f.y);
    float high = mix(mix(hash(cell + e.xxy), hash(cell + e.yxy), f.x),
                     mix(hash(cell + e.xyy), hash(cell + e.yyy), f.x), f.y);
    return mix(low, high, f.z) * 2.0 - 1.0;
}

vec2 noise2(vec2 p, float t) {
    return vec2(noise(vec3(p, t)), noise(vec3(p + 37.2, t + 11.7)));
}

float blob(vec2 p, vec2 centre, vec2 size) {
    vec2 d = (p - centre) / size;
    return exp(-dot(d, d));
}

void main() {
    // Read the liquid, and lean the picture the way it is flowing.
    vec2 texel = 1.0 / vec2(textureSize(state, 0));
    vec4 liquid = texture(state, uv);
    vec2 slope = vec2(
        texture(state, uv + vec2(texel.x * 2.0, 0.0)).z
        - texture(state, uv - vec2(texel.x * 2.0, 0.0)).z,
        texture(state, uv + vec2(0.0, texel.y * 2.0)).z
        - texture(state, uv - vec2(0.0, texel.y * 2.0)).z
    ) / (4.0 * aspect * texel);
    vec2 bend = (liquid.xy * 0.24 + slope * 0.10) * strength;
    bend /= 1.0 + length(bend) * 1.5;  // Keep the wildest swipes liquid
    vec2 p = uv - bend / aspect;

    // Bend the space twice with slow noise, which makes the lights organic.
    vec2 q = p * vec2(1.5, 1.15);
    vec2 warp = noise2(q, time * 0.055);
    warp = noise2(q * 1.15 + warp * 0.75, time * 0.04 + 5.0);
    p += warp * vec2(0.115, 0.14);
    vec2 sway = noise2(vec2(1.7, 4.1), time * 0.05) * 0.07;

    float warm = blob(p, vec2(0.90, 0.82) + sway, vec2(0.44, 0.50));
    float core = blob(p, vec2(0.97, 0.90) + sway, vec2(0.25, 0.30));
    float pink = blob(p, vec2(0.14, 0.08) - sway.yx, vec2(0.46, 0.46));
    float cool = blob(p, vec2(0.88, 0.02) + sway.yx, vec2(0.42, 0.44));

    vec3 colour = BASE;
    colour += PINK * pink;
    colour += VIOLET * cool * (1.0 - 0.45 * warm);
    colour = mix(colour, ORANGE, warm * 0.90);
    colour = mix(colour, YELLOW, core * 0.88);
    // Keep the upper-left corner dark.
    colour = mix(colour, BASE, 0.9 * blob(p, vec2(-0.02, 1.06), vec2(0.50, 0.52)));

    // Crests catch a little light, and dips lose a little.
    float crest = clamp(liquid.z * strength * 2.2, -0.55, 0.75);
    colour *= 1.0 + crest;
    // The trail glows faintly, so it can be seen in the dark corner as well.
    float stirred = min(length(liquid.xy), 1.5) * strength;
    colour += mix(PINK, ORANGE, uv.x) * stirred * 0.10;

    vec2 away = uv * aspect - glow.xy;
    colour += CORAL * glow.z * exp(-dot(away, away) / 0.017);
    result = vec4(colour, 1.0);
}
"""


def _fragment_lengths():
    return ", ".join(str(len(words)) for words in FRAGMENTS)


STYLE = (
    HEADER
    + f"""
const int LETTERS = {len(RAMP)};
const int FRAGMENTS = {len(FRAGMENTS)};
const int BLOCK = {BLOCK};
const int LENGTHS[{len(FRAGMENTS)}] = int[]({_fragment_lengths()});
"""
    + """
out vec4 result;
uniform sampler2D gradient;
uniform sampler2D letters;
uniform int style;
uniform float weight;      // Below 1 while one style fades into another
uniform vec4 area;         // Where to draw: left, bottom, width, height in pixels
uniform float ratio;       // Real pixels for each CSS pixel
uniform float cell_size;
uniform float grain;
uniform float seed;
uniform sampler2D words;    // Where there is text on top: 0 is none, 1 is some
uniform float calm;        // How much to hold back there, from 0 to 1
                           // (Original needs less, as it has no pattern)

vec2 size;  // The picture's size in CSS pixels

float hash(vec2 p) {
    vec3 q = fract(vec3(p.xyx) * 0.1031);
    q += dot(q, q.yzx + 33.33);
    return fract((q.x + q.y) * q.z);
}

// The gradient at a place measured from the top left, in CSS pixels.
vec3 light(vec2 place) {
    vec2 at = clamp(place / size, 0.0, 1.0);
    vec3 c = max(texture(gradient, vec2(at.x, 1.0 - at.y)).rgb, 0.0);
    float held = calm * (style == 0 ? 0.55 : 1.0);
    return c * (1.0 - held * texture(words, at).r);
}

float brightness(vec3 c) {
    float strongest = max(c.r, max(c.g, c.b));
    float seen = dot(c, vec3(0.299, 0.587, 0.114));
    // Leaves the near-black background out completely.
    return clamp((mix(seen, strongest, 0.6) - 0.045) / 0.90, 0.0, 1.0);
}

// The same colour, but at its strongest.
vec3 pure(vec3 c) {
    return c / max(max(c.r, max(c.g, c.b)), 0.08);
}

// 1 inside a shape, 0 outside, with an edge exactly one real pixel soft.
float inside(float distance) {
    return clamp(0.5 - distance * ratio, 0.0, 1.0);
}

vec3 original(vec2 p) {
    vec3 c = light(p);
    vec2 pixel = floor(p * ratio);
    float speck = hash(pixel + seed * 61.7) + hash(pixel + seed * 23.1 + 9.4) - 1.0;
    return c + speck * grain * (0.25 + 1.1 * sqrt(brightness(c)));
}

vec3 microdots(vec2 p) {
    // Two straight grids, one shifted by half a step, make a hexagonal one.
    float gap = 7.0 * cell_size;
    vec2 grid = vec2(gap, gap * 1.7320508);
    vec2 a = (floor(p / grid) + 0.5) * grid;
    vec2 b = (floor(p / grid - 0.5) + 1.0) * grid;
    vec2 centre = distance(p, a) < distance(p, b) ? a : b;
    vec3 c = light(centre);
    float bright = brightness(c);
    float dot_radius = gap * mix(0.05, 0.435, pow(bright, 0.62));
    float shape = inside(distance(p, centre) - dot_radius);
    return pure(c) * shape * smoothstep(0.0, 0.10, bright) * mix(0.62, 1.12, bright);
}

float letter(vec2 inner, float column, float row) {
    vec2 sheet = vec2(float(BLOCK), float(FRAGMENTS + 1));
    return texture(letters, (vec2(column, row) + inner) / sheet).r;
}

vec3 codestyle(vec2 p) {
    vec2 grid = vec2(8.0, 12.0) * cell_size;
    vec2 cell = floor(p / grid), inner = fract(p / grid);
    vec3 c = light((cell + 0.5) * grid);
    float bright = brightness(c);

    // Blend briefly between neighbours, so a letter never flips back and forth.
    float step_up = pow(bright, 0.8) * float(LETTERS - 1);
    float low = floor(step_up);
    float next = smoothstep(0.35, 0.65, step_up - low);
    float ink = mix(
        letter(inner, low, 0.0),
        letter(inner, min(low + 1.0, float(LETTERS - 1)), 0.0), next
    );

    // Here and there, a few letters spell a piece of code instead.
    vec2 block = vec2(floor(cell.x / float(BLOCK)), cell.y);
    if (hash(block + 3.7) < 0.15) {
        int words = int(hash(block + 8.1) * float(FRAGMENTS));
        int start = int(hash(block + 5.3) * float(BLOCK - LENGTHS[words] + 1));
        int index = int(mod(cell.x, float(BLOCK))) - start;
        if (index >= 0 && index < LENGTHS[words]) {
            float shown = smoothstep(0.16, 0.34, bright);
            ink = mix(ink, letter(inner, float(index), float(words + 1)), shown);
        }
    }
    return pure(c) * ink * mix(0.42, 1.18, bright);
}

vec3 headliner(vec2 p) {
    float gap = 11.0 * cell_size;
    vec2 centre = (floor(p / gap) + 0.5) * gap;
    vec3 c = light(centre);
    float bright = brightness(c);
    vec2 from = p - centre;
    float half_width = gap * mix(0.20, 0.335, sqrt(bright));
    float corner = gap * 0.13;
    vec2 d = abs(from) - half_width + corner;
    float edge = length(max(d, 0.0)) + min(max(d.x, d.y), 0.0) - corner;
    vec3 colour = pure(c);
    float middle = exp(-dot(from, from) / (gap * gap * 0.035));
    float halo = exp(-max(edge, 0.0) / (gap * 0.11));
    vec3 lamp = mix(colour * 0.72, mix(colour, vec3(1.0), 0.55 * bright), middle);
    return (lamp * inside(edge) + colour * halo * 0.24 * bright)
        * smoothstep(0.0, 0.12, bright) * mix(0.35, 1.15, bright)
        + vec3(0.016) * inside(edge);
}

vec3 stitch(vec2 p) {
    float gap = 11.0 * cell_size;
    vec2 centre = (floor(p / gap) + 0.5) * gap;
    vec3 c = light(centre);
    float bright = brightness(c);
    vec2 from = abs(p - centre);
    // Folding the cell makes both strokes of the "x" into a single line.
    float reach = gap * mix(0.17, 0.33, sqrt(bright));
    float along = clamp((from.x + from.y) * 0.5, 0.0, reach);
    float edge = length(from - vec2(along)) - gap * mix(0.045, 0.10, bright);
    vec3 thread = mix(pure(c), vec3(1.0), 0.82 * smoothstep(0.50, 0.98, bright));
    return thread * inside(edge) * smoothstep(0.0, 0.10, bright) * mix(0.5, 1.1, bright);
}

void main() {
    size = area.zw / ratio;
    vec2 p = gl_FragCoord.xy - area.xy;
    p = vec2(p.x, area.w - p.y) / ratio;
    vec3 c;
    if (style == 0) c = original(p);
    else if (style == 1) c = microdots(p);
    else if (style == 2) c = codestyle(p);
    else if (style == 3) c = headliner(p);
    else c = stitch(p);
    // Tiny random steps hide the bands that 256 shades would otherwise leave.
    float dither = (hash(gl_FragCoord.xy) - 0.5) / 255.0;
    result = vec4((clamp(c, 0.0, 1.0) + dither * float(style == 0)) * weight, weight);
}
"""
)

# Copies a picture onto another, making it larger or smaller.
COPY = HEADER + """
in vec2 uv;
out vec4 result;
uniform sampler2D picture;
void main() { result = vec4(texture(picture, uv).rgb, 1.0); }
"""
