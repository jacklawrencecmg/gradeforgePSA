"""Exercise ordinary inputs only. Never run the vulnerable overflow case."""
import operator

import PIL
from PIL import Image, ImageMath
import pytest

import gradeforge


@pytest.mark.parametrize("operation", [operator.truediv, operator.mod])
def test_imagemath_integer_guard(operation):
    sample = Image.new("I", (1, 1), 6)

    def evaluate():
        return ImageMath.lambda_eval(lambda args: operation(args["sample"], 2), sample=sample)

    if tuple(map(int, PIL.__version__.split(".")[:3])) <= (13, 0, 0):
        with pytest.raises(TypeError, match="bad operand type"):
            evaluate()
    else:
        assert evaluate().getpixel((0, 0)) == operation(6, 2)

    # Other ImageMath operations remain available.
    result = ImageMath.lambda_eval(lambda args: args["sample"] + 2, sample=sample)
    assert result.getpixel((0, 0)) == 8
