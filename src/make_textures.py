"""Procedural textures (numpy) -> tex/*.png. Deterministic (fixed seeds).
Every TILED texture is built only from exactly periodic sources (FFT noise on a torus, block layouts whose rows/columns divide
the image size, Voronoi with wrapped seeds) -> seamless tiling. Gap #4 (ruin): weathered stone with soot/water streaks and eroded
blocks, *_moss variants used automatically for upward-facing faces (moss/lichen on ledges, wall tops, treads), lichen-spotted
dark slate with broken slates, sooty brick, silver-grey weathered timber, mossy cobble joints, rusted iron.
Decals (RGBA, not tiled vertically): decal_streak (soot / runoff under sills and wall tops), decal_grime (ground splash band with
moss), decal_crack (cracks + spalled stones), decal_lath (plaster fallen off -> riven lath).
Gap #7 (match the reference renders): new slate (0.25 m courses, light lower edges, slope-aligned UVs), granite setts (cobble),
stair flagstones, layered rock/earth flanks (soil), paler weathered house brick + brick_red for chimneys, darker timber, less rust;
tangent-space normal maps *_n.png (512 px) from each texture's own height field; every colour is calibrated by compare/mat/grade.json
(per-texture linear RGB gains fitted against median colour samples of ref/*.png, see compare/mat/ and compare_log.md M7).
Gap #8: per-texture two-band tonal contrast (grade.json "_contrast", contrast()) fitted to the reference L* spread: more patch
mottling / lime residue on house brick, more slab-to-slab tone on stair flagstones, flatter setts and ashlar (compare_log.md M8)."""
import numpy as np, os
from PIL import Image, ImageDraw, ImageFilter
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tex"); os.makedirs(OUT, exist_ok=True)
def pnoise(seed, n, beta, kx=1.0, ky=1.0, kmin=1.0):
    """periodic 1/f^beta noise on an n x n torus (FFT filtered white noise), normalised to 0..1; ky > 1 -> features elongated along y"""
    rng = np.random.default_rng(seed); w = rng.standard_normal((n, n))
    fy = np.fft.fftfreq(n)[:, None]*n*ky; fx = np.fft.fftfreq(n)[None, :]*n*kx; r = np.sqrt(fx*fx + fy*fy)
    filt = np.where(r < kmin, 0.0, 1.0/np.maximum(r, kmin)**beta)
    a = np.real(np.fft.ifft2(np.fft.fft2(w)*filt))
    lo, hi = np.percentile(a, 0.5), np.percentile(a, 99.5); return np.clip((a - lo)/(hi - lo + 1e-9), 0, 1)
import json
GRADE_F = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "compare", "mat", "grade.json")
GRADE = {k: v for k, v in json.load(open(GRADE_F)).items() if not k.startswith("_")} if os.path.exists(GRADE_F) else {}
CONTRAST = json.load(open(GRADE_F)).get("_contrast", {}) if os.path.exists(GRADE_F) else {}
TILE_M = {"stone": 3.0, "stone_moss": 3.0, "rubble": 4.0, "rubble_moss": 4.0, "slate": 2.0, "brick": 2.0, "brick_bare": 2.0, "plaster_edge": 1.0, "brick_red": 2.0, "stair": 2.0, "stair_riser": 2.0, "stair_side": 2.0,
          "cobble": 4.0, "timber": 1.5, "soil": 6.0, "iron": 1.0, "plaster": 4.0, "plaster_b": 4.0, "plaster_c": 4.0, "plaster_d": 8.0, "wframe": 1.0}   # = geom.TEX_M (tile size in metres)
def contrast(name, rgb):
    """gap #8: two-band tonal contrast, k = [k_low, k_high], applied multiplicatively in linear light on log-luminance (no clipping of
    darks, hue/chroma kept): low band = gaussian blur of linear luminance at 0.12 m (what survives at the 0.12 m/px iso view: patches,
    per-unit tint), high band = the rest (joints, grain). Wrap-mode blur -> still seamless. Mean colour is re-calibrated by GRADE."""
    from scipy.ndimage import gaussian_filter
    kl, kh = CONTRAST[name]; lin = s2l(rgb); Y = np.maximum(lin @ np.array([0.2126, 0.7152, 0.0722]), 1e-4); lY = np.log(Y); m = lY.mean()
    sig = 0.12*rgb.shape[0]/TILE_M.get(name, 2.0); lo = gaussian_filter(lY, sig, mode="wrap")
    f = np.exp((kl - 1)*(lo - m) + (kh - 1)*(lY - lo)); return l2s(np.clip(lin*f[..., None], 0, 1))
def s2l(c): return np.where(c <= 0.04045, c/12.92, ((c + 0.055)/1.055)**2.4)
def l2s(c): return np.where(c <= 0.0031308, 12.92*c, 1.055*np.maximum(c, 0)**(1/2.4) - 0.055)
def save(name, rgb, alpha=None):
    if name in M10_RAW:   # gap #10: wall recipes targeted at the ref elevations; optional fitted gain only
        kname = {"brick_bare": "brick", "plaster_edge": "plaster_d"}.get(name, name)   # gap #12: bare brick behind the plaster skin = same fitted brick gain
        if kname in WALL_K: rgb = l2s(np.clip(s2l(np.clip(rgb, 0, 1))*np.array(WALL_K[kname], float)[None, None], 0, 1))
        rgb = np.clip(rgb, 0, 1)
    elif name in CONTRAST: rgb = contrast(name, np.clip(rgb, 0, 1))
    if name in GRADE and name not in M10_RAW:   # gap #7: per-texture colour calibration against the reference renders (linear-light per-channel gain)
        rgb = l2s(np.clip(s2l(np.clip(rgb, 0, 1))*np.array(GRADE[name], float)[None, None], 0, 1))
    a = np.clip(rgb*255, 0, 255).astype(np.uint8)
    if alpha is not None: a = np.dstack([a, np.clip(alpha*255, 0, 255).astype(np.uint8)])
    Image.fromarray(a).save(os.path.join(OUT, name + ".png"))
def col(c): return np.array(c, float)/255
def save_normal(name, h, strength, res=512):
    """tangent-space normal map (OpenGL convention, +Y = up the texture) from a periodic height field (np.roll -> seamless)"""
    dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1))/2*strength; dy = (np.roll(h, -1, 0) - np.roll(h, 1, 0))/2*strength
    n = np.dstack([-dx, dy, np.ones_like(h)]); n /= np.linalg.norm(n, axis=2, keepdims=True)
    Image.fromarray(np.clip((n*0.5 + 0.5)*255, 0, 255).astype(np.uint8)).resize((res, res), Image.LANCZOS).save(os.path.join(OUT, name + ".png"))
def save_rough(name, r, res=512):
    """grayscale roughness map (Non-Color); 1 = fully matte. r in [0,1]."""
    Image.fromarray(np.clip(r*255, 0, 255).astype(np.uint8)).resize((res, res), Image.LANCZOS).save(os.path.join(OUT, name + ".png"))

