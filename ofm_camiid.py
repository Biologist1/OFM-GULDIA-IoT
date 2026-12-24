"""OFM extension for a locally installed, trusted CAMIID v20.1.
Run from the CAMIID source directory:
python /path/to/ofm_camiid.py [--integrated] [--camera]
No hardware is contacted unless --camera is explicitly supplied.
"""
import argparse
import base64
import hashlib
import io
import json
import random
import secrets
import sqlite3
import sys
import threading
import time
from contextlib import closing
from pathlib import Path
from types import FunctionType

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from PIL import Image, ImageDraw, ImageFilter
from ofm_camera import fetch_frame
from ofm_quality import assess


def png(im):
    out = io.BytesIO()
    im.save(out, "PNG")
    return out.getvalue()


def example():
    im = Image.new("L", (600, 400), 207)
    draw = ImageDraw.Draw(im)
    rng = random.Random(604)
    for y in range(40, 400, 80):
        for x in range(40, 600, 80):
            if abs(x-300) < 115 and abs(y-200) < 95:
                continue
            u, v = x+rng.randrange(-9, 10), y+rng.randrange(-8, 9)
            draw.ellipse((u-28, v-19, u+28, v+19), fill=184, outline=83, width=3)
            draw.ellipse((u-6, v-5, u+5, v+6), fill=112)
    draw.ellipse((230, 154, 370, 246), fill=174, outline=42, width=4)
    draw.ellipse((279, 188, 312, 213), fill=66)
    return im


def frame_info(im):
    raw = png(im)
    return {"url": "data:image/png;base64,"+base64.b64encode(raw).decode(),
            "sha256": hashlib.sha256(raw).hexdigest()}


def standalone(folder):
    """Load only pinned CAMIID functions without global EMDS assets or API keys."""
    import ast
    import math
    from statistics import mean
    from collections import defaultdict
    import numpy as np
    pins = {
        "camiid_d1_evaluator.py": "06a1b22fa5a37842efe65bd2d9a4ce0cd3480071ba3cb0b67d53f0b17aa27436",
        "camiid_d4_evaluator.py": "05dabd37d5955b5b80b1a5f398b0c88ab019f5a5b1b7bfee6742b37c6d71bee4",
        "camiid_d7.py": "3915f313dea5ccebcde3c38711cff8f0ece07ec0e9b4993731dd0991b135f38e",
        "camiid_d8.py": "986770e2456d3c14662c4687b8d46ab10facd64a23e4bf8affc61fac0f9a4098",
        "camiid_protocol.py": "e23e6c3b187ba0c14a7f010064ad3bbab68baa4b6d30dede64914ef95ea47dbe"
    }
    names = {"new_case", "set_confidence", "empty_codes", "evaluate_d1",
             "polygon_to_mask", "pair_pattern", "analyze_d8", "calibration_metrics", "aggregate"}
    ns = dict(np=np, Image=Image, ImageDraw=ImageDraw, math=math, mean=mean,
              defaultdict=defaultdict)
    for filename, digest in pins.items():
        source = (Path(folder)/filename).read_bytes().replace(b"\r\n", b"\n")
        if hashlib.sha256(source).hexdigest() != digest:
            raise ValueError("Expected original CAMIID v20.1: " + filename)
        tree = ast.parse(source, filename)
        tree.body = [n for n in tree.body if
                     (isinstance(n, ast.FunctionDef) and n.name in names)
                     or (isinstance(n, ast.Assign) and filename == "camiid_protocol.py")]
        exec(compile(tree, filename, "exec"), ns)
    return tuple(ns[k] for k in ("new_case", "set_confidence", "evaluate_d1",
                                  "polygon_to_mask", "pair_pattern", "analyze_d8"))


def native():
    from camiid_protocol import new_case, set_confidence
    from camiid_d1_evaluator import evaluate_d1
    from camiid_d4_evaluator import polygon_to_mask
    from camiid_d7 import pair_pattern
    from camiid_d8 import analyze_d8
    return new_case, set_confidence, evaluate_d1, polygon_to_mask, pair_pattern, analyze_d8


