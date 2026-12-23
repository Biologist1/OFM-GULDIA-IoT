import unittest
from io import BytesIO

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from ofm_quality import assess, Thresholds


def encode(image, fmt="PNG"):
    buf = BytesIO()
    image.save(buf, format=fmt)
    return buf.getvalue()


def pattern():
    image = Image.new("L", (256, 256), 190)
    draw = ImageDraw.Draw(image)
    for i in range(8, 256, 32):
        for j in range(8, 256, 32):
            draw.ellipse((i, j, i+20, j+20), outline=50, width=2)
    return image


class QualityTests(unittest.TestCase):
    def test_formats(self):
        for fmt in ("JPEG", "PNG"):
            self.assertEqual(assess(encode(pattern(), fmt)).action, "interpret")

    def test_blur(self):
        blurred = pattern().filter(ImageFilter.GaussianBlur(3))
        for fmt in ("PNG", "JPEG"):
            self.assertEqual(assess(encode(blurred, fmt)).action, "refocus")

    def test_exposure_priority(self):
        for value, word in [(20, "artır"), (250, "azalt")]:
            decision = assess(encode(Image.new("L", (100, 100), value)))
            self.assertEqual(decision.action, "adjust_light")
            self.assertIn(word, decision.feedback)

    def test_blank_center_with_black_border(self):
        im = Image.new("L", (256, 256), 0)
        ImageDraw.Draw(im).ellipse((1, 1, 255, 255), fill=160)
        self.assertEqual(assess(encode(im)).action, "abstain")

    def test_noise(self):
        noise = np.random.default_rng(13).integers(0, 256, (256, 256), dtype=np.uint8)
        self.assertEqual(assess(encode(Image.fromarray(noise))).action, "abstain")

    def test_ambiguous(self):
        data = encode(pattern())
        score = assess(data).focus
        limits = Thresholds(blur_max=score/2, sharp_min=score*2)
        self.assertEqual(assess(data, limits).action, "abstain")

    def test_validation(self):
        with self.assertRaises(ValueError):
            Thresholds(blur_max=1, sharp_min=0.1)
        with self.assertRaises(ValueError):
            assess(encode(Image.new("L", (8, 8))))
