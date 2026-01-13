from __future__ import annotations

import json, time, re, subprocess, sys
from pathlib import Path

import streamlit as st
from reportlab.pdfgen import canvas
from reportlab.lib.units import inch
from PIL import Image

BASE = Path(__file__).resolve().parent
OUT = BASE / "out"
ASSETS = BASE / "assets"
BACK_IMG = ASSETS / "back.jpg"
RUNNER = BASE / "run_card_job.py"

SHEET_W, SHEET_H = 12.0, 18.0
CARD_W, CARD_H = 4.3, 6.0
GAP_Y = 0.25


def safe_name(s: str) -> str:
    s = (s or "").strip()
    s = re.sub(r"[^\w\-\. ]+", "", s)
    s = re.sub(r"\s+", " ", s)
    return (s[:80] or "card").strip()


def witty_desc(ability_name: str) -> str:
    templates = [
        "Calm under pressure, gets it done.",
        "Quietly reliable. Loud results.",
        "Shows up early, delivers clean.",
        "Makes the hard stuff look easy.",
        "Low drama, high impact.",
        "Moves fast, breaks nothing.",
        "Reads the room, lands the win.",
        "Gets results without the noise.",
        "Always finds the clean line.",
        "Turns small chances into wins.",
    ]
    if not (ability_name or "").strip():
        return ""
    return templates[abs(hash(ability_name)) % len(templates)]


def make_sheet(fronts: list[Path], out_pdf: Path, out_png: Path, back_img: Path):
    out_pdf.parent.mkdir(parents=True, exist_ok=True)

    gap_x = (SHEET_W - 2 * CARD_W) / 3.0
    x1 = gap_x
    x2 = gap_x * 2 + CARD_W

    y_top = 12.0
    y_mid = 6.0 - GAP_Y
    bottom_region_h = y_mid
    bottom_y = (bottom_region_h - CARD_W) / 2.0

    slots = [(x1, y_top), (x2, y_top), (x1, y_mid), (x2, y_mid)]
    items = []
    n = len(fronts)

    for i in range(n):
        items.append((fronts[i], slots[i][0], slots[i][1], CARD_W, CARD_H, 0))

    if n == 1:
        items.append((back_img, x2, y_top, CARD_W, CARD_H, 180))
    elif n == 2:
        items.append((back_img, x1, y_mid, CARD_W, CARD_H, 180))
        items.append((back_img, x2, y_mid, CARD_W, CARD_H, 180))
    else:
        items.append((back_img, x2, y_mid, CARD_W, CARD_H, 180))
        items.append((back_img, 0.0, bottom_y, 6.0, 4.3, 90))
        items.append((back_img, 6.0, bottom_y, 6.0, 4.3, 270))

    c = canvas.Canvas(str(out_pdf), pagesize=(SHEET_W * inch, SHEET_H * inch))
    temp = []
    for pth, x, y, w, h, rot in items:
        use = pth
        if rot % 360 != 0:
            im = Image.open(pth).convert("RGBA").rotate(rot, expand=True)
            tmp = out_pdf.parent / f"__tmp_{pth.stem}_{rot}.png"
            im.save(tmp, "PNG")
            temp.append(tmp)
            use = tmp
        c.drawImage(str(use), x * inch, y * inch, width=w * inch, height=h * inch, mask="auto")
    c.showPage()
    c.save()

    dpi = 150
    Wpx, Hpx = int(SHEET_W * dpi), int(SHEET_H * dpi)
    sheet = Image.new("RGB", (Wpx, Hpx), "white")

    def paste_img(pth, x_in, y_in, w_in, h_in, rot):
        im = Image.open(pth).convert("RGBA")
        if rot % 360 != 0:
            im = im.rotate(rot, expand=True)
        im = im.resize((int(w_in * dpi), int(h_in * dpi)), Image.Resampling.LANCZOS)
        x = int(x_in * dpi)
        y = int((SHEET_H - y_in - h_in) * dpi)
        sheet.paste(im.convert("RGB"), (x, y))

    for pth, x, y, w, h, rot in items:
        paste_img(pth, x, y, w, h, rot)

    sheet.save(out_png, "PNG")
    for t in temp:
        try:
            t.unlink()
        except:
            pass


st.set_page_config(page_title="Pokecards Wizard", layout="wide")
st.title("Pokecards Wizard (pause at image adjust)")

if not BACK_IMG.exists():
    st.warning(f"Missing back image at {BACK_IMG}")

n = st.selectbox("How many cards?", [1, 2, 3], index=0)
pause_for_image = st.checkbox("Pause at Images so I can adjust (crop and position)", value=True)
debug_mode = st.checkbox("Debug mode (save candidate images)", value=False)

