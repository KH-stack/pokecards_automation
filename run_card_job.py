from __future__ import annotations

import json
import io
import time
import random
import re
from pathlib import Path

from PIL import Image, ImageStat, ImageOps
from rembg import remove
from playwright.sync_api import sync_playwright

BASE = Path(__file__).resolve().parent
ASSETS = BASE / "assets"
BG_LIB = ASSETS / "bg_library"
CREATOR_URL = "http://127.0.0.1:3000/creator"
ENERGY_ROWS = 9


def pick_bg(ptype: str, choice: str = "Random") -> Path:
    tdir = BG_LIB / ptype
    if not tdir.exists():
        tdir = BG_LIB / "Colorless"
    if choice and choice != "Random":
        p = tdir / choice
        if p.exists():
            return p
    choices = sorted(tdir.glob("*.png"))
    if not choices:
        raise FileNotFoundError(f"No backgrounds found in {tdir}")
    return random.choice(choices)


def make_background_file(ptype: str, out_path: Path, choice: str = "Random"):
    bg_path = pick_bg(ptype, choice=choice)
    bg = Image.open(bg_path).convert("RGB").resize((1024, 768), Image.Resampling.LANCZOS)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    bg.save(out_path, "JPEG", quality=92, optimize=True)


def make_cutout_file(photo_path: Path, out_path: Path):
    img = Image.open(photo_path).convert("RGBA")
    pad = int(max(img.size) * 0.10)
    img = ImageOps.expand(img, border=pad, fill=(0, 0, 0, 0))
    fg = remove(img).convert("RGBA")

    a = fg.split()[-1]
    bbox = a.getbbox()
    if bbox:
        fg = fg.crop(bbox)

    fg = ImageOps.expand(fg, border=max(20, int(min(fg.size) * 0.04)), fill=(0, 0, 0, 0))

    max_h = 1400
    if fg.height > max_h:
        s = max_h / fg.height
        fg = fg.resize((int(fg.width * s), int(fg.height * s)), Image.Resampling.LANCZOS)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    fg.save(out_path, "PNG", optimize=True)


def ensure_accordion_open(page, title: str):
    summ = page.locator(
        f"xpath=//div[contains(@class,'MuiAccordionSummary')][.//*[normalize-space(text())='{title}']]"
    ).first
    if summ.count() == 0:
        return
    if summ.get_attribute("aria-expanded") != "true":
        summ.click()
        time.sleep(0.2)


def safe_fill(page, selector: str, value: str):
    loc = page.locator(selector).first
    loc.scroll_into_view_if_needed()
    loc.fill(str(value), force=True)


def safe_click(page, selector: str):
    loc = page.locator(selector).first
    loc.scroll_into_view_if_needed()
    loc.click(force=True)


def fill_pokedex_stats(page, text: str):
    if not text:
        return
    if page.locator("#pokedexStats-input").count() > 0:
        safe_fill(page, "#pokedexStats-input", text)
        return
    label = page.locator("text=Pokédex Stats").first
    if label.count() > 0:
        try:
            inp = label.locator("xpath=following::input[1]").first
            inp.scroll_into_view_if_needed()
            inp.fill(text, force=True)
        except:
            pass


def ensure_overlay_off(page):
    ensure_accordion_open(page, "Debug")
    try:
        cb = page.get_by_role("checkbox", name=re.compile(r"show card overlay", re.I))
        try:
            checked = cb.is_checked()
        except:
            checked = (cb.get_attribute("aria-checked") == "true")
        if checked:
            cb.click()
        return
    except:
        pass
    try:
        row = page.locator("xpath=//*[contains(normalize-space(.),'Show Card Overlay')][1]").first
        box = row.locator("xpath=ancestor::*[self::label or self::div][1]//*[(@role='checkbox') or (@type='checkbox')]").first
        if box.count() > 0 and box.get_attribute("aria-checked") == "true":
            box.click()
    except:
        pass


def _energy_container_from_label(label):
    for depth in range(1, 10):
        cont = label.locator(f"xpath=ancestor::*[{depth}]")
        adds = cont.locator("button[aria-label='add']")
        removes = cont.locator("button[aria-label='remove']")
        try:
            if adds.count() >= ENERGY_ROWS and removes.count() >= ENERGY_ROWS:
                return cont
        except:
            pass
    return label.page.locator("body")