def evaluate(api, state, answers):
    case, confidence, d1, _, compare, analyze = api
    mask = state["mask"]
    h, w = mask.shape
    # Bind the D1 lookup to a per-pair mask. Never mutate the legacy module.
    check = FunctionType(d1.__code__, dict(d1.__globals__, WIDTH=w, HEIGHT=h, MASK=mask))
    rows, hits = [], {}
    for cond, answer in zip(state["order"], answers, strict=True):
        x, y = answer["x"], answer["y"]
        if type(x) is not int or type(y) is not int:
            raise ValueError("Integer coordinates required")
        hits[cond] = check(x, y)["correct"]
        row = case("T07" if cond == "original" else "T08", state["image_id"])
        confidence(row, answer["confidence"])
        row.update(pair_id=state["pair"], condition=cond, point_correct=hits[cond],
                   response_and_confidence_collected=True, student_response=dict(x=x, y=y),
                   stimulus_sha256=state["views"][cond]["sha256"],
                   presentation_index=len(rows)+1, feedback_withheld_until_pair_complete=True)
        rows.append(row)
    pattern = compare(hits["original"], hits["blurred"])
    rows[-1]["pair_comparison"] = {"pair_complete": True, "performance_pattern": pattern}
    return dict(source=state["source"], pair_id=state["pair"], pattern=pattern,
                hits=hits, d8=analyze(rows), cases=rows, reference_verified=False,
                human_review_required=True, validated_diagnosis=False)


def simple_polygon(points):
    """Reject non-adjacent contacts and adjacent backtracking, including the closing edge."""
    p = [(q["x"], q["y"]) for q in points]
    n = len(p)
    if any(type(a) is not int for xy in p for a in xy) or n < 3 or len(set(p)) != n:
        return False

    def cross(a, b, c):
        return (b[0]-a[0])*(c[1]-a[1]) - (b[1]-a[1])*(c[0]-a[0])

    def between(a, b, c):
        return sum((c[k]-a[k])*(c[k]-b[k]) for k in (0, 1)) <= 0

    for i, a in enumerate(p):
        b, e = p[(i+1) % n], p[(i+2) % n]
        if not cross(a, b, e) and not between(a, e, b):
            return False
        for j in range(i+2, n):
            if not i and j == n-1:
                continue
            c, d = p[j], p[(j+1) % n]
            u, v, w, z = cross(a,b,c), cross(a,b,d), cross(c,d,a), cross(c,d,b)
            if (u*v < 0 and w*z < 0 or not u and between(a,b,c)
                    or not v and between(a,b,d) or not w and between(c,d,a)
                    or not z and between(c,d,b)):
                return False
    return True