types = ["Fire", "Water", "Grass", "Lightning", "Psychic", "Fighting", "Darkness", "Metal", "Colorless", "Fairy"]
bg_choices = ["Random", "bg_1.png", "bg_2.png", "bg_3.png"]

cards = []
photos = []

for i in range(1, n + 1):
    st.subheader(f"Card {i}")
    col1, col2 = st.columns([1, 2])

    with col1:
        up = st.file_uploader(f"Photo {i}", type=["jpg", "jpeg", "png"], key=f"photo_{i}")
        photos.append(up.read() if up else None)

    with col2:
        c = {}
        c["type"] = st.selectbox("Type", types, index=0, key=f"type_{i}")
        c["bg_choice"] = st.selectbox("Background variant", bg_choices, index=0, key=f"bg_{i}")
        c["name"] = st.text_input("Name", key=f"name_{i}")
        c["prefix"] = st.text_input("Prefix (optional)", key=f"prefix_{i}")
        c["subname"] = st.text_input("Subname (optional, default Prefix)", key=f"sub_{i}")
        c["hp"] = st.text_input("HP (default 100)", value="100", key=f"hp_{i}")
        c["text_under_photo"] = st.text_input("Text under photo (optional)", key=f"under_{i}")
        c["ability1"] = st.text_input("Ability 1", key=f"a1_{i}")
        c["desc1"] = st.text_input("Desc 1 (blank auto)", key=f"d1_{i}")
        c["ability2"] = st.text_input("Ability 2", key=f"a2_{i}")
        c["desc2"] = st.text_input("Desc 2 (blank auto)", key=f"d2_{i}")
        c["secret"] = st.text_input("Secret text (optional)", key=f"secret_{i}")
        cards.append(c)

go = st.button("Generate cards and print sheet")

if go:
    OUT.mkdir(parents=True, exist_ok=True)
    job_root = OUT / "jobs" / time.strftime("%Y%m%d_%H%M%S")
    job_root.mkdir(parents=True, exist_ok=True)

    fronts = []
    for idx in range(n):
        if photos[idx] is None:
            st.error(f"Card {idx+1}: missing photo")
            st.stop()

        c = cards[idx]
        name = c["name"].strip() or f"Card {idx+1}"
        subname = c["subname"].strip() or c["prefix"].strip()

        desc1 = c["desc1"].strip() or witty_desc(c["ability1"])
        desc2 = c["desc2"].strip() or witty_desc(c["ability2"])

        card_dir = job_root / f"card_{idx+1}"
        card_dir.mkdir(parents=True, exist_ok=True)

        photo_path = card_dir / "photo.jpg"
        photo_path.write_bytes(photos[idx])

        out_png = OUT / "cards" / f"{idx+1:02d}_{safe_name(name)}.png"
        out_png.parent.mkdir(parents=True, exist_ok=True)

        job = {
            "type": c["type"].strip() or "Fire",
            "bg_choice": c["bg_choice"],
            "name": name,
            "subname": subname,
            "hp": c["hp"].strip() or "100",
            "text_under_photo": c["text_under_photo"].strip() or "",
            "ability1": c["ability1"].strip() or "",
            "desc1": desc1,
            "ability2": c["ability2"].strip() or "",
            "desc2": desc2,
            "secret": c["secret"].strip() or "",
            "photo_path": str(photo_path),
            "out_dir": str(card_dir),
            "card_out_path": str(out_png),
            "pause_for_image": pause_for_image,
            "debug": debug_mode,
        }

        job_file = card_dir / "job.json"
        job_file.write_text(json.dumps(job, indent=2), encoding="utf-8")

        st.info(f"Card {idx+1}: adjust the image in Pokecardmaker, then click CONTINUE.")
        res = subprocess.run([sys.executable, str(RUNNER), str(job_file)], capture_output=True, text=True)
        if res.returncode != 0:
            st.error(f"Card {idx+1} failed:\n{res.stderr or res.stdout}")
            st.stop()

        saved_path = Path(res.stdout.strip())
        fronts.append(saved_path)
        st.success(f"Saved: {saved_path}")
        st.image(str(saved_path), use_container_width=True)

    if BACK_IMG.exists():
        sheet_pdf = OUT / "sheet_mixed_12x18.pdf"
        sheet_png = OUT / "sheet_mixed_12x18_preview.png"
        make_sheet(fronts, sheet_pdf, sheet_png, BACK_IMG)
        st.success(f"Print sheet saved: {sheet_pdf}")
        st.image(str(sheet_png), use_container_width=True)
        st.download_button("Download 12x18 PDF", data=sheet_pdf.read_bytes(), file_name=sheet_pdf.name)
