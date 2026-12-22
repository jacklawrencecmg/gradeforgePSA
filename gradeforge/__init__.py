"""GemGradeIQ: evidence-based PSA grade ceilings from card photographs."""

__version__ = "0.12.1"


def _guard_pillow_integer_math():
    """Temporary process mitigation for CVE-2026-137940 pending a fixed release."""
    import PIL

    if tuple(map(int, PIL.__version__.split(".")[:3])) <= (13, 0, 0):
        from PIL import _imagingmath

        # ImageMath resolves these operators at call time. Missing operators
        # take Pillow's normal unsupported-operation path before native code.
        for operator in ("div_I", "mod_I"):
            vars(_imagingmath).pop(operator, None)


_guard_pillow_integer_math()