def sm(x, a, b): t = np.clip((x - a)/(b - a), 0, 1); return t*t*(3 - 2*t)
def blocks(n, rows, cols, mortar, seed, stagger=True):
    """periodic running-bond block layout: rows | n and cols | n. returns block id, mortar mask, distance-to-joint (px)"""
    assert n % rows == 0 and n % cols == 0
    rh, cw = n//rows, n//cols; y = np.arange(n)[:, None]; x = np.arange(n)[None, :]
    r = (y//rh).repeat(n, 1); xo = (x + np.where(r % 2 == 1, cw//2, 0)*stagger) % n; c = xo//cw
    bid = r*(cols + 1) + c
    dy = np.minimum(y % rh, rh - 1 - y % rh).repeat(n, 1); dx = np.minimum(xo % cw, cw - 1 - xo % cw)
    d = np.minimum(dx, dy); return bid, d < mortar, d
def per_block(bid, seed, k=1):
    rng = np.random.default_rng(seed); v = rng.random((bid.max() + 1, k)); return v[bid]
def moss_layer(img, n, seed, cover, joints=None):
    m = pnoise(seed, n, 1.7, kmin=4.0); g = pnoise(seed + 1, n, 0.6, kmin=30.0)
    mask = sm(m + (0.25*joints if joints is not None else 0), 1 - cover, 1 - cover + 0.18)*(0.75 + 0.25*g)
    mc = col((64, 72, 44))*(0.7 + 0.5*g[..., None]) + col((30, 22, 4))*pnoise(seed + 2, n, 1.5, kmin=4.0)[..., None]*0.5
    mask = mask*0.8
    return img*(1 - mask[..., None]) + mc*mask[..., None]
# ---------------- M10 (gap #10, wall textures replaced to match the original renderings ref/isometric.png + elevations, see
# compare/mat/wall_map.md). Recipes in M10_RAW are colour-targeted directly against the reference elevations (no grade.json gain /
# contrast: those were fitted to the old recipes) -- WALL_K below holds the per-texture linear gains from compare/wall/fit_wall.py.
M10_RAW = {"stone", "stone_moss", "rubble", "rubble_moss", "brick", "brick_bare", "plaster_edge", "plaster", "plaster_b", "plaster_c", "plaster_d", "timber"}
WALL_K_F = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "compare", "wall", "wall_gain.json")
WALL_K = {k: v for k, v in json.load(open(WALL_K_F)).items() if not k.startswith("_")} if os.path.exists(WALL_K_F) else {}
# The house plinths have real joints; the stone tile contains only surface detail.
def plinth_textures(n=512):
    patches = pnoise(815, n, 1.8, kmin=3)
    grain = pnoise(816, n, 0.75, kmin=16)
    flecks = pnoise(817, n, 0.42, kmin=45)
    pits = sm(-grain, -0.42, -0.14) * sm(-flecks, -0.63, -0.26)
    veins = pnoise(818, n, 1.6, kx=2.5, kmin=4)
    stone = col((120, 116, 103)) * (0.55 + 0.50*patches + 0.29*grain - 0.36*pits)[..., None]
    stone += col((29, 23, 14)) * sm(veins, 0.57, 0.88)[..., None]
    moss = sm(pnoise(819, n, 1.9, kmin=2) + 0.25*patches + 0.17*grain, 0.55, 0.96)
    moss *= 0.62 + 0.38*flecks
    green = col((73, 81, 42)) * (0.70 + 0.47*grain + 0.33*flecks)[..., None]
    save("plinth_stone", stone)
    save("plinth_moss", stone*(1 - moss[..., None]) + green*moss[..., None])
    save("plinth_mortar", col((61, 55, 43))*(0.64 + 0.46*grain + 0.23*flecks)[..., None])
    save_normal("plinth_n", 0.26*patches + 0.24*grain + 0.15*flecks - 0.35*pits, 3.3, res=n)


