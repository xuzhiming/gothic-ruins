"""Seeded climbing ivy on the damp, exposed corners of the street houses."""

import math
import random

from mathutils import Vector

# Negative offsets are measured from the south/end corner.
STREET_PATCHES = {
    "W0": (0.36, 1.65, 0.65),
    "W2": (-0.48, 2.95, 0.99),
    "W3": (-0.45, 1.35, 0.72),
    "W4": (-0.64, 2.55, 1.05),
    "E1": (0.45, 2.80, 0.92),
    "E4": (-0.68, 1.72, 0.84),
    "NW": (0.55, 1.86, 0.74),
}
CORNER_RETURNS = {"W2": (0.40, 2.24, 0.68), "W4": (0.57, 1.98, 0.82)}

# A juvenile ivy leaf, from petiole through the side lobes and back around.
OUTLINE = (
    (0, 0), (-0.21, 0.03), (-0.38, 0.12), (-0.52, 0.40),
    (-0.33, 0.45), (-0.30, 0.65), (-0.18, 0.82), (0.02, 1),
    (0.21, 0.83), (0.32, 0.65), (0.32, 0.46), (0.52, 0.42),
    (0.41, 0.15), (0.23, 0.04),
)


def blade(bucket, position, s, z, depth, size, angle, rng, young):
    width = rng.uniform(0.75, 1.00)
    tilt, curl = rng.uniform(-0.28, 0.28), rng.uniform(0.08, 0.32)
    sin_a, cos_a = math.sin(angle), math.cos(angle)
    tone = rng.choices(range(4), (2, 2, 1, 5) if young else (5, 5, 2, 1))[0]

    def vertex(x, y):
        across = x*width
        lift = tilt*across + curl*y*y - 0.16*abs(x)
        return position(s + size*(sin_a*y + cos_a*across),
                        z + size*(cos_a*y - sin_a*across),
                        max(0.023, depth + size*lift))

    def uv(x, y):
        return ((tone % 2 + 0.50 + 0.79*x)/2, (tone//2 + 0.05 + 0.90*y)/2)

    outline = [vertex(x, y) for x, y in OUTLINE]
    coords = [uv(x, y) for x, y in OUTLINE]
    heart, heart_uv = vertex(0, 0.30), uv(0, 0.30)
    normal = position(s, z, 1) - position(s, z, 0)
    if (outline[0] - heart).cross(outline[1] - heart).dot(normal) < 0:
        outline.reverse()
        coords.reverse()
    for i, point in enumerate(outline):
        j = (i + 1) % len(outline)
        bucket.face_uv((heart, point, outline[j]), (heart_uv, coords[i], coords[j]))


def vine_strip(bucket, nodes, start_radius):
    """Tapered triangular stems, with shared ring positions along each shoot."""
    if len(nodes) < 2:
        return
    up = Vector((0, 0, 1))
    rings = []
    for i, point in enumerate(nodes):
        tangent = (nodes[min(i + 1, len(nodes) - 1)] - nodes[max(0, i - 1)]).normalized()
        side = tangent.cross(up)
        if side.length < 0.1:
            side = tangent.cross(Vector((1, 0, 0)))
        side.normalize()
        back = tangent.cross(side)
        radius = start_radius*(1 - 0.88*i/(len(nodes) - 1))
        rings.append([point + radius*(math.cos(a)*side + math.sin(a)*back)
                      for a in (0, 2*math.pi/3, 4*math.pi/3)])
    for a, b in zip(rings, rings[1:]):
        for i in range(3):
            j = (i + 1) % 3
            bucket.face([a[i], a[j], b[j], b[i]])
    bucket.face(rings[-1])


def grow(scene, position, spec, wall_width, wall_height, openings, ledge, seed):
    root, height, spread = spec
    if root < 0:
        root += wall_width
    height = min(height, wall_height - 0.19)
    rng = random.Random(seed)
    stem = scene.B("Ivy", "ivy_stem")
    leaves = scene.B("Ivy", "ivy_leaf")

    def clear(s, z, pad):
        return (pad < s < wall_width - pad and pad <= z < wall_height - pad
                and not any(abs(s - op["s"]) < op["w"]/2 + 0.10 + pad
                            and op.get("sill", 0) - 0.10 - pad < z < op["h"] + 0.10 + pad
                            for op in openings))

    def stand_off(z):
        t = min(1., max(0., (z - 0.53)/0.23))
        return 0.028 + ledge*(1 - t*t*(3 - 2*t))

    def leaf(s, z, angle, size, young=False):
        if clear(s, z, size):
            depth = stand_off(max(0., z - size)) + rng.uniform(0.012, 0.085)
            blade(leaves, position, s, z, depth, size, angle, rng, young)

    lean = rng.uniform(-0.24, 0.24)
    zig = rng.uniform(0.8, 1.4)
    stalk = []
    count = max(8, round(height/0.10))
    for i in range(count + 1):
        t = i/count
        s = root + lean*t + 0.085*math.sin(t*zig*10)*math.sin(t*2.9)
        z = 0.008 + height*t
        if not clear(s, z, 0):
            break
        stalk.append((s, z))
    vine_strip(stem, [position(s, z, stand_off(z)) for s, z in stalk], 0.018)

    for i, (s, z) in enumerate(stalk[1:], 1):
        turn = -1 if i % 2 else 1
        leaf(s, z, turn*rng.uniform(0.45, 2.30), rng.uniform(0.09, 0.17), i > 0.80*count)
        if i % 2 and i % 5:
            continue
        scale = math.sin(math.pi*(0.14 + 0.78*i/count))
        length = spread*scale*rng.uniform(0.55, 1.05)
        climb = rng.uniform(0.18, 0.90)*length
        shoot = [position(s, z, stand_off(z))]
        samples = max(3, round(length/0.054))
        for j in range(1, samples + 1):
            t = j/samples
            ss = s + turn*length*t
            zz = z + climb*t + 0.15*length*math.sin(math.pi*t)
            if not clear(ss, zz, 0.015):
                break
            shoot.append(position(ss, zz, stand_off(zz) + 0.046*t))
            direction = turn*rng.uniform(0.20, 2.35)
            leaf(ss, zz, direction, rng.uniform(0.085, 0.19)*(1 - 0.27*t), t > 0.84)
            if j % 3 == 0:
                leaf(ss, zz, -direction, rng.uniform(0.11, 0.21))
        vine_strip(stem, shoot, 0.007)


def add_house_ivy(scene, house, frame, z, width, height, front_openings, end=None):
    if house not in STREET_PATCHES:
        return
    grow(scene, lambda s, h, d: frame(-d, s, z+h), STREET_PATCHES[house],
         width, height, front_openings, 0.105, f"{house}:ivy:street")
    if end is not None and house in CORNER_RETURNS:
        length, openings, projection = end
        grow(scene, lambda s, h, d: frame(s, width+d, z+h), CORNER_RETURNS[house],
             length, height, openings, projection, f"{house}:ivy:end")
