import numpy as np, cv2
from .synth import make_card, lit, add_stain, rounded_mask
from gradeforge.cv.lighting import build_stack
from gradeforge.cv.context import make_ctx
from gradeforge.cv import surface

PPM = 1000 / 63.5


def scene(per_light, card=None, noise=1.0, seed=0):
    base, mask = make_card(lr=(80, 80), tb=(80, 80), border=(30, 30, 30))
    base = card if card is not None else base
    rng = np.random.default_rng(seed)
    imgs = []
    for kw in per_light:
        im = lit(base, **kw).astype(np.float32) + rng.normal(0, noise, base.shape)
        imgs.append(np.clip(im, 0, 255).astype(np.uint8))
    lights = [{"ok": True, "role": f"light{i}", "aligned": im, "valid": np.full(mask.shape, 255, np.uint8),
               "residual_shift_px": 0.2, "cc": 0.99} for i, im in enumerate(imgs[1:], 1)]
    stack = build_stack(imgs[0], mask, lights, PPM)
    ctx = make_ctx(imgs[0], mask, (30, 128, 128), PPM, PPM, True)
    return ctx, stack, imgs, mask


def run(ctx, stack, side="front"):
    ring = surface.build_ring(ctx.mask, {"left_px": 80, "right_px": 80, "top_px": 80, "bottom_px": 80}, ctx.ppm)
    resid = []
    for k in range(stack.count):
        lab = cv2.cvtColor(stack_img(stack, k, ctx), cv2.COLOR_BGR2LAB).astype(np.float32)
        resid.append(surface._ring_resid(lab, ring, ctx.ppm))
    f, masks = surface.detect_ring(ctx, ring, stack, side, resid)
    f += surface.detect_differential(ctx, stack, side, masks[0])
    return f


_IMGS = {}
def stack_img(stack, k, ctx):
    return _IMGS[id(stack)][k]


def go(per_light, **kw):
    ctx, stack, imgs, _ = scene(per_light, **kw)
    _IMGS[id(stack)] = imgs
    return run(ctx, stack), stack


def test_clean_two_lights_no_findings():
    f, _ = go([dict(ramp=(0.1, 0)), dict(ramp=(-0.1, 0))])
    assert [x for x in f if x["classification"].startswith("physical")] == []


def test_stain_in_border_is_albedo():
    base, mask = make_card(lr=(80, 80), tb=(80, 80), border=(30, 30, 30))
    base = add_stain(base, 40, 700, 25, 25, color=(60, 120, 170), strength=0.9)
    f, _ = go([dict(), dict(ramp=(0.05, 0))], card=base)
    st = [x for x in f if x["category"] in ("surface_stain", "surface_spot")]
    assert st and st[0]["classification"] == "physical_probable_albedo"


def test_stain_single_image_is_indeterminate():
    base, mask = make_card(lr=(80, 80), tb=(80, 80), border=(30, 30, 30))
    base = add_stain(base, 40, 700, 25, 25, color=(60, 120, 170), strength=0.9)
    f, _ = go([dict()], card=base)
    st = [x for x in f if x["category"] in ("surface_stain", "surface_spot")]
    assert st and all(x["classification"] == "indeterminate_single_image" for x in st)


def test_scratch_visible_only_by_differential():
    sc = ((300, 600), (700, 640), 40, 3)
    f, _ = go([dict(scratch=sc), dict(scratch=((300, 600), (700, 640), -25, 3)), dict()])
    rl = [x for x in f if x["category"] == "surface_relief_line"]
    assert rl and rl[0]["classification"] == "physical_probable_relief"


def test_dent_dipole():
    f, _ = go([dict(dent=(500, 700, 25, 60, 1)), dict(dent=(500, 700, 25, 60, -1))])
    assert any(x["category"] == "surface_relief_dipole" for x in f)


