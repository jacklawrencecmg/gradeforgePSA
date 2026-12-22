"""Verify the installed native Pillow binary, independently of app guards."""
import subprocess
import sys

def test_installed_pillow_backport():
    # Run in a child process so an unpatched native crash fails the test.
    code = """
from PIL import Image, ImageMath
a = Image.new("I", (1, 1), -(2**31))
b = Image.new("I", (1, 1), -1)
assert ImageMath.lambda_eval(lambda x: x["a"] / x["b"], a=a, b=b).getpixel((0, 0)) == -(2**31)
assert ImageMath.lambda_eval(lambda x: x["a"] % x["b"], a=a, b=b).getpixel((0, 0)) == 0
a = Image.new("I", (1, 1), 6)
assert ImageMath.lambda_eval(lambda x: x["a"] / 2, a=a).getpixel((0, 0)) == 3
assert ImageMath.lambda_eval(lambda x: x["a"] % 2, a=a).getpixel((0, 0)) == 0
"""
    subprocess.run([sys.executable, "-I", "-c", code], check=True, timeout=30)