def install(app, directory, camera=False, *, api=None):
    api = api or native()
    source = "ofm" if camera else "synthetic"
    directory = Path(directory).expanduser()
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = directory / ("camiid_"+source+".sqlite")
    page = Path(__file__).with_name("camiid_view.html").read_text(encoding="utf8")
    states = {}
    lock = threading.Lock()

    def get(key, phase):
        state = states.get(key) if isinstance(key, str) else None
        if not state or time.monotonic() > state["expires"] or state["phase"] != phase:
            raise HTTPException(409, "Oturum değişti. Yeni bir kare al.")
        return state

    def guard(request):
        if request.headers.get("x-ofm") != "1" or request.headers.get("host","").split(":")[0] not in ("localhost","127.0.0.1","testserver"):
            raise HTTPException(403)

    @app.get("/ofm", response_class=HTMLResponse)
    def ui():
        return HTMLResponse(page.replace("__MODE__", source),
                            headers={"Cache-Control":"no-store","X-Frame-Options":"DENY"})

    @app.post("/ofm/capture")
    def capture(request: Request):
        guard(request)
        try:
            if camera:
                with Image.open(io.BytesIO(fetch_frame())) as img:
                    im = img.convert("RGB")
                    im.thumbnail((1280, 960))
            else:
                im = example()
            info = frame_info(im)
            quality = assess(png(im))
        except (OSError, ValueError, RuntimeError):
            raise HTTPException(502, "Kare alınamadı. Kamera adresini kontrol et.")
        if quality.action != "interpret":
            return dict(blocked=True, feedback=quality.feedback, view=info)
        pair = secrets.token_hex(16)
        vs = {"original":info,"blurred":frame_info(im.filter(ImageFilter.GaussianBlur(4)))}
        with lock:
            for k in list(states):
                if states[k]["expires"] < time.monotonic():
                    del states[k]
            if len(states) >= 8:
                del states[next(iter(states))]
            states[pair] = dict(phase="setup", source=source, pair=pair, image_id=info["sha256"],
                                expires=time.monotonic()+1800, views=vs, size=im.size)
        return dict(view=info, pair=pair, source=source)

    @app.post("/ofm/reference")
    def reference(request: Request, body: dict):
        guard(request)
        with lock:
            s = get(body.get("pair"), "setup")
            try:
                points = body["points"]
                if not isinstance(points, list):
                    raise ValueError()
                if body["image"] != s["image_id"] or not 3 <= len(points) <= 150:
                    raise ValueError()
                if not simple_polygon(points):
                    raise HTTPException(422, "Hedef sınırında kesişme veya çakışma var.")
                mask = api[3](points, *s["size"])
                if not 0 < mask.mean() < 0.95:
                    raise ValueError()
            except (KeyError, TypeError, ValueError):
                raise HTTPException(422, "Bu kare için geçerli bir hedef alanı çiz.")
            order = ["original", "blurred"]
            secrets.SystemRandom().shuffle(order)
            if s["views"]["original"]["sha256"] == s["views"]["blurred"]["sha256"]:
                raise HTTPException(422, "İki görüntü aynı. Yeni kare al.")
            s.update(mask=mask, points=points, order=order, phase="answer", answers=[])
            return dict(view=s["views"][order[0]])

    @app.post("/ofm/answer")
    def answer(request: Request, body: dict):
        guard(request)
        with lock:
            s = get(body.get("pair"), "answer")
            n = len(s["answers"])
            current = s["views"][s["order"][n]]
            if body.get("image") != current["sha256"] or body.get("step") != n:
                raise HTTPException(409, "Kare veya sıra uyuşmuyor.")
            reply = {k:body.get(k) for k in ("x","y","confidence")}
            if any(type(reply[k]) is not int or not 0 <= reply[k] < size
                   for k, size in zip(reply, (*s["size"], 101))):
                raise HTTPException(422, "Nokta ve güven puanını kontrol et.")
            if not n:
                s["answers"].append(reply)
                return dict(view=s["views"][s["order"][1]])
            result = evaluate(api, s, s["answers"]+[reply])
            result.update(reference=s["points"], size=s["size"], order=s["order"])
            record = dict(result, reference=s["points"], size=s["size"], order=s["order"],
                          blur_radius=4, completed_utc=time.time())
            with closing(sqlite3.connect(path)) as db, db:
                db.execute("CREATE TABLE IF NOT EXISTS pairs(id TEXT PRIMARY KEY, details TEXT)")
                db.execute("INSERT INTO pairs VALUES (?,?)", (s["pair"], json.dumps(record)))
            del states[s["pair"]]
            return result

    return app


if __name__ == "__main__":
    import uvicorn
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--camera", action="store_true")
    cli.add_argument("--integrated", action="store_true")
    args = cli.parse_args()
    sys.path.insert(0, str(Path.cwd()))
    if args.integrated:
        from guldia_live_v20_1_speech import app
    else:
        app = FastAPI()
    install(app, Path.home()/".ofm-camiid", args.camera,
            api=native() if args.integrated else standalone(Path.cwd()))
    print("http://127.0.0.1:7863/ofm", flush=True)
    uvicorn.run(app, host="127.0.0.1", port=7863)
