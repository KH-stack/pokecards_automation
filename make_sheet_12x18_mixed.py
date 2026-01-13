from pathlib import Path
from PIL import Image
from reportlab.pdfgen import canvas
from reportlab.lib.units import inch
import time

# Sheet and card sizes (inches)
SHEET_W, SHEET_H = 12.0, 18.0
CARD_W, CARD_H = 4.3, 6.0
GAP_Y = 0.25

# Paths for inputs/outputs
OUT_DIR = Path(r"C:\pokecards\out")
ASSETS_DIR = Path(r"C:\pokecards\assets")
BACK_IMG = ASSETS_DIR / "back.jpg"

TOP_BACK_ROTATE_DEG = 180
BOTTOM_LEFT_BACK_ROTATE_DEG = 90
BOTTOM_RIGHT_BACK_ROTATE_DEG = 270

def pick_latest_fronts(max_n=3):
    """Return the most recent card fronts (skip backs/sheets)."""
    pngs = []
    for p in OUT_DIR.glob("*.png"):
        n = p.name.lower()
        if n.startswith("sheet_"):
            continue
        if "back" in n:
            continue
        pngs.append(p)
    pngs.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return list(reversed(pngs[:max_n]))

def save_temp_rotated(img_path: Path, rotate_deg: int, tag: str) -> Path:
    """Save a rotated copy so we can place it on the sheet."""
    im = Image.open(img_path).convert("RGBA")
    if rotate_deg % 360 != 0:
        im = im.rotate(rotate_deg, expand=True)
    tmp = OUT_DIR / f"__tmp_{tag}_{int(time.time()*1000)}.png"
    im.save(tmp, "PNG")
    return tmp

def make_sheet(fronts, out_pdf: Path, out_png: Path):
    """Build a 12x18 sheet PDF and PNG preview."""
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    if not BACK_IMG.exists():
        raise FileNotFoundError(f"Missing back image: {BACK_IMG}")

    if len(fronts) == 0:
        raise RuntimeError("No front PNGs found in out/. Generate some cards first.")
    fronts = fronts[:3]

    # Horizontal spacing between cards
    gap_x = (SHEET_W - 2 * CARD_W) / 3.0
    x1 = gap_x
    x2 = gap_x * 2 + CARD_W

    # Vertical positions
    y_top_row = 12.0
    y_mid_row = 6.0 - GAP_Y
    bottom_region_h = y_mid_row
    bottom_back_h = CARD_W
    bottom_y = (bottom_region_h - bottom_back_h) / 2.0

    # Where each card sits
    bottom_left_x = 0.0
    bottom_right_x = 6.0

    slots = [
        (x1, y_top_row),
        (x2, y_top_row),
        (x1, y_mid_row),
        (x2, y_mid_row),
    ]

    # Add fronts to the draw list
    draw_items = []
    for i, f in enumerate(fronts):
        draw_items.append((f, slots[i][0], slots[i][1], CARD_W, CARD_H))

    # Add backs (some rotated)
    top_back_tmp = save_temp_rotated(BACK_IMG, TOP_BACK_ROTATE_DEG, "topback")
    draw_items.append((top_back_tmp, slots[3][0], slots[3][1], CARD_W, CARD_H))

    bl_tmp = save_temp_rotated(BACK_IMG, BOTTOM_LEFT_BACK_ROTATE_DEG, "backL")
    br_tmp = save_temp_rotated(BACK_IMG, BOTTOM_RIGHT_BACK_ROTATE_DEG, "backR")
    draw_items.append((bl_tmp, bottom_left_x, bottom_y, 6.0, 4.3))
    draw_items.append((br_tmp, bottom_right_x, bottom_y, 6.0, 4.3))

    # Save PDF
    c = canvas.Canvas(str(out_pdf), pagesize=(SHEET_W * inch, SHEET_H * inch))
    for path, x, y, w, h in draw_items:
        c.drawImage(str(path), x * inch, y * inch, width=w * inch, height=h * inch, mask="auto")
    c.showPage()
    c.save()

    # Save PNG preview
    dpi = 150
    Wpx, Hpx = int(SHEET_W * dpi), int(SHEET_H * dpi)
    sheet = Image.new("RGB", (Wpx, Hpx), "white")

    def paste_img(p: Path, x_in, y_in, w_in, h_in):
        im = Image.open(p).convert("RGBA")
        im = im.resize((int(w_in * dpi), int(h_in * dpi)), Image.LANCZOS)
        x = int(x_in * dpi)
        y = int((SHEET_H - y_in - h_in) * dpi)
        sheet.paste(im.convert("RGB"), (x, y))

    for path, x, y, w, h in draw_items:
        paste_img(path, x, y, w, h)

    sheet.save(out_png, "PNG")

    # Clean up temp rotated files
    for tmp in [top_back_tmp, bl_tmp, br_tmp]:
        try:
            tmp.unlink()
        except:
            pass

def main():
    """Generate the sheet using the latest card fronts."""
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    fronts = pick_latest_fronts(3)

    out_pdf = OUT_DIR / "sheet_mixed_12x18.pdf"
    out_png = OUT_DIR / "sheet_mixed_12x18_preview.png"
    make_sheet(fronts, out_pdf, out_png)

    print("Saved:")
    print(" -", out_pdf)
    print(" -", out_png)

if __name__ == "__main__":
    main()
