"""Image-only quality gate for bright-field snapshots. Requires Pillow and NumPy.
Pilot cutoffs must be calibrated on separate OFM fields at fixed resolution.
'interpret' permits observation, it does not identify any biological structure.
"""
from dataclasses import dataclass
from io import BytesIO

import numpy as np
from PIL import Image

from ofm_camera import MAX_BYTES, MAX_PIXELS


@dataclass(frozen=True)
class Thresholds:
    dark: float = 45
    bright: float = 235
    min_contrast: float = 6
    blur_max: float = 0.025
    sharp_min: float = 0.09

    def __post_init__(self):
        if not (0 < self.dark < self.bright < 255 and 0 < self.min_contrast < 128
                and 0 <= self.blur_max < self.sharp_min < 64):
            raise ValueError("Invalid exposure or focus thresholds")


@dataclass(frozen=True)
class Decision:
    action: str
    feedback: str
    brightness: float
    contrast: float
    focus: float


def assess(data: bytes, limits=Thresholds()) -> Decision:
    """Use the central 60% to reduce circular field-border effects."""
    if not data or len(data) > MAX_BYTES:
        raise ValueError("Invalid image size")
    with Image.open(BytesIO(data), formats=("JPEG", "PNG")) as im:
        w, h = im.size
        if (min(w, h) < 64 or w*h > MAX_PIXELS
                or getattr(im, "is_animated", False)):
            raise ValueError("Expected one still image of at least 64x64")
        roi = im.crop((w//5, h//5, w-w//5, h-h//5)).convert("L")
        roi.thumbnail((640, 640), Image.Resampling.LANCZOS)
        if min(roi.size) < 8:
            raise ValueError("Invalid aspect ratio")
    gray = np.asarray(roi, dtype=np.float32)
    brightness = float(gray.mean())
    contrast = float(gray.std())
    # Smooth in floating point to avoid amplifying 8-bit rounding noise.
    tmp = (gray[:, :-2] + 2*gray[:, 1:-1] + gray[:, 2:]) / 4
    smooth = (tmp[:-2] + 2*tmp[1:-1] + tmp[2:]) / 4
    lap = (smooth[:-2, 1:-1] + smooth[2:, 1:-1] + smooth[1:-1, :-2]
           + smooth[1:-1, 2:] - 4*smooth[1:-1, 1:-1])
    focus = float(lap.var()) / max(contrast**2, 1.0)
    if brightness < limits.dark:
        action = "adjust_light"
        feedback = "Görüntü karanlık. Işık kaynağını kontrol edip aydınlatmayı artır ve yeni bir kare al."
    elif brightness > limits.bright:
        action = "adjust_light"
        feedback = "Görüntü çok parlak. Aydınlatmayı azaltıp yeni bir kare al."
    elif contrast < limits.min_contrast or smooth.std() < 0.55 * contrast:
        action = "abstain"
        feedback = "Ayrıntıları güvenilir biçimde seçemiyorum. Örneği görüş alanının merkezine getirip yeni bir kare al."
    elif focus <= limits.blur_max:
        action = "refocus"
        feedback = "Kenarlar belirsiz. İnce odak ayarını küçük adımlarla değiştirip görüntüyü tekrar al."
    elif focus >= limits.sharp_min:
        action = "interpret"
        feedback = "Gözleme geçelim. Görüş alanında hangi sınırları ayırt edebiliyorsun?"
    else:
        action = "abstain"
        feedback = "Netlik konusunda emin değilim. Aynı alanın ikinci bir görüntüsünü al."
    return Decision(action, feedback, brightness, contrast, focus)