def energy_controls_for_label(page, label_index: int):
    label = page.locator("text=Energy Cost").nth(label_index)
    label.wait_for(state="visible", timeout=25000)
    label.scroll_into_view_if_needed()
    time.sleep(0.1)
    cont = _energy_container_from_label(label)
    adds_all = cont.locator("button[aria-label='add']")
    removes_all = cont.locator("button[aria-label='remove']")
    rows = min(adds_all.count(), removes_all.count(), ENERGY_ROWS)
    return adds_all, removes_all, rows


def clear_energy_for_label(page, label_index: int):
    adds, removes, rows = energy_controls_for_label(page, label_index)
    for r in range(rows):
        btn = removes.nth(r)
        for _ in range(20):
            try:
                if not btn.is_enabled():
                    break
                btn.click(timeout=400)
                time.sleep(0.02)
            except:
                break


def set_random_energy_one_type(page, label_index: int, count: int):
    clear_energy_for_label(page, label_index)
    adds, removes, rows = energy_controls_for_label(page, label_index)
    if rows <= 0:
        return
    row = random.randint(0, rows - 1)
    for _ in range(max(1, int(count))):
        try:
            adds.nth(row).click(timeout=800)
            time.sleep(0.05)
        except:
            pass


def inject_continue_button(page):
    page.evaluate(
        """() => {
            window.__POKE_CONTINUE = false;
            const old = document.getElementById('__poke_continue_btn');
            if (old) old.remove();

            const btn = document.createElement('button');
            btn.id = '__poke_continue_btn';
            btn.textContent = 'CONTINUE';
            btn.style.position = 'fixed';
            btn.style.top = '14px';
            btn.style.right = '14px';
            btn.style.zIndex = '999999';
            btn.style.padding = '12px 16px';
            btn.style.borderRadius = '12px';
            btn.style.border = '0';
            btn.style.cursor = 'pointer';
            btn.style.fontSize = '14px';
            btn.style.fontWeight = '900';
            btn.style.background = '#22c55e';
            btn.style.color = 'black';
            btn.style.boxShadow = '0 8px 20px rgba(0,0,0,0.25)';
            btn.onclick = () => { window.__POKE_CONTINUE = true; btn.remove(); };
            document.body.appendChild(btn);
        }"""
    )


def wait_for_continue(page):
    page.wait_for_function("() => window.__POKE_CONTINUE === true", timeout=60 * 60 * 1000)


def clear_tooltips(page):
    try:
        page.mouse.move(0, 0)
    except:
        pass
    try:
        page.keyboard.press("Escape")
    except:
        pass
    page.evaluate(
        """() => {
            for (const el of document.querySelectorAll('[role="tooltip"], .MuiTooltip-popper, .MuiPopover-root')) {
                el.style.display = 'none';
                el.style.visibility = 'hidden';
                el.style.opacity = '0';
            }
            const btn = document.getElementById('__poke_continue_btn');
            if (btn) btn.remove();
        }"""
    )
    time.sleep(0.25)


def _score_png(png_bytes: bytes) -> float:
    im = Image.open(io.BytesIO(png_bytes)).convert("RGB")
    small = im.resize((96, 96))
    gray = small.convert("L")
    std = ImageStat.Stat(gray).stddev[0]
    px = list(gray.getdata())
    white_frac = sum(1 for v in px if v > 245) / len(px)
    return float(std) * (1.2 - white_frac)


