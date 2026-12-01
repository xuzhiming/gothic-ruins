"""Build the exposed masonry base and its bonded corner returns."""

import random

from geom import ccw, newell, prism


# Height above paving, street projection, and nominal block length in metres.
COURSES = (
    (0.000, 0.126, 0.087, 0.86),  # footing
    (0.126, 0.414, 0.058, 0.65),  # dressed field stone
    (0.414, 0.454, 0.070, 0.98),  # narrow bed below the coping
    (0.454, 0.546, 0.106, 0.91),  # sloping coping
)


def stone(bucket, frame, u0, u1, s0, s1, z0, z1, rng, slope_axis=None):
    """A dressed stone with unequal corner cuts and bevels on its upper and lower arrises."""
    width, length = u1 - u0, s1 - s0
    height = z1 - z0
    bevel = rng.uniform(0.007, 0.017) if slope_axis is not None else rng.uniform(0.005, 0.014)
    bevel = min(bevel, height * 0.20)
    cut = [min(rng.uniform(0.008, 0.045), 0.20 * min(width, length)) for _ in range(4)]
    corner_wear = [rng.uniform(-0.004, 0.004) for _ in range(8)]
    rings = []
    for inset, z in ((bevel, z0), (0, z0 + bevel), (0, z1 - bevel), (bevel, z1)):
        a, b, c, d = u0 + inset, u1 - inset, s0 + inset, s1 - inset
        k0, k1, k2, k3 = cut
        points = ((a + k0, c), (b - k1, c), (b, c + k1), (b, d - k2),
                  (b - k2, d), (a + k3, d), (a, d - k3), (a, c + k0))
        rings.append([
            frame(u, s, z + wear + 0.039*((u - u0, s - s0)[slope_axis] if slope_axis is not None else 0))
            for (u, s), wear in zip(points, corner_wear)
        ])
    # Frame handedness differs by row and by which end of the wall we start from.
    if newell(rings[0]).z < 0:
        rings = [list(reversed(ring)) for ring in rings]
    phase = (rng.random(), rng.random())

    def face(points):
        n = newell(points)
        axis = max(range(3), key=lambda i: abs(n[i]))
        uv = [bucket.puv(point, axis) for point in points]
        bucket.face_uv(points, [(u + phase[0], v + phase[1]) for u, v in uv])

    face(rings[0][::-1])
    face(rings[-1])
    for lower, upper in zip(rings, rings[1:]):
        for i in range(8):
            j = (i + 1) % 8
            face([lower[i], lower[j], upper[j], upper[i]])


def joints(start, end, nominal, rng):
    """Vary trimmed lengths with an even minimum width so no tiny slivers form."""
    span = end - start
    count = max(1, round(span / nominal))
    step = span / count
    return [start] + [start + (i + rng.uniform(-0.23, 0.23))*step for i in range(1, count)] + [end]


def build_plinth(scene, group, frame, floor_z, width, door, side_clearances):
    """Two plinth runs meet the outer corners and stop before the street door."""
    mortar = scene.B(group, "plinth_mortar")
    clean = scene.B(group, "plinth_stone")
    moss = scene.B(group, "plinth_moss")
    for sign, origin, length, side_limit in zip((1, -1), (0, width), (door[0], width - door[1]), side_clearances):
        rng = random.Random(f"{group}:plinth:{sign}")
        side_limit = side_limit or 0.0
        returns = side_limit > 0.0
        reach = 1.6 if returns else 0.0

        def local(u, s, z):
            return frame(u, origin + sign*s, floor_z + z)

        # Recessed, solid mortar follows the corner and closes the bedding joints.
        inner = 0.045
        core_side = -min(side_limit, max(0.003, side_limit - 0.014)) if returns else 0.008
        front_core = -0.032
        if returns:
            plan = [(front_core, core_side), (reach - 0.025, core_side), (reach - 0.025, inner),
                    (inner, inner), (inner, length - 0.008), (front_core, length - 0.008)]
        else:
            plan = [(front_core, core_side), (inner, core_side), (inner, length - 0.008), (front_core, length - 0.008)]
        prism(mortar, ccw([tuple(local(u, s, 0)[:2]) for u, s in plan]), floor_z - 0.010, floor_z + 0.496)

        for course, (bottom, top, projection, nominal) in enumerate(COURSES):
            coping = course == len(COURSES) - 1
            side_front = -min(side_limit, projection)
            if not coping:
                side_front += 0.30 * max(0, min(side_limit, 0.033) - 0.010)
            joint = 0.006 if course == 2 else 0.010
            z0 = bottom + joint/2 if course else bottom - 0.008
            z1 = top - joint/2

            def block(u0, u1, s0, s1, near_corner, side=False):
                moss_chance = (0.75, 0.22, 0.42, 0.50)[course] + (0.14 if near_corner else 0)
                material = moss if rng.random() < moss_chance else clean
                variation = rng.uniform(-0.003, 0.003)
                stone(material, local, u0, u1, s0, s1, z0, z1 + variation, rng, int(side) if coping else None)

            start = 0.0
            if returns:
                # Alternate the long face of a single corner stone. No mitred seam at the arris.
                head, tail = (0.63, 0.29) if course % 2 == 0 else (0.33, 0.59)
                start = min(head, length)
                block(-projection, tail, side_front, start - joint/2, True)
                track = joints(tail, reach, nominal, rng)
                for a, b in zip(track, track[1:]):
                    block(a + joint/2, b - joint/2, side_front, 0.048, a < 0.65, side=True)

            track = joints(start, length, nominal, rng)
            for a, b in zip(track, track[1:]):
                # Slightly varying dressed faces set back from the nominal projection.
                setback = rng.uniform(0, 0.009) if not coping else rng.uniform(0, 0.004)
                block(-projection + setback, 0.052, a + joint/2, b - joint/2, a < 0.65)
