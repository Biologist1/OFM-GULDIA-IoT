"""Archive synthetic OFM software checks. Run in the repository with Python 3.10+.
Dependencies: numpy, matplotlib, Pillow. Outputs are private, outside the repo.
"""
import csv
import hashlib
import json
import platform
import random
import sqlite3
import subprocess
import sys
import zipfile
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import PIL
from PIL import Image, ImageDraw, ImageFilter
from ofm_pilot import measure
from ofm_report import summarize
from ofm_quality import Thresholds

ROOT = Path(__file__).resolve().parent
SEED = 604


def write_csv(path, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def fixtures(folder):
    """Artificial edge patterns, not biological specimens."""
    folder.mkdir()
    rng = random.Random(SEED)
    paths = {}
    for i in range(5):
        scene = f"S{i+1:02d}"
        img = Image.new("L", (320, 320), 195)
        draw = ImageDraw.Draw(img)
        for x in range(10, 300, 45):
            for y in range(10, 300, 45):
                a, b = x+rng.randint(-5, 5), y+rng.randint(-5, 5)
                draw.ellipse((a, b, a+rng.randint(18, 37), b+rng.randint(18, 37)),
                             outline=rng.randint(20, 95), width=i+1)
        for label, frame in (("clear", img), ("blur", img.filter(ImageFilter.GaussianBlur(3))),
                             ("dark", img.point(lambda v: v*0.15))):
            p = folder / f"{scene}_{label}.png"
            frame.save(p)
            paths[scene, label] = p
    return paths


def charts(folder, raw):
    groups = [[r for r in raw if r["condition"] == c] for c in ("clear", "blur", "dark")]
    names = ["Net", "Bulanık", "Karanlık"]
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.6))
    fig.subplots_adjust(top=.74, bottom=.21, wspace=.35)
    fig.suptitle("Sentetik görüntülerle yazılım kontrolü", fontsize=16, weight="bold")
    for ax, metric, title in zip(axes, ("response_ms", "focus"),
                                 ("Yerel metin yanıt süresi (ms)", "Normalize netlik puanı")):
        for i, g in enumerate(groups):
            v = [r[metric] for r in g]
            ax.scatter(i+np.linspace(-.15, .15, len(v)), v, alpha=.58, color="#17747a")
            ax.hlines(np.median(v), i-.26, i+.26, color="#a43918", lw=3)
        ax.set_xticks(range(3), names)
        ax.set_title(title, pad=12)
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(axis="y", alpha=.18)
    fig.text(.5, .045, "Her koşulda 5 desen × 3 tekrar. Yatay çizgiler medyanı gösterir. Kamera, ağ ve ses dahil değildir.",
             ha="center", fontsize=10)
    fig.savefig(folder/"grafikler.png", dpi=175)
    plt.close(fig)