def save_best_preview_image(page, out_path: Path, debug_dir: Path, debug: bool):
    page.wait_for_function(
        """() => {
            const els = Array.from(document.querySelectorAll('canvas, img'));
            return els.some(el => {
                const r = el.getBoundingClientRect();
                return r.width > 250 && r.height > 350;
            });
        }""",
        timeout=180000
    )

    elements = page.query_selector_all("canvas, img")
    candidates = []

    for idx, el in enumerate(elements):
        try:
            box = el.bounding_box()
            if not box:
                continue
            w, h = box["width"], box["height"]
            if w < 250 or h < 350:
                continue
            ratio = h / max(1, w)
            if ratio < 1.10 or ratio > 1.85:
                continue

            try:
                el.evaluate("e => e.scrollIntoView({block:'center', inline:'center'})")
                time.sleep(0.05)
            except:
                pass

            png = el.screenshot(type="png")
            area = w * h
            score = _score_png(png)
            candidates.append((area, score, idx, int(w), int(h), png))
        except:
            continue

    if not candidates:
        page.screenshot(path=str(debug_dir / "DEBUG_fullpage.png"), full_page=True)
        raise RuntimeError("No suitable canvas/img candidates found.")

    candidates.sort(reverse=True, key=lambda t: (t[0], t[1]))  # biggest area first

    if debug:
        for rank, item in enumerate(candidates[:3], start=1):
            area, score, idx, w, h, png = item
            (debug_dir / f"candidate_{rank}_idx{idx}_{w}x{h}.png").write_bytes(png)
        page.screenshot(path=str(debug_dir / "creator_after_fill.png"), full_page=True)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(candidates[0][5])


def main(job_path: str):
    job_file = Path(job_path)
    job = json.loads(job_file.read_text(encoding="utf-8"))

    out_dir = Path(job["out_dir"])
    out_dir.mkdir(parents=True, exist_ok=True)
    debug_dir = out_dir / "debug"
    debug_dir.mkdir(parents=True, exist_ok=True)

    photo_path = Path(job["photo_path"])
    if not photo_path.exists():
        raise FileNotFoundError(photo_path)

    bg_file = out_dir / "images.jpg"
    cutout_file = out_dir / "cutout.png"
    make_background_file(job["type"], bg_file, choice=job.get("bg_choice", "Random"))
    make_cutout_file(photo_path, cutout_file)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        ctx = browser.new_context(viewport={"width": 1600, "height": 1000}, device_scale_factor=3)
        page = ctx.new_page()

        page.goto(CREATOR_URL, wait_until="domcontentloaded")
        page.wait_for_load_state("networkidle", timeout=180000)

        try:
            page.get_by_role("button", name="ACCEPT").click(timeout=2000)
        except:
            pass

        for sec in ["Debug", "Basics", "Images", "Moves", "Card Info"]:
            ensure_accordion_open(page, sec)

        ensure_overlay_off(page)

        page.locator("#name-input").wait_for(state="visible", timeout=30000)
        safe_fill(page, "#name-input", job["name"])
        safe_fill(page, "#subname-input", job.get("subname", "") or "")
        safe_fill(page, "#hitpoints-input", job.get("hp", "100"))

        safe_click(page, "#type-input")
        page.get_by_role("option", name=job["type"], exact=True).click()

        fill_pokedex_stats(page, job.get("text_under_photo", ""))

        safe_fill(page, "#move1Name-input", job.get("ability1", ""))
        safe_fill(page, "#move1Description-input", job.get("desc1", ""))
        safe_fill(page, "#move2Name-input", job.get("ability2", ""))
        safe_fill(page, "#move2Description-input", job.get("desc2", ""))

        try:
            page.get_by_label("Second move", exact=True).check(timeout=1500)
        except:
            pass

        set_random_energy_one_type(page, 0, 1)
        set_random_energy_one_type(page, 1, 1)

        secret = job.get("secret", "")
        if secret:
            page.locator("#dexEntry-input").wait_for(state="visible", timeout=20000)
            safe_fill(page, "#dexEntry-input", secret)
        else:
            try:
                safe_fill(page, "#dexEntry-input", "")
            except:
                pass

        file_inputs = page.locator("input[type='file']")
        if file_inputs.count() < 2:
            page.screenshot(path=str(debug_dir / "ERROR_no_file_inputs.png"), full_page=True)
            raise RuntimeError("Missing upload inputs for Background Image and Layer 1.")

        file_inputs.nth(0).set_input_files(str(bg_file))
        time.sleep(0.4)
        file_inputs.nth(1).set_input_files(str(cutout_file))
        time.sleep(0.6)

        if job.get("pause_for_image", True):
            inject_continue_button(page)
            wait_for_continue(page)

        clear_tooltips(page)
        time.sleep(1.5)

        out_png = Path(job["card_out_path"])
        save_best_preview_image(page, out_png, debug_dir, debug=bool(job.get("debug", False)))

        browser.close()

    print(str(out_png))


if __name__ == "__main__":
    import sys
    main(sys.argv[1])