plinth_textures()
# Opaque leaf atlas shared by the individually folded, lobed leaf meshes.
def leaf_atlas(name, palettes, tile=256):
    atlas = Image.new("RGB", (2*tile, 2*tile))
    y, x = np.mgrid[0:tile, 0:tile] / (tile - 1)
    for index, base in enumerate(palettes):
        grain = pnoise(690 + index, tile, 1.1, kmin=13)
        mottling = pnoise(704 + index, tile, 1.9, kmin=3)
        tint = 0.67 + 0.29*mottling + 0.21*grain + 0.11*(1 - y)
        rgb = np.clip(col(base)*tint[..., None]*255, 0, 255).astype(np.uint8)
        leaf = Image.fromarray(rgb)
        veins = Image.new("RGBA", leaf.size)
        draw = ImageDraw.Draw(veins)
        def line(points, color, width):
            draw.line([(round((0.50 + 0.79*u)*(tile - 1)), round((0.95 - 0.90*v)*(tile - 1)))
                       for u, v in points], fill=color, width=width, joint="curve")
        light = (163, 172, 106, 108)
        line([(0, 0), (0, .30), (.025, .65), (.02, .99)], light, 2)
        for side in (-1, 1):
            for base_y, tip_x, tip_y in ((.12, .48, .39), (.34, .36, .71), (.65, .14, .79)):
                line([(0, base_y), (side*tip_x*.52, (base_y+tip_y)/2 + .03),
                      (side*tip_x, tip_y)], (149, 161, 97, 78), 2)
        leaf.paste(veins, mask=veins.getchannel("A"))
        atlas.paste(leaf, (index % 2 * tile, (1 - index//2)*tile))
    atlas.save(os.path.join(OUT, name + ".png"))


def ivy_textures():
    leaf_atlas("ivy_leaf", ((53, 79, 38), (45, 67, 42), (74, 86, 49), (83, 110, 45)))
    leaf_atlas("boston_ivy_leaf", ((54, 91, 41), (61, 79, 42), (121, 79, 45), (82, 111, 48)))
    noise = pnoise(723, 128, 1.25, ky=4, kmin=4)
    save("ivy_stem", col((84, 72, 44))*(0.66 + 0.40*noise[..., None]))


ivy_textures()
# ---------------- stone ashlar (cathedral, house ground floors): 1024 px over 3 m, 8 courses (0.375 m) x 4 blocks (0.75 m).
# ref (left_west / front_south cathedral): light warm-grey ashlar Lab ~(58, 1, 4) lit, clear darker joints, per-block tone steps,
# dark soot runoff, pale weathered arrises.
def stone(seed=1):
    # t30u: stay grey ashlar (not brick). Darker/damper, with soot runoff and modest joint/face
    # moss baked into the base map so VERTICAL walls (which do not get stone_moss) read wet, not clean/dry.
    n = 1024; bid, mort, d = blocks(n, 8, 4, 3, seed)
    pb = per_block(bid, seed + 1, 3)
    # t30u v2: dirtier/damper grey (house plinth band is this material; church stays ashlar, not brick)
    base = col((118, 114, 110))*(0.78 + 0.36*pb[..., :1]) + (pb - 0.5)*0.010
    tone = pnoise(seed + 2, n, 2.2, kmin=1.0); mott = pnoise(seed + 3, n, 1.4, kmin=4.0); grain = pnoise(seed + 4, n, 0.3, kmin=60.0)
    img = base*(0.82 + 0.18*tone[..., None] + 0.10*mott[..., None] + 0.07*grain[..., None])
    img *= (0.76 + 0.24*np.clip(d/8.0, 0, 1))[..., None]                     # worn, darker arrises along the joints
    ero = (pb[..., 1] < 0.09); pit = pnoise(seed + 5, n, 1.0, kmin=12.0)      # eroded / spalled blocks
    img = np.where(ero[..., None], img*(0.66 + 0.25*pit[..., None]), img)
    streak = pnoise(seed + 6, n, 1.8, kx=1.0, ky=6.5, kmin=2.0)               # stronger soot / water runoff on vertical faces
    s = sm(streak, 0.42, 0.95)*(0.50 + 0.50*tone)
    img = img*(1 - 0.56*s[..., None]) + col((40, 38, 36))*0.56*s[..., None]
    damp = sm(pnoise(seed + 9, n, 2.0, kmin=1.5), 0.50, 0.92)
    img = img*(1 - 0.26*damp[..., None]) + col((56, 54, 50))*0.26*damp[..., None]
    lich = sm(pnoise(seed + 7, n, 1.1, kmin=10.0), 0.80, 0.95)
    img = img*(1 - 0.32*lich[..., None]) + col((138, 136, 114))*0.32*lich[..., None]
    # modest green moss in joints and damp patches (keep ashlar grey, not a moss wall)
    jm = sm(pnoise(seed + 10, n, 1.4, kmin=6.0) + 0.45*mort.astype(float), 0.66, 0.96)*(0.60 + 0.40*damp)
    img = img*(1 - 0.46*jm[..., None]) + col((52, 62, 38))*0.46*jm[..., None]
    img[mort] = col((62, 60, 54))*(0.78 + 0.28*pnoise(seed + 8, n, 0.6, kmin=20)[mort][..., None])
    return img, mort
img, mort = stone(); save("stone", img)
# t30u v3: pitted, uneven ashlar faces + deeper irregular joints (plinth band + church); color unchanged
_b, _m, _d = blocks(1024, 8, 4, 3, 1)
_pb = per_block(_b, 2, 3)
_pit = pnoise(9, 1024, 1.0, kmin=8.0); _fine = pnoise(10, 1024, 0.5, kmin=28.0); _spall = pnoise(11, 1024, 1.4, kmin=14.0)
_hs = np.clip(_d/4.2, 0, 1)**0.72
_hs = _hs * (0.82 + 0.28*_pb[..., 0])
_hs = _hs + 0.16*_pit + 0.08*_fine
_ero = (_pb[..., 1] < 0.12)
_hs = np.where(_ero, _hs*(0.55 + 0.35*_spall) - 0.10*(1.0 - _spall), _hs)
_hs = np.where(_m, 0.04 + 0.05*_fine, _hs)
save_normal("stone_n", np.clip(_hs, 0, 1.6), 5.2, res=1024)
_rs = 0.90 + 0.08*_fine + 0.05*_pit
_rs = np.where(_m, np.clip(_rs - 0.02, 0.82, 0.99), np.clip(_rs, 0.88, 0.99))
_rs = np.where(_ero, np.clip(_rs + 0.04, 0, 0.99), _rs)
save_rough("stone_r", _rs, res=1024); save_rough("stone_moss_r", np.clip(_rs + 0.02, 0, 0.99), res=1024)
save("stone_moss", moss_layer(img, 1024, 31, 0.48, joints=mort.astype(float)))
# ---------------- rubble / plinth masonry (terrace walls, house plinths, ruins): 512 px over 4 m. ref: big rough squared blocks
# (rows 0.5 m, blocks 0.5-1.0 m, random per-row offsets), light greige Lab ~(57, 2, 6), dark deep joints (62,60,55), weathered faces.
def rubble(seed=2):
    n = 512; rows = 8; rh = n//rows; rng = np.random.default_rng(seed)
    y = np.arange(n)[:, None].repeat(n, 1); x = np.arange(n)[None, :].repeat(n, 0)
    yw = (y + np.round(14*(pnoise(seed + 11, n, 2.2, kmin=2.0) - 0.5))).astype(int) % n    # wavy, uneven courses (periodic warp)
    xw = (x + np.round(10*(pnoise(seed + 12, n, 2.2, kmin=2.0) - 0.5))).astype(int) % n
    r = yw//rh; K = 8; cuts = np.full((rows, K), n*4)
    for i in range(rows):                                     # each course: 5-7 blocks with random joint positions (periodic in u)
        k_ = int(rng.integers(5, 8)); w_ = rng.uniform(0.65, 1.35, k_); cuts[i, :k_] = np.sort(np.round((rng.uniform(0, n) + np.cumsum(w_/w_.sum()*n)) % n))
    C = cuts[r]; valid = C < n*2; kk = (valid & (C <= xw[..., None])).sum(-1); nk = valid.sum(-1); bid = r*16 + kk % nk
    dist = np.where(valid, np.abs(((xw[..., None] - C) + n/2) % n - n/2), 1e9).min(-1)
    dy = np.minimum(yw % rh, rh - 1 - yw % rh); d = np.minimum(dist, dy)
    wob = 3.0*pnoise(seed + 9, n, 1.2, kmin=6.0); mort = d < 3 + wob
    pb = per_block(bid, seed + 1, 3)
    # t30u v2: dirtier, damper, mossier rusticated plinth — texture only
    img = col((118, 106, 92))*(0.70 + 0.48*pb[..., :1]) + (pb - 0.5)*0.025
    img *= (0.70 + 0.38*pnoise(seed + 2, n, 1.5, kmin=2.0)[..., None])*(0.52 + 0.48*np.clip((d - 3)/16, 0, 1))[..., None]
    s = sm(pnoise(seed + 4, n, 1.7, kx=1.0, ky=5.0, kmin=2.0), 0.48, 0.95); img = img*(1 - 0.48*s[..., None]) + col((40, 36, 32))*0.48*s[..., None]
    lich = sm(pnoise(seed + 5, n, 1.3, kmin=5.0), 0.62, 0.90); img = img*(1 - 0.55*lich[..., None]) + col((72, 82, 48))*0.55*lich[..., None]
    damp = sm(pnoise(seed + 6, n, 2.0, kmin=1.5), 0.48, 0.92)
    img = img*(1 - 0.24*damp[..., None]) + col((58, 52, 42))*0.24*damp[..., None]
    img[mort] = col((40, 42, 30))*(0.72 + 0.35*pnoise(seed + 3, n, 0.5, kmin=20)[mort][..., None])
    pit = pnoise(42, n, 1.4, kmin=3.0); fine = pnoise(43, n, 0.5, kmin=22.0)
    h = np.sqrt(np.clip((d - 2)/11.0, 0, 1)) + 0.32*pit + 0.10*fine
    h = np.where(mort, 0.04 + 0.05*fine, h * (0.80 + 0.30*pb[..., 0]))
    return img, mort, h
img, mort, h = rubble(); save("rubble", img); save_normal("rubble_n", h, 5.0, res=1024)
save_rough("rubble_r", np.clip(0.90 + 0.08*pnoise(44, 512, 0.6, kmin=16.0) + 0.04*pnoise(45, 512, 1.2, kmin=5.0), 0.86, 0.99), res=1024)
save_rough("rubble_moss_r", np.clip(0.92 + 0.06*pnoise(44, 512, 0.6, kmin=16.0), 0.88, 0.99), res=1024)
save("rubble_moss", moss_layer(img, 512, 41, 0.62, joints=mort.astype(float)))
# Slate running bond: 0.25 m courses and 0.50 m slates over a 2 m tile.
# The roof UVs follow the slope, with image y increasing towards the eave.
def slate(seed=3, n=1024):
    rows, cols = 8, 4
    rh, tw = n//rows, n//cols
    rng = np.random.default_rng(seed)
    grit = pnoise(611, n, 0.65, kmin=38)
    cleft = pnoise(612, n, 1.4, kx=3.5, kmin=13)
    edge_wear = pnoise(613, n, 1.3, kmin=10)
    x = (np.arange(n)[None, :] + 7*(edge_wear - 0.5)) % n
    y = (np.arange(n)[:, None] + 10*(pnoise(614, n, 1.8, kmin=6) - 0.5)) % n
    row = (y//rh).astype(int)
    x = (x + (row % 2)*tw/2 + rng.uniform(-0.14, 0.14, rows)[row]*tw) % n
    column = (x//tw).astype(int)
    tile_x, tile_y = x % tw, y % rh
    variation = per_block(row*cols + column, seed + 1, 5)

    # Sparse fissures start at a tile edge and sometimes fork across the cleft.
    marks = Image.new("L", (n, n))
    draw = ImageDraw.Draw(marks)
    for i in range(rows):
        for j in range(cols):
            if rng.random() > 0.43:
                continue
            side = 1 if rng.random() < 0.5 else -1
            sx, sy = j*tw + (3 if side > 0 else tw - 4), i*rh + int(rng.integers(24, rh - 12))
            line = [(sx, sy)]
            for k in range(1, int(rng.integers(3, 6))):
                sy = int(np.clip(sy + rng.integers(-12, 13), i*rh + 5, (i + 1)*rh - 5))
                line.append((sx + side*k*int(rng.integers(11, 17)), sy))
            draw.line(line, fill=230, width=2)
            mx, my = line[2]
            draw.line([(mx, my), (mx + side*12, my - 8), (mx + side*23, my - 10)],
                      fill=128, width=1)
    scratches = np.asarray(marks, float)[row*rh + tile_y.astype(int), column*tw + tile_x.astype(int)] / 255

    side_dist = np.minimum(tile_x, tw - tile_x)
    lower_dist = rh - tile_y
    chipped = (variation[..., 4] < 0.34) * (2 + 19*sm(-edge_wear, -0.64, -0.17))
    chipped *= (1 - sm(side_dist, 4.0, 33.0))
    lower_edge = lower_dist - chipped
    joint = (side_dist < 2 + 2*edge_wear) | (tile_y < 3) | (lower_edge < 1.7)
    lost = (variation[..., 3] < 0.023) & (tile_y > 0.26*rh + 14*edge_wear)
    underlay = joint | lost

    cloud = pnoise(615, n, 1.8, kmin=3)
    runoff = sm(pnoise(616, n, 1.5, ky=7, kmin=4), 0.57, 0.91)
    damp = sm(cloud + 0.14*runoff + 0.14*(1 - sm(tile_y, 4, 31)), 0.53, 0.92)
    edge = (1 - sm(lower_edge, 2, 12))*(0.32 + 0.68*edge_wear)
    pale = sm(pnoise(617, n, 0.95, kmin=11) + 0.19*grit + 0.15*damp, 0.76, 1.01)
    moss = sm(pnoise(618, n, 1.75, kmin=4) + 0.16*damp + 0.17*edge, 0.72, 0.95)
    wash = (1 - sm(tile_y, 1, 18)) * (0.55 + 0.45*cloud)
    tint = col((83, 91, 101))*(0.73 + 0.46*variation[..., :1])
    tint = tint*(1 - 0.38*variation[..., 1:2]) + col((100, 90, 76))*0.38*variation[..., 1:2]
    tone = 0.75 + 0.23*cloud + 0.19*grit + 0.19*cleft - 0.22*damp - 0.18*wash
    img = tint*tone[..., None] + col((34, 32, 26))*edge[..., None]
    img = img*(1 - 0.43*pale[..., None]) + col((141, 137, 111))*0.43*pale[..., None]
    img = img*(1 - 0.58*moss[..., None]) + col((70, 78, 49))*0.58*moss[..., None]
    img *= (1 - 0.39*scratches)[..., None]
    img = np.where(underlay[..., None], col((43, 43, 41))*(0.73 + 0.37*grit[..., None]), img)

    bevel = sm(side_dist, 2.5, 8.0)*sm(lower_edge, 1.5, 8.0)
    relief = 0.36 + 0.35*(tile_y/rh) + 0.17*cleft + 0.11*grit + 0.09*variation[..., 2]
    height = np.where(underlay, 0.025 + 0.045*grit, relief*bevel - 0.21*scratches + 0.12*pale)
    rough = np.clip(0.82 + 0.14*grit + 0.10*pale + 0.14*moss - 0.26*damp - 0.07*runoff, 0.58, 0.99)
    return img, height, np.where(underlay, 0.82 + 0.12*grit, rough)


img, h, rough = slate()
save("slate", img)
save_normal("slate_n", h, 5.2, res=1024)
save_rough("slate_r", rough, res=512)
# ---------------- brick (M10): brick_red = chimney stacks, still 512 px / 2 m, 32 x 8 (unchanged).
# t30u house brick: 576 px / 2 m, 24 courses (8.333 cm) x 8 (25 cm), ratio 3.00, wet ochre-red, yellow-brown mortar,
# large torn damp lime scabs (~26 % by residue_thr) on a brick base. WALL_K identity (no salmon recorrection).
bid, mort, d = blocks(512, 32, 8, 2, 4); pb = per_block(bid, 5, 3)
img = col((128, 84, 64))*(0.72 + 0.45*pb[..., :1]) + (pb - 0.5)*0.05
img *= (0.8 + 0.3*pnoise(14, 512, 1.6, kmin=2.0)[..., None])
s_ = sm(pnoise(15, 512, 1.6, kx=1.0, ky=6.0, kmin=3.0), 0.5, 0.95); img = img*(1 - 0.45*s_[..., None]) + col((40, 32, 28))*0.45*s_[..., None]
img[mort] = col((140, 132, 118))*(0.7 + 0.3*pnoise(16, 512, 0.5, kmin=20)[mort][..., None]); save("brick_red", img)
# t30u Scheme A: ~3:1 running bond. 24 courses x 8 stretchers over 2 m = 8.333 cm x 25.0 cm
# (ratio 3.00), near classic 75 x 225 mm including joints. TILE_M stays 2.0 / 4.0 / 8.0 m so
# UVs and the M13 8 m plaster phase are unchanged. Plaster tiles use 24 px/course;
# exposed wall bricks use 48 px/course. The course count always divides the source resolution.
BRICK_COURSE_M = 2.0 / 24
BRICK_LEN_M = 2.0 / 8
def brick_px(tile_m, px_per_course=24):
    return int(round(tile_m / BRICK_COURSE_M)) * px_per_course
def brick_field(n, tile_m, seed):
    """Old running bond with rounded arrises, local fractures and mineral deposits."""
    rows = round(tile_m / BRICK_COURSE_M)
    cols = round(tile_m / BRICK_LEN_M)
    course, width = n // rows, n // cols
    ppm = n / tile_m
    rng = np.random.default_rng(seed)
    # Warp the coordinates continuously so displaced joints and surface relief agree at tile edges.
    x = (np.arange(n)[None, :] + ppm * (
        0.018 * (pnoise(seed + 12, n, 2.0, kmin=2) - 0.5)
        + 0.009 * (pnoise(seed + 17, n, 1.2, kmin=9) - 0.5))) % n
    y = (np.arange(n)[:, None] + ppm * (
        0.012 * (pnoise(seed + 11, n, 2.0, kmin=2) - 0.5)
        + 0.007 * (pnoise(seed + 16, n, 1.1, kmin=9) - 0.5))) % n
    row = (y // course).astype(int)
    x = (x + (row % 2) * width / 2 + rng.uniform(-0.12, 0.12, rows)[row] * width) % n
    ids = row * cols + (x // width).astype(int)
    brick = per_block(ids, seed + 1, 7)
    dx = width / 2 - np.abs(x % width - width / 2)
    dy = course / 2 - np.abs(y % course - course / 2)
    noise = pnoise(seed + 8, n, 1.1, kmin=14)
    corner = ppm * (0.005 + 0.019 * brick[..., 4])
    cx, cy = corner - dx, corner - dy
    d = corner - np.hypot(np.maximum(cx, 0), np.maximum(cy, 0)) - np.minimum(np.maximum(cx, cy), 0)
    d += ppm * (noise - 0.5) * 0.009
    # Distances are to the joint centreline. The half-width of the joint is about 6 mm.
    edge = d / ppm - (0.004 + 0.005 * brick[..., 5])
    mort = edge <= 0
    bevel = sm(edge, 0, 0.008)

    palette = np.array([(77, 70, 62), (130, 91, 76), (134, 112, 84), (102, 101, 91)]) / 255
    weights = brick[..., :4] ** 4
    img = (weights @ palette) / weights.sum(axis=-1, keepdims=True)
    clay = pnoise(seed + 2, n, 1.4, kmin=4)
    flakes = pnoise(seed + 18, n, 1.0, kmin=18)
    pores = pnoise(seed + 4, n, 0.65, kmin=25)
    pits = sm(-pores, -0.36, -0.15)
    chips = sm(-flakes, -0.46, -0.20) * (1 - sm(edge, 0.006, 0.031)) * (brick[..., 6] < 0.65)
    damp = sm(pnoise(seed + 5, n, 2.0, kmin=2), 0.46, 0.90)
    runoff = sm(pnoise(seed + 6, n, 1.7, ky=7, kmin=3), 0.56, 0.91)
    img *= (0.84 + 0.28*clay - 0.33*pits - 0.20*chips - 0.18*damp - 0.13*runoff)[..., None]
    # Pale sand in the mortar, and a thin dark contact shadow inside the joint.
    sand = pnoise(seed + 3, n, 0.55, kmin=23)
    mortar = col((134, 125, 108)) * (0.86 + 0.27*sand - 0.23*damp)[..., None]
    mortar *= (1 - 0.19*sm(edge, -0.005, 0))[..., None]
    worn_rim = bevel * (1 - sm(edge, 0.008, 0.022)) * (0.4 + 0.6*noise)
    img += col((19, 17, 13))*worn_rim[..., None]
    coverage = sm(edge, -0.0014, 0.0014)
    img = mortar*(1 - coverage[..., None]) + img*coverage[..., None]
    # Colonies follow damp recesses and extend onto a few adjacent faces.
    colony = pnoise(seed + 7, n, 1.7, kmin=4)
    lichen = sm(colony + 0.16*damp + 0.16*(1 - bevel), 0.68, 0.92)
    lichen *= 0.15 + 0.58*sm(sand, 0.42, 0.80)
    img = img*(1 - lichen[..., None]) + col((88, 91, 52))*lichen[..., None]

    face = 0.38 + 0.18*brick[..., 6] + 0.10*clay + 0.10*flakes - 0.30*pits - 0.24*chips
    h = 0.025 + 0.045*sand + bevel * face + 0.036*lichen
    rough = np.clip(0.83 + 0.10*pores + 0.09*lichen - 0.26*damp - 0.10*runoff, 0.48, 0.98)
    rough = np.where(mort, np.clip(0.91 + 0.07*sand - 0.20*damp, 0.68, 0.99), rough)
    return img, mort, h, rough
# gap #12 (M12): the lime plaster is the OUTER layer. Height: lime ~0.85 > brick face ~0.35 > joints ~0.12, a 2-4 px sloped break
# band; baked micro-AO: dark contact shadow on the brick just inside the break, lit thick lip on the plaster edge (the M11 rim
# darkened the plaster OUTSIDE the break = read as brick on top). Normals saved at 1024 px (M11: 512 px for 4-8 m tiles).
PLT = json.load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "params.json")))["houses"]["plaster_layer"]["tex"]
from scipy import ndimage
def pdist(mask):
    """periodic euclidean distance (px) from every pixel to the nearest pixel NOT in mask (0 outside the mask)"""
    n = mask.shape[0]; t = np.tile(mask, (3, 3)); d = ndimage.distance_transform_edt(t); return d[n:2*n, n:2*n]
def fray_mask(m, seed, px=2.8):
    """offset the outline by +/- px with mid- and high-frequency periodic noise; keeps large islands, ragged rain-wet edges"""
    n = m.shape[0]; din = pdist(m); dout = pdist(~m)
    sd = np.where(m, din, -dout)
    nse = (pnoise(seed, n, 1.15, kmin=7.0) - 0.5) * 2.0 * px
    nse = nse + (pnoise(seed + 1, n, 0.8, kmin=18.0) - 0.5) * px
    nse = nse + (pnoise(seed + 2, n, 0.55, kmin=36.0) - 0.5) * 0.35 * px   # high-freq nibble, edges only
    return (sd + nse) > 0
def tear_lime(m, seed, px=4.2):
    """Ragged, frayed outlines + sparse holes/cracks on existing LARGE scabs only.
    Coverage stays close to the input; never spray-adds lime across the brick field."""
    n = m.shape[0]
    # coalesce islands, drop specks (periodic)
    m = ndimage.binary_opening(np.tile(m, (3, 3)), iterations=1)[n:2*n, n:2*n]
    m = ndimage.binary_closing(np.tile(m, (3, 3)), iterations=2)[n:2*n, n:2*n]
    m = fray_mask(m, seed, px=px)
    din = pdist(m); dout = pdist(~m)
    jag = pnoise(seed + 3, n, 0.7, kmin=22.0)
    jag2 = pnoise(seed + 4, n, 0.5, kmin=40.0)
    out = m.copy()
    # nibble inward along the lime rim (torn film); do not flood-add lime onto brick
    out[m & (din < 5.0) & ((jag < 0.26) | (jag2 < 0.16))] = False
    # sparse short outward teeth only, 2 px
    out[(~m) & (dout < 2.2) & ((jag > 0.88) | (jag2 > 0.90))] = True
    # few holes deep inside large islands
    holes = (pnoise(seed + 5, n, 1.6, kmin=5.0) > 0.935) & (pdist(out) > 12.0) & out
    holes = ndimage.binary_opening(np.tile(holes, (3, 3)), iterations=1)[n:2*n, n:2*n]
    holes = ndimage.binary_dilation(np.tile(holes, (3, 3)), iterations=1)[n:2*n, n:2*n] & out
    crack = pnoise(seed + 6, n, 1.1, kx=2.0, ky=14.0, kmin=10.0)
    cracks = (crack < 0.07) & (pdist(out) > 8.0) & out
    out = out & ~holes & ~cracks
    return out, cracks, holes
def layered(m, grain, base_img, brick_img, bmort, brick_h, texel_scale=1):
    """lime layer over brick: m = brick exposed. returns albedo, height"""
    T = PLT; n = m.shape[0]; din = pdist(m); dout = pdist(~m)
    hb = np.where(bmort, T["h_joint"], T["h_joint"] + (T["h_brick"] - T["h_joint"]) * np.clip(brick_h / 0.55, 0.15, 1.4))
    # spatially varying break-band width so the torn edge is not a uniform bevel
    band = T["band_px"] * texel_scale * (0.70 + 0.70*pnoise(901, n, 1.2, kmin=9.0))
    ramp = np.clip(1.0 - din/np.maximum(band, 0.8), 0, 1)
    lime_surf = 0.030*grain + 0.040*pnoise(902, n, 0.6, kmin=22.0) + 0.022*pnoise(903, n, 1.1, kmin=8.0)
    h = np.where(m, hb + (T["h_lime"] - hb)*ramp**1.35, T["h_lime"] + lime_surf)
    ao = 1.0 - T["contact_k"]*np.exp(-np.maximum(din - T["band_px"]*texel_scale*0.6, 0)/(T["contact_px"]*texel_scale))
    img = np.where(m[..., None], brick_img*np.where(m, ao, 1.0)[..., None], base_img)
    edge = m & (ramp > 0.25)
    img = np.where(edge[..., None], base_img*T["edge_gain"]*(0.9 + 0.1*ramp)[..., None], img)
    lip = (~m) & (dout < T["lip_px"]*texel_scale)
    img = np.where(lip[..., None], np.clip(base_img*T["lip_gain"], 0, 1), img)
    return img, h
# t30u: darker wet ochre-red body, yellow-brown mortar, larger torn damp lime scabs on a brick base.
# WALL_K for brick is identity — colour is the recipe, not the old salmon recorrection (gain 0.62).
nB = brick_px(2.0, px_per_course=48)
img, mort, hb, brick_rough = brick_field(nB, 2.0, 4)
save_normal("brick_bare_n", hb, 6.5, res=1024)
# gap #12: lime residue = sheets ON the brick. t30u v3: torn / frayed / cracked dirty grey-white film (color kept from v2).
bare = img.copy()
lf = 0.80*pnoise(23, nB, 2.3, kmin=1.0) + 0.20*pnoise(25, nB, 1.4, kmin=4.0)
lime = lf > np.quantile(lf, PLT["residue_thr"])
# close 2 (v2 used 4, which rounded scabs into stickers) then tear edges of those islands
lime = ndimage.binary_closing(np.tile(lime, (3, 3)), iterations=2)[nB:2*nB, nB:2*nB]
lime = ndimage.binary_opening(np.tile(lime, (3, 3)), iterations=1)[nB:2*nB, nB:2*nB]
lime, lcracks, lholes = tear_lime(lime, 29, px=8.8)
grain = pnoise(24, nB, 0.4, kmin=40.0)
lt = col((152, 149, 138))*(0.84 + 0.17*pnoise(26, nB, 1.6, kmin=3.0) - 0.13*pnoise(27, nB, 2.0, kmin=2.0) + 0.11*grain)[..., None]
damp = sm(pnoise(28, nB, 1.8, kmin=2.0), 0.48, 0.90); lt = lt*(1 - 0.20*damp[..., None])
gst = sm(pnoise(30, nB, 1.7, kx=1.0, ky=6.0, kmin=3.0), 0.55, 0.95)
lt = lt*(1 - 0.16*gst[..., None]) + col((84, 78, 68))*0.16*gst[..., None]
# hairline cracks and pinholes in the lime body (albedo)
img, hh = layered(~lime, grain, lt, img, mort, hb, texel_scale=2)
img = np.where((lcracks | lholes)[..., None], img*0.70, img)
hh = np.where(lcracks, hh - 0.14, hh)
hh = np.where(lholes, np.minimum(hb, hh), hh)
# extra dark wet fringe at the torn lime edge — damp but matte, not a glossy lip
din = pdist(~lime); rim = (~lime) & (din < 4.0)
img = np.where(rim[..., None], img*(0.74 + 0.12*(din/4.0)[..., None]), img)
s_ = sm(pnoise(15, nB, 1.7, kx=1.0, ky=6.0, kmin=2.5), 0.58, 0.95); img = img*(1 - 0.12*s_[..., None]) + col((44, 38, 34))*0.12*s_[..., None]
save("brick", img)
bare = bare*(1 - 0.12*s_[..., None]) + col((44, 38, 34))*0.12*s_[..., None]; save("brick_bare", bare)
save_normal("brick_n", hh, 6.5, res=1024)
lime_rough = 0.90 + 0.08*grain - 0.15*damp
rb = np.where(lime, lime_rough, brick_rough)
save_rough("brick_r", np.where(rim, rb - 0.07, rb), res=1024)
save_rough("brick_bare_r", brick_rough, res=1024)
# ---------------- plaster (M10): 1024 px over 4 m. Weathered lime render with large spalls exposing salmon brick (true scale) and a
# dark rim at the break, vertical runoff streaks, damp clouds. Tones (ref zones, compare/mat/wall_map.md):
#   A cream (iso W gable / fs W4 upper)            plaster_d  cream, heavy spalls (fs W4 / lw NW gable: big brick-showing areas)
#   B grey-beige half-timber infill (lw row)       C warm tan infill (iso east row)
def plaster(name, base, seed, cover, dirt=0.3, streaks=0.45, n=1152, tile=4.0):
    """cover = fraction of the map that is EXPOSED BRICK. Lime is a dirty wet film with frayed edges."""
    tone = pnoise(seed, n, 2.4, kmin=1.0); mott = pnoise(seed + 1, n, 1.6, kmin=3.0); grain = pnoise(seed + 2, n, 0.4, kmin=40.0)
    lum = 1.0 + 0.10*(tone - 0.5) + 0.08*(mott - 0.5) + 0.05*(grain - 0.5)
    img = col(base)[None, None]*lum[..., None]
    g = sm(pnoise(seed + 3, n, 1.7, kx=1.0, ky=7.0, kmin=4.0), 0.5, 0.95)
    img = img*(1 - streaks*g[..., None]) + col((64, 58, 50))*streaks*g[..., None]
    dc = sm(pnoise(seed + 5, n, 2.0, kmin=1.5), 0.45, 0.90); img = img*(1 - dirt*dc[..., None])
    sp = 0.78*pnoise(seed + 6, n, 2.6, kmin=1.2) + 0.22*pnoise(seed + 7, n, 1.5, kmin=6.0)
    thr = np.quantile(sp, 1 - cover)
    brick_m = sp > thr   # v2 polarity: high spall = exposed brick
    lime0 = ~brick_m
    lime_m, lcracks, lholes = tear_lime(lime0, seed + 10, px=4.4)
    m = ~lime_m
    br, bm, bh, brick_rough = brick_field(n, tile, seed + 8)
    br *= (0.88 + 0.16*pnoise(seed + 9, n, 1.5, kmin=3.0))[..., None]
    img, h = layered(m, grain, img, br, bm, bh)
    img = np.where((lcracks | lholes)[..., None], img*0.70, img)
    h = np.where(lcracks, h - 0.14, h)
    h = np.where(lholes, np.minimum(bh, h), h)
    din = pdist(m); rim = (~m) & (din < 4.0)
    img = np.where(rim[..., None], img*(0.74 + 0.12*(din/4.0)[..., None]), img)
    save(name, img); save_normal(name + "_n", h, 5.2, res=PLT["normal_res"])
    damp = sm(pnoise(seed + 5, n, 2.0, kmin=1.5), 0.45, 0.90)
    lime_rough = 0.89 + 0.08*grain - 0.15*damp
    rp = np.where(lime_m, lime_rough, brick_rough)
    rp = np.where(rim, rp - 0.07, rp)
    save_rough(name + "_r", rp, res=PLT["normal_res"])
# gap #12: fresh broken section of the lime coat (break edges of the skin holes / residue sheets): paler, no spalls, 1 m tile
n = 256; g1 = pnoise(541, n, 0.5, kmin=30.0); g2 = pnoise(542, n, 1.6, kmin=3.0)
g3 = sm(pnoise(543, n, 1.8, kmin=2.0), 0.45, 0.9)   # M12b: aged wet grey-white section, light grime
save("plaster_edge", col(tuple(PLT["edge_rgb"]))[None, None]*(0.90 + 0.08*g1 + 0.06*g2 - 0.10*g3)[..., None])
plaster("plaster",   (146, 140, 128), 501, 0.72, dirt=0.38, streaks=0.50)
plaster("plaster_b", (138, 132, 120), 511, 0.70, dirt=0.34, streaks=0.48)
plaster("plaster_c", (142, 134, 122), 521, 0.68, dirt=0.34, streaks=0.48)
plaster("plaster_d", (150, 144, 132), 531, 0.78, dirt=0.32, streaks=0.44, n=2304, tile=8.0)
# ---------------- timber (M10): weathered grey-brown oak, ref lw row / iso (82,77,71)-(115,106,97): lighter + greyer than before
n = 512; gr = pnoise(8, n, 1.2, kx=10.0, ky=1.0, kmin=2.0); fine = pnoise(9, n, 0.6, kx=12.0, ky=1.0, kmin=10.0)
img = col((78, 68, 58))*(0.7 + 0.3*gr[..., None] + 0.14*fine[..., None])
sil = pnoise(10, n, 2.0, kmin=1.0); img = img*(1 - 0.4*sil[..., None]) + col((96, 90, 82))*0.4*sil[..., None]   # silvering
img = np.where((fine < 0.1)[..., None], img*0.55, img); save("timber", img)
# ---------------- window frames (gap #11): pale weathered painted oak (ref cross windows: light grey-cream casings / bars ~(176,170,160)),
# 256 px over 1 m, grain along u, flaking paint showing grey wood, grime
n = 256; gr = pnoise(61, n, 1.2, kx=10.0, ky=1.0, kmin=2.0); fl = pnoise(62, n, 1.8, kmin=3.0); gm = pnoise(63, n, 1.6, kmin=1.5)
img = col((178, 172, 161))*(0.9 + 0.1*gr[..., None]); peel = sm(fl, 0.72, 0.8)
img = img*(1 - peel[..., None]) + col((118, 110, 98))*(0.85 + 0.3*gr[..., None])*peel[..., None]
img *= (0.88 + 0.12*gm)[..., None]; save("wframe", img)
# ---------------- cobbles (gap #7): rounded granite setts in staggered rows like the reference plaza (rows 0.5 m, setts 0.35-0.7 m;
# the ref draws them ~0.8 m, kept smaller for street level), domed tops, dark mossy joints. 512 px over 4 m, periodic.
rng = np.random.default_rng(10); N = 512; R = 8; rh = N//R
sid = np.zeros((N, N), int); dist = np.zeros((N, N)); k = 0
for r in range(R):
    m = int(rng.integers(7, 10)); w = rng.random(m) + 0.7; cuts = np.concatenate([[0], np.cumsum(w)/w.sum()*N]).round().astype(int)
    off = int(rng.integers(0, N)); ys = slice(r*rh, (r + 1)*rh); xr = (np.arange(N) - off) % N
    idx = np.clip(np.searchsorted(cuts, xr, side="right") - 1, 0, m - 1)
    dx = np.minimum(xr - cuts[idx], cuts[idx + 1] - 1 - xr).astype(float)
    t0 = rng.uniform(0, 7, m)[idx]; t1 = rng.uniform(0, 7, m)[idx]; rc = rng.uniform(8, 18, m)[idx]   # per-sett ragged top/bottom + corner radius
    yl = np.arange(rh)[:, None].astype(float); dy = np.minimum(yl - t0[None, :], rh - 1 - t1[None, :] - yl)
    ex, ey = np.maximum(rc[None, :] - dx[None, :], 0), np.maximum(rc[None, :] - dy, 0)
    dist[ys] = np.where((ex > 0) & (ey > 0), rc[None, :] - np.hypot(ex, ey), np.minimum(dx[None, :], dy))
    sid[ys] = (k + idx)[None, :]; k += m
dist += (pnoise(14, N, 1.2, kmin=12.0) - 0.5)*5.0                                       # irregular, chipped outlines
tint = 0.88 + 0.2*rng.random(k); hue = rng.random((k, 3))
dome = np.clip(dist/14.0, 0, 1); joint = dist < 2.0
img = (col((122, 119, 114))[None, None] + (hue[sid] - 0.5)*0.012)*tint[sid][..., None]*(0.84 + 0.22*pnoise(11, N, 1.6, kmin=3.0)[..., None])
img *= (0.88 + 0.14*dome)[..., None]
mz = sm(pnoise(12, N, 2.0, kmin=1.5), 0.4, 0.8)*sm(2.6 - np.clip(dist, 0, 2.6), 0.0, 1.5)
img = np.where(joint[..., None], col((84, 80, 74))*(0.8 + 0.3*pnoise(13, N, 0.6, kmin=20)[..., None]), img)
img = img*(1 - 0.75*mz[..., None]) + col((60, 70, 38))*0.75*mz[..., None]; save("cobble", img)
save_normal("cobble_n", np.sqrt(np.clip(dist/12.0, 0, 1)), 4.0)
# ---------------- stair stone (gap #9): 512 px over 2 m, 5 rows of 0.4 m. build.py/geom.stair maps ONE row per tread (row bottom =
# front nosing) and ONE row per riser (row top = under the nosing, row bottom = grime corner) via per-step UV frames, so the pattern
# follows each step instead of world-tiling across steps. Subtle per-slab tone (+-4 %), fine dark joints, worn rounded nosings
# (lighter + normal-map roll-off), grime at the back of each tread and the foot of each riser, moss in joints and corners.
def stair_rows(seed, base, slab_var, slabs=(2, 4)):
    rng2 = np.random.default_rng(seed); sid2 = np.zeros((512, 512), int); dj = np.full((512, 512), 99.0); vy = np.zeros((512, 512)); k = 0
    for r in range(5):
        y0, y1 = r*512//5, (r + 1)*512//5; m = int(rng2.integers(slabs[0], slabs[1] + 1)); w = rng2.random(m) + 0.6
        cuts = np.concatenate([[0], np.cumsum(w)/w.sum()*512]).round().astype(int); off = int(rng2.integers(0, 512)); xr = (np.arange(512) - off) % 512
        idx = np.clip(np.searchsorted(cuts, xr, side="right") - 1, 0, m - 1); dx = np.minimum(xr - cuts[idx], cuts[idx + 1] - 1 - xr)
        sid2[y0:y1] = (k + idx)[None, :]; k += m; dj[y0:y1] = dx[None, :]
        vy[y0:y1] = ((np.arange(y1 - y0) + 0.5)/(y1 - y0))[:, None]   # 0 = row top (back of tread / top of riser), 1 = row bottom
    tone = 1 + slab_var*(rng2.random(k)*2 - 1); rowt = 1 + 0.025*(rng2.random(5)*2 - 1)
    img = col(base)[None, None]*tone[sid2][..., None]*np.repeat(rowt, 512//5 + 1)[:512][:, None, None]
    img *= (0.93 + 0.12*pnoise(seed + 1, 512, 1.5, kmin=3.0)[..., None])*(0.91 + 0.13*pnoise(seed + 2, 512, 1.4, kmin=2.0)[..., None])
    return img, sid2, dj, vy
img, sid2, dj, vy = stair_rows(30, (122, 116, 108), 0.04)
nose = sm(vy, 0.86, 0.97); back = 1 - sm(vy, 0.0, 0.14)
wear = sm(pnoise(33, 512, 1.2, kmin=4.0), 0.55, 0.9)*(1 - back)
img = img*(1 + 0.03*nose - 0.15*back)[..., None]; img = img*(1 - 0.12*wear[..., None]) + col((150, 144, 134))*0.12*wear[..., None]
chip = sm(pnoise(36, 512, 1.0, kmin=10.0), 0.75, 0.9)*sm(vy, 0.93, 1.0); img = img*(1 - 0.2*chip[..., None])   # chipped nosings
jl = sm(2.2 - dj, 0.0, 1.4); img = img*(1 - 0.55*jl[..., None]) + col((58, 55, 50))*0.55*jl[..., None]
mz = sm(pnoise(34, 512, 1.8, kmin=2.0), 0.55, 0.85)*np.maximum(dj < 3, back > 0.6); img = img*(1 - 0.6*mz[..., None]) + col((66, 74, 44))*0.6*mz[..., None]
save("stair", img)
h = 1 - 0.8*sm(vy, 0.9, 1.0)**1.5 - 0.5*sm(3.0 - dj, 0, 2.5) + 0.08*pnoise(35, 512, 1.3, kmin=4.0)
save_normal("stair_n", h, 4.0)
img, sid3, dj3, vy3 = stair_rows(40, (96, 90, 84), 0.035, slabs=(2, 3))
lip = 1 - sm(vy3, 0.0, 0.22); foot = sm(vy3, 0.6, 1.0)
img = img*(1 - 0.18*lip - 0.2*foot)[..., None]
st_ = sm(pnoise(41, 512, 1.6, kx=1.0, ky=5.0, kmin=3.0), 0.55, 0.95); img = img*(1 - 0.2*st_[..., None]) + col((60, 56, 50))*0.2*st_[..., None]
jl = sm(2.2 - dj3, 0.0, 1.4); img = img*(1 - 0.5*jl[..., None]) + col((52, 49, 44))*0.5*jl[..., None]
mz = sm(pnoise(42, 512, 1.8, kmin=2.0), 0.5, 0.85)*np.maximum(foot > 0.8, dj3 < 3); img = img*(1 - 0.55*mz[..., None]) + col((60, 70, 40))*0.55*mz[..., None]
save("stair_riser", img); save_normal("stair_riser_n", 1 - 0.5*sm(3.0 - dj3, 0, 2.5) + 0.12*pnoise(43, 512, 1.3, kmin=4.0), 3.0)
bid, mort, d = blocks(512, 8, 4, 2, 44); pb = per_block(bid, 45)
img = col((112, 106, 98))*(0.95 + 0.08*pb)*(0.92 + 0.14*pnoise(46, 512, 1.5, kmin=3.0)[..., None])
img[mort] = col((70, 66, 60)); save("stair_side", img); save_normal("stair_side_n", np.clip(d/4.0, 0, 1) + 0.1*pnoise(47, 512, 1.2, kmin=6.0), 2.5)
# ---------------- iron (rust), glass (dirty), soil
r = sm(pnoise(13, N, 1.5, kmin=3.0), 0.55, 0.9); st_ = sm(pnoise(17, N, 1.5, ky=6, kmin=3), 0.6, 0.95)
img = col((36, 34, 33))*(0.8 + 0.4*pnoise(18, N, 0.5, kmin=20)[..., None]); rc = col((112, 54, 24))*(0.7 + 0.5*pnoise(19, N, 0.8, kmin=8)[..., None])
m = np.clip(r + 0.4*st_, 0, 1)[..., None]*0.35; save("iron", img*(1 - m) + rc*m)   # gap #7: ref gate is dark grey, little rust
g = pnoise(20, N, 2.0, kmin=1.0); save("glass", col((40, 48, 52))[None, None]*(0.65 + 0.5*g[..., None]) + col((50, 45, 35))*0.3*sm(pnoise(21, N, 1.4, kmin=3), 0.5, 0.9)[..., None])
# Transparent glass only: pale low-saturation grey-green, slight dirt. Original glass.png remains unchanged for blind panels.
clear = col((184,204,197))[None,None,:]*(.98 + .025*g[...,None])
clear -= sm(pnoise(21,N,1.4,kmin=3),.5,.9)[...,None]*col((10,10,8))*.35
save("glass_clear",clear)
# soil (gap #7): the platform's flanks in the ref are layered rock / packed earth with embedded stones, not plain soil.
# 512 px over 6 m (vertical faces: image rows = height), periodic warped strata.
strata = pnoise(22, N, 1.6, kx=3.0, ky=1.0, kmin=2.5)                                  # horizontal rock lenses (kx>1: long in x)
stones = pnoise(29, N, 1.3, kmin=7.0)
earth = col((122, 106, 86))*(0.78 + 0.3*pnoise(25, N, 1.6, kmin=2.0)[..., None]); rock = col((134, 127, 116))*(0.72 + 0.34*pnoise(26, N, 1.4, kmin=3.0)[..., None])
rk = np.clip(sm(strata, 0.45, 0.62) + sm(stones, 0.74, 0.8), 0, 1)[..., None]; img_e = sm(stones, 0.7, 0.74) - sm(stones, 0.74, 0.78); img = earth*(1 - rk) + rock*rk
cr = sm(pnoise(27, N, 0.9, kx=3.0, ky=1.0, kmin=6.0), 0.84, 0.95); img *= (1 - 0.4*cr - 0.35*np.clip(img_e, 0, 1))[..., None]
band = rk[..., 0]
save("soil", img); save_normal("soil_n", 0.6*band + 0.4*pnoise(28, N, 1.3, kmin=4.0) - 0.5*cr, 6.0)
# ---------------- decals (RGBA)
D = 512; v = (1 - np.arange(D)/(D - 1))[:, None].repeat(D, 1)   # v = 1 at the top row of the image (= top of the quad)
st_ = pnoise(30, D, 1.5, kx=1.0, ky=9.0, kmin=2.0)                  # periodic in u (decals tile horizontally)
a = sm(st_, 0.3, 0.85)*(v**1.3)*0.85 + 0.12*v**3
save("decal_streak", col((36, 33, 29))[None, None]*(0.8 + 0.4*pnoise(31, D, 1.0, kmin=6)[..., None]), np.clip(a, 0, 0.9))
gn = pnoise(32, D, 1.6, ky=3.0, kmin=2)
colonies = pnoise(33, D, 1.8, kmin=3)
flecks = pnoise(36, D, 0.75, kmin=15)
# Rising damp follows an irregular tide line. Porous growth breaks up at the top.
tide = 0.29 + 0.55*gn[-1:]
damp = sm(tide - v + 0.19*(gn - 0.5), 0, 0.33)
mo = sm(colonies + 0.28*damp - 0.30*v, 0.59, 0.96) * sm(flecks, 0.26, 0.75)
a = np.clip(0.32*damp + 0.55*mo + 0.16*(1 - v)**4, 0, 0.79)
c = col((48, 43, 34))*(0.76 + 0.38*gn[..., None])
c = c*(1 - mo[..., None]) + col((100, 109, 56))*(0.76 + 0.36*flecks[..., None])*mo[..., None]
save("decal_grime", c, a)
def crack_decal(seed):
    rng = np.random.default_rng(seed); im = Image.new("L", (D, D), 0); dr = ImageDraw.Draw(im)
    def walk(x, y, ang, L, w, depth):
        for _ in range(int(L)):
            ang += rng.normal(0, 0.35); nx, ny = x + 6*np.cos(ang), y + 6*np.sin(ang)
            dr.line([(x, y), (nx, ny)], fill=230, width=max(1, int(w))); x, y = nx, ny; w = max(1.0, w*0.985)
            if depth < 2 and rng.random() < 0.05: walk(x, y, ang + rng.choice([-1, 1])*rng.uniform(0.5, 1.1), L*0.45, w*0.7, depth + 1)
            if not (8 < x < D - 8 and 8 < y < D - 8): break
    for _ in range(3): walk(rng.uniform(150, 360), rng.uniform(30, 80), np.pi/2 + rng.normal(0, 0.5), 70, 4.0, 0)
    sp = Image.new("L", (D, D), 0); ds = ImageDraw.Draw(sp)
    for _ in range(4):   # spalled / missing stone pockets
        cx, cy_ = rng.uniform(80, 430), rng.uniform(80, 430); r0 = rng.uniform(18, 46)
        ds.polygon([(cx + r0*rng.uniform(0.6, 1.2)*np.cos(t), cy_ + r0*rng.uniform(0.6, 1.2)*np.sin(t)) for t in np.linspace(0, 2*np.pi, 9)[:-1]], fill=200)
    ck = np.asarray(im.filter(ImageFilter.GaussianBlur(0.8)), float)/255; spa = np.asarray(sp.filter(ImageFilter.GaussianBlur(1.5)), float)/255
    edge = np.clip(np.hypot(*np.gradient(spa))*6, 0, 1)
    a = np.clip(np.maximum(ck*0.95, spa*0.55) + edge*0.3, 0, 0.95)
    c = col((30, 28, 25))*(1 - spa[..., None]) + col((58, 54, 48))*spa[..., None]*(0.7 + 0.6*pnoise(34, D, 1.0, kmin=8)[..., None])
    return c, a
c, a = crack_decal(35); save("decal_crack", c, a)
# lath: plaster fallen off in an irregular patch -> riven oak laths (horizontal) with dark gaps, broken plaster lip around it
yy, xx = np.mgrid[0:D, 0:D]/(D - 1.0); rr = np.hypot(xx - 0.5, (yy - 0.5)*1.1)
blob = rr + 0.22*(pnoise(36, D, 1.8, kmin=2.0) - 0.5); inner = sm(-blob, -0.40, -0.36); lip = sm(-blob, -0.46, -0.40) - inner
lath = (np.arange(D)[:, None] % 24 < 17).repeat(D, 1).astype(float); lc = col((96, 74, 52))*(0.7 + 0.5*pnoise(37, D, 1.0, kx=8, kmin=4)[..., None])
c = lc*lath[..., None] + col((22, 18, 14))*(1 - lath[..., None]); c = c*(1 - lip[..., None]) + col((150, 144, 130))*lip[..., None]
save("decal_lath", c, np.clip(inner + lip*0.9, 0, 1))
print("textures ->", OUT, sorted(os.listdir(OUT)))
