"""Build an offline browser simulation. No private CAMIID sources embedded."""
import json
import sys
from pathlib import Path
from ofm_camiid import example, frame_info, ImageFilter


def export(target):
    frame = example()
    images = dict(original=frame_info(frame),
                  blurred=frame_info(frame.filter(ImageFilter.GaussianBlur(4))))
    page = Path(__file__).with_name("camiid_view.html").read_text(encoding="utf8")
    html = page.replace("__MODE__", "offline").replace("/*DATA*/null", json.dumps(images))
    with Path(target).open("x", encoding="utf8") as out:
        out.write(html)


if __name__ == "__main__":
    export(sys.argv[1])
