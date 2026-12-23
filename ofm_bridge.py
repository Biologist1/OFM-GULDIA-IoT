"""Start from the GULDIA directory: bash /path/to/OFM-GULDIA-IoT/start_ofm.sh
The camera stays local. Only the scripted quality hint enters the voice turn.
"""
import asyncio
import base64
import json
import os
import sqlite3
import time
from contextlib import closing
from ofm_pilot import measure
from pathlib import Path

from ofm_camera import fetch_frame
from ofm_quality import assess


def snapshot():
    trial = {}
    db = os.getenv("OFM_TRIAL_DB")
    if db:
        frames = []
        def read():
            frames.append(fetch_frame())
            return frames[0]
        start = time.perf_counter_ns()
        trial = measure(db, os.environ["OFM_SCENE"], os.environ["OFM_CONDITION"], read, "live")
        trial["_start"] = start
        data = frames[0]
    else:
        data = fetch_frame()
        hint = assess(data)
        trial = {"action": hint.action, "feedback": hint.feedback}
    mime = "image/png" if data.startswith(b"\x89PNG") else "image/jpeg"
    return {**trial, "image": "data:" + mime + ";base64," + base64.b64encode(data).decode()}


async def start_turn(browser, gemini):
    try:
        decision = await asyncio.wait_for(asyncio.to_thread(snapshot), timeout=8)
    except (OSError, ValueError, RuntimeError, TimeoutError, asyncio.TimeoutError):
        decision = {"action": "abstain", "image": None,
                    "feedback": "Kameradan görüntü alamadım. Bağlantıyı kontrol edip oturumu yeniden başlat."}
    start = decision.pop("_start", None)
    await browser.send_json({"ofm": decision})
    prompt = ("Mikroskop oturumunu başlat. Sadece şu Türkçe ifadeyi seslendir ve bekle. "
              "Görüntüye ilişkin ek yorum yapma. " + decision["feedback"])
    turn = {"role": "user", "parts": [{"text": prompt}]}
    await gemini.send(json.dumps({"clientContent": {"turns": [turn], "turnComplete": True}}))

    if start is not None:
        return (os.environ["OFM_TRIAL_DB"], decision["trial_id"], start)


def record_first_audio(ticket, event):
    if ticket is None:
        return None
    sc = event.get("serverContent", {})
    for part in sc.get("modelTurn", {}).get("parts", []):
        chunk = part.get("inlineData", {})
        if chunk.get("data") and chunk.get("mimeType", "").startswith("audio/"):
            path, key, start = ticket
            elapsed = (time.perf_counter_ns() - start) / 1e6
            with closing(sqlite3.connect(path, timeout=0.25)) as db, db:
                db.execute("""CREATE TABLE IF NOT EXISTS ofm_audio_v1 (
                    trial_id TEXT PRIMARY KEY, first_packet_ms REAL NOT NULL)""")
                db.execute("INSERT OR IGNORE INTO ofm_audio_v1 VALUES (?, ?)", (key, elapsed))
            return None
    return None if sc.get("turnComplete") or sc.get("interrupted") else ticket


def once(source, old, new):
    if source.count(old) != 1:
        raise ValueError("Unsupported GULDIA version: " + old[:40])
    return source.replace(old, new, 1)


def build(server, page):
    begin = "            # BIOLOGY_GREETING_V1"
    end = "            async def send_audio():"
    if server.count(begin) != 1 or server.count(end) != 1:
        raise ValueError("Missing unique GULDIA greeting")
    span = server[server.index(begin):server.index(end, server.index(begin))]
    server = once(server, span, "            from ofm_bridge import start_turn, record_first_audio\n"
                  "            ofm_ticket = await start_turn(browser, gemini)\n\n")
    marker = "            async def receive_audio():"
    server = once(server, marker, marker + "\n                nonlocal ofm_ticket")
    marker = "                    data = json.loads(message)"
    server = once(server, marker, marker + "\n                    if ofm_ticket is not None:\n"
                  "                        ofm_ticket = record_first_audio(ofm_ticket, data)")
    server = once(server, 'Path("guldia_live_v1.html")', 'Path("guldia_ofm.html")')
    page = once(page, '<img src="/microscope-image"',
                '<p id="ofmHint" role="status"></p><img id="ofmFrame" hidden alt="OFM"')
    marker = "const data = JSON.parse(event.data);"
    page = once(page, marker, marker + """
            if (data.ofm) {
                const frame = document.getElementById("ofmFrame");
                frame.hidden = !data.ofm.image;
                if (data.ofm.image) frame.src = data.ofm.image;
                else frame.removeAttribute("src");
                document.getElementById("ofmHint").textContent = data.ofm.feedback;
                return;
            }""")
    page = once(page, "ws = new WebSocket(",
                'document.getElementById("ofmFrame").hidden = true;\n'
                '        document.getElementById("ofmHint").textContent = "Yeni kare bekleniyor…";\n'
                '        ws = new WebSocket(')
    compile(server, "guldia_ofm.py", "exec")
    return server, page


if __name__ == "__main__":
    if not os.getenv("OFM_SNAPSHOT_URL"):
        raise SystemExit("Set OFM_SNAPSHOT_URL to the trusted single-frame camera endpoint.")
    if os.getenv("OFM_TRIAL_DB") and (not os.getenv("OFM_SCENE") or
            os.getenv("OFM_CONDITION") not in ("clear", "dark", "blur")):
        raise SystemExit("Set anonymous OFM_SCENE and OFM_CONDITION before recording.")
    server, page = build(Path("guldia_biology.py").read_text(encoding="utf-8"),
                         Path("guldia_live_v1.html").read_text(encoding="utf-8"))
    # Write only to a fresh temporary directory owned by the launcher.
    output = Path(os.environ["OFM_BUILD_DIR"])
    server = once(server, 'Path("guldia_ofm.html")', 'Path(' + repr(str(output / "guldia_ofm.html")) + ')')
    for name, body in (("guldia_ofm.py", server), ("guldia_ofm.html", page)):
        with (output / name).open("x", encoding="utf-8") as handle:
            handle.write(body)