def main(parent):
    if parent == ROOT or ROOT in parent.parents:
        raise ValueError("Choose an output directory outside the public repository")
    now = datetime.now(timezone.utc)
    out = parent / now.strftime("OFM_GULDIA_synthetic_%Y%m%dT%H%M%SZ")
    out.mkdir(parents=True, exist_ok=False)
    with (out/"tests.log").open("w", encoding="utf-8") as f:
        subprocess.run([sys.executable, "-m", "unittest", "discover", "-v"],
                       cwd=ROOT, stdout=f, stderr=subprocess.STDOUT, check=True)
    db = out/"synthetic.sqlite"
    paths = fixtures(out/"inputs")
    schedule = [(s, c, n) for s, c in paths for n in (1, 2, 3)]
    random.Random(SEED).shuffle(schedule)
    with (out/"events.jsonl").open("w", encoding="utf-8") as f:
        for order, (s, c, n) in enumerate(schedule, 1):
            p = paths[s, c]
            event = measure(db, s, c, p.read_bytes, "synthetic")
            event.update(order=order, repeat=n, image=p.name, condition=c)
            f.write(json.dumps(event, ensure_ascii=False)+"\n")
            f.flush()
    with closing(sqlite3.connect(db)) as con:
        assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        con.row_factory = sqlite3.Row
        raw = [dict(r) for r in con.execute(
            "SELECT * FROM ofm_trials_v1 t JOIN ofm_quality_v1 USING(trial_id) ORDER BY t.rowid")]
    events = [json.loads(line) for line in (out/"events.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(raw) == len(events) == 45
    for r, e in zip(raw, events):
        assert r["trial_id"] == e["trial_id"] and r["source"] == "synthetic"
        r.update({k: e[k] for k in ("order", "repeat", "image")})
    write_csv(out/"trials.csv", raw)
    rows = summarize(db, "synthetic")
    assert all(r["trials"] == 15 and r["scenes"] == 5 for r in rows)
    write_csv(out/"summary.csv", rows)
    charts(out, raw)
    metadata = dict(start_utc=now.isoformat(), seed=SEED, thresholds=vars(Thresholds()),
                    python=platform.python_version(), os=platform.system(), numpy=np.__version__,
                    pillow=PIL.__version__, matplotlib=matplotlib.__version__,
                    source_sha256={p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                                   for p in sorted(ROOT.glob("*.py"))})
    (out/"environment.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    notes = """OFM–GÜLDİA | Sentetik yazılım doğrulaması
Bu arşiv yeni bir çalıştırmaya aittir. Önceki geçici çıktıları içermez.
Tüm zaman damgaları UTC biçimindedir. Türkiye saati UTC+3'tür.

tests.log birim ve entegrasyon testlerinin ham konsol çıktısıdır.
inputs içinde beş yapay geometrik desenin net, bulanık ve karanlık sürümleri vardır.
Bulanıklık için 3 piksel Gauss filtresi, karanlık için 0,15 parlaklık çarpanı kullandım.
Her girdiyi üç kez işledim. 45 deneme, 15 dosya ve 5 temel desen vardır.
Tekrarları bağımsız örnek olarak değerlendirmeyin. Sonuçlar biyolojik doğruluk ölçmez.

trials.csv her denemeyi, events.jsonl yürütme sırasını, synthetic.sqlite kalıcı kayıtları içerir.
trial_id bu dosyaları eşleştirir. summary.csv koşul özetini, grafikler.png süre ve netliği gösterir.
fetch_ms yerel dosya okuma süresidir. response_ms dosya okuma başlangıcından
Türkçe metnin hazır olmasına kadar geçen süredir. Ağ, canlı OFM, bulut, LLM ve ses ölçülmedi.
correct_all_pct beklenen eylemle eşleşen denemelerin yüzdesidir.
Net için interpret, bulanık için refocus, karanlık için adjust_light beklenir.
interpret gözleme geçme kararıdır. Biyolojik sınıflandırma yapmaz.
Boş değerler ölçülmemiştir. CPU, RAM, VRAM ve bağımsız geri bildirim puanı yoktur.
Eşikler pilot düzeyindedir. Bu çalıştırma gerçek mikroskop performansı için kanıt değildir.

environment.json sürümleri, eşikleri ve kaynak dosya özetlerini içerir.
Tekrar çalıştırmak için Python ortamına numpy, Pillow ve matplotlib kurun.
Depo kökünde python archive_synthetic.py komutuna depo dışında bir çıktı dizini verin.
"""
    (out/"OKU.txt").write_text(notes, encoding="utf-8")
    manifest = out/"SHA256SUMS.txt"
    manifest.write_text("".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(out).as_posix()}\n"
                                for p in sorted(out.rglob("*")) if p.is_file()), encoding="utf-8")
    target = out.with_suffix(".zip")
    with zipfile.ZipFile(target, "x", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(out.rglob("*")):
            if p.is_file():
                z.write(p, p.relative_to(out))
    with zipfile.ZipFile(target) as z:
        assert z.testzip() is None
    print(target)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
