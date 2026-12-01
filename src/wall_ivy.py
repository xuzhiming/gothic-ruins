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


# Broader three-pointed leaves with small teeth on the margins.
BOSTON_IVY_OUTLINE = (
    (0, 0), (-0.27, 0.01), (-0.42, 0.12), (-0.58, 0.44),
    (-0.46, 0.42), (-0.50, 0.52), (-0.30, 0.53), (-0.34, 0.69),
    (-0.21, 0.75), (-0.23, 0.83), (0, 1), (0.19, 0.86),
    (0.18, 0.78), (0.33, 0.68), (0.30, 0.54), (0.49, 0.51),
    (0.46, 0.41), (0.60, 0.45), (0.42, 0.13), (0.26, 0.02),
)


def blade(bucket, position, s, z, depth, size, angle, rng, young, leaf_outline):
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

    outline = [vertex(x, y) for x, y in leaf_outline]
    coords = [uv(x, y) for x, y in leaf_outline]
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


def grow(scene, position, spec, wall_width, wall_height, openings, ledge, seed, *, irregular=False, leaf_material="ivy_leaf", leaf_outline=OUTLINE):
    root, height, spread = spec
    if root < 0:
        root += wall_width
    height = min(height, wall_height - 0.19)
    rng = random.Random(seed)
    stem = scene.B("Ivy", "ivy_stem")
    leaves = scene.B("Ivy", leaf_material)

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
            blade(leaves, position, s, z, depth, size, angle, rng, young, leaf_outline)

    lean = rng.uniform(-0.24, 0.24)
    zig = rng.uniform(0.8, 1.4)
    amplitude = rng.uniform(0.075, 0.22) if irregular else 0.085
    bias = rng.uniform(0.26, 0.74) if irregular else None
    stalk = []
    count = max(8, round(height/0.10))
    for i in range(count + 1):
        t = i/count
        s = root + lean*t + amplitude*math.sin(t*zig*10)*math.sin(t*2.9)
        z = 0.008 + height*t
        if not clear(s, z, 0):
            break
        stalk.append((s, z))
    vine_strip(stem, [position(s, z, stand_off(z)) for s, z in stalk], 0.018)

    for i, (s, z) in enumerate(stalk[1:], 1):
        left = rng.random() < bias if bias is not None else i % 2
        turn = -1 if left else 1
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


def scatter_specs(width, openings, fixed, count, rng, *, start=0.30):
    """Sample spaced root positions where the vine has a clear climb from the paving."""
    occupied = [(s if s >= 0 else width + s, spread) for s, _, spread in fixed]
    results = []
    for _ in range(count):
        low, high, narrow, wide = rng.choices(
            ((0.64, 1.13, 0.52, 1.08), (1.23, 2.30, 0.52, 0.93), (2.42, 2.97, 0.58, 1.14)),
            weights=(3, 5, 3),
        )[0]
        height, spread = rng.uniform(low, high), rng.uniform(narrow, wide)
        for _ in range(40):
            root = rng.uniform(start, width - 0.30)
            if any(abs(root - s) < max(1.6, 0.30 + spread + prev_spread)
                   for s, prev_spread in occupied):
                continue
            # Predict clearance for the wandering main stem. The geometry pass also
            # checks branch and leaf clearance, including around adjacent openings.
            if any(height >= op.get("sill", 0) - 0.18
                   and abs(root - op["s"]) < op["w"]/2 + 0.42 for op in openings):
                continue
            results.append((root, height, spread))
            occupied.append((root, spread))
            break
    return results


def add_house_ivy(scene, house, frame, z, width, height, front_openings, ends, base_seed):
    def plant(face, position, wall_width, openings, fixed, count, ledge, *, start=0.30):
        if fixed:
            grow(scene, position, fixed, wall_width, height, openings, ledge(fixed[0]),
                 f"{house}:ivy:{face}")
        rng = random.Random(f"{base_seed}:{house}:ivy:{face}")
        desired = count(rng)
        for i, spec in enumerate(scatter_specs(wall_width, openings, (fixed,) if fixed else (),
                                               desired, rng, start=start)):
            grow(scene, position, spec, wall_width, height, openings, ledge(spec[0]),
                 f"{base_seed}:{house}:ivy:{face}:{i}", irregular=True)

    plant("street", lambda s, h, d: frame(-d, s, z+h), width, front_openings,
          STREET_PATCHES.get(house), lambda rng: 1 + int(rng.random() < 0.43), lambda _: 0.105)
    for index, (length, openings, projection) in ends.items():
        face = "end" if index else "opposite_end"
        fixed = CORNER_RETURNS.get(house) if index else None
        v, sign = (width, 1) if index else (0, -1)
        plant(face, lambda s, h, d: frame(s, v + sign*d, z+h), length, openings,
              fixed, lambda rng: int(rng.random() < 0.51),
              lambda s: projection if s < 1.48 else 0.0, start=0.62)


def grow_boston_ivy(scene, p0, p1, normal, z0, height, spec, seed, openings=()):
    """Place Boston ivy on an exterior wall face described by its base edge and outward normal."""
    origin = Vector((*p0, z0))
    edge = Vector((p1[0] - p0[0], p1[1] - p0[1], 0))
    tangent = edge.normalized()
    outward = Vector((*normal, 0)).normalized()

    def position(s, z, depth):
        return origin + tangent*s + outward*depth + Vector((0, 0, z))

    grow(scene, position, spec, edge.length, height, openings, 0.0, seed, irregular=True,
         leaf_material="boston_ivy_leaf", leaf_outline=BOSTON_IVY_OUTLINE)