def test_sub_resolution_scratch_not_called_physical():
    ctx, stack, imgs, _ = scene([dict(scratch=((300, 600), (700, 640), 40, 1)), dict()])
    ctx.src_ppm = ctx.ppm * 0.25   # photo resolves only 1/4 of canvas detail
    _IMGS[id(stack)] = imgs
    f = run(ctx, stack)
    assert all(not x["classification"].startswith("physical") for x in f if x["category"] == "surface_relief_line")


def test_glare_findings():
    base, mask = make_card(lr=(80, 80), tb=(80, 80))
    im0 = base.copy(); cv2.circle(im0, (500, 700), 80, (255, 255, 255), -1)
    ctx, stack, imgs, _ = scene([dict(), dict()])
    g = surface.glare_findings(ctx, stack, [im0, base], "front")
    assert g and g[0]["classification"] == "artifact_glare"


def test_flatfield_envelope_tracks_full_resolution_near_borders():
    import cv2
    from gradeforge.cv.prep import flatfield, luminance
    from tests import synth

    card, mask = synth.textured_side(8)
    lum = luminance(synth.lit(card, ramp=(.24, -.15)))
    valid = (mask > 0).astype(np.float32)
    sigma = .12 * mask.shape[1]
    expected = (cv2.GaussianBlur(lum * valid, (0, 0), sigma) /
                (cv2.GaussianBlur(valid, (0, 0), sigma) + 1e-6))
    _, actual = flatfield(lum, mask, sigma)
    assert np.max(np.abs(expected - actual)[mask > 0]) < .5


def test_gloss_patch_visible_only_in_an_alternate_light():
    ctx, stack, _, mask = scene([{}, dict(gloss=(500, 600, 90, 90, 42)), {}])
    findings = surface.detect_differential(ctx, stack, "front", np.zeros_like(mask))
    patches = [f for f in findings if f["category"] == "surface_gloss_variation"]
    assert len(patches) == 1
    x, y, w, h = patches[0]["box"]
    assert x < 500 < x + w and y < 600 < y + h
    assert [v["role"] for v in patches[0]["support"]["per_image"] if v["present"]] == ["light1"]


def test_periodic_banding_uses_each_light_and_reports_the_correct_axis():
    ctx, _, images, mask = scene([{}, {}, {}])
    # Opposing lights cancel in the median. The primary has no bands.
    wave = np.sin(2 * np.pi * np.arange(mask.shape[0]) / 53)[:, None, None] * 24
    for k, direction in [(1, 1), (2, -1)]:
        images[k] = np.clip(images[k] + direction * wave, 0, 255).astype(np.uint8)
    for primary, first, second in [(0, 1, 2), (1, 0, 2), (2, 0, 1)]:
        lights = [dict(role=f"light{i}", ok=True, aligned=images[i],
                       valid=np.full(mask.shape, 255, np.uint8)) for i in (first, second)]
        stack = build_stack(images[primary], mask, lights, PPM)
        findings = surface.detect_differential(ctx, stack, "front", np.zeros_like(mask))
        assert not any(f["category"] == "surface_gloss_variation" for f in findings)
        bands = [f for f in findings if f["category"] == "surface_periodic_banding"]
        assert len(bands) == 1
        measurements = bands[0]["measurements"]
        assert measurements["orientation"] == "horizontal bands"
        assert abs(measurements["period_mm"] - 53 / PPM) < .1
        support = bands[0]["support"]["per_image"]
        assert [v["present"] for v in support] == [i != 0 for i in (primary, first, second)]
        assert min(v["signed"] for v in support) < 0 < max(v["signed"] for v in support)


def test_banding_needs_two_usable_profiles():
    ctx, stack, _, mask = scene([{}, {}, {}])
    stack.valid[1][:] = 0
    stack.valid[2][:] = 0
    evaluated = set()
    assert not surface._banding(ctx, stack, "front", mask > 0, 1, evaluated=evaluated)
    assert "surface_periodic_banding" not in evaluated
