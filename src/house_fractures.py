"""Connected masonry and slate losses at the streetward end of selected roofs."""

# Local v end, eave-side penetration in metres. The attic window stays inside the intact wall.
BROKEN_ENDS = {"W4": (1, 2.55), "E0": (0, 2.15)}

# Width and height fractions for the streetward side of the gable.
FRACTURE = (
    (0.0, 0.0), (.050, .030), (.083, .022), (.091, .092),
    (.134, .065), (.150, .169), (.181, .145), (.192, .254),
    (.234, .218), (.246, .337), (.278, .316), (.295, .466),
    (.321, .432), (.343, .618), (.365, .730),
)


def gable_outline(length, rise):
    """Return the intact wall below a stepped fracture, with the indices of the exposed breaks."""
    damaged = [(length*s, rise*z) for s, z in FRACTURE]
    profile = [*damaged, (length/2, rise), (length, 0)]
    return profile, frozenset(range(len(damaged) - 1))


def roof_cells(frame, width, end, depth, eave_height, ridge_height):
    """Wider collapse at the edge of the eave, narrower where rafters reach the ridge."""
    def missing(point):
        v = frame.v_of(point)
        from_end = width - v if end == 1 else v
        rise = (point.z - eave_height) / (ridge_height - eave_height)
        if rise < 0.48:
            return from_end < depth - 1.20*rise
        if rise < 0.72:
            return from_end < 0.88*depth - 1.55*rise
        return False
    return missing
