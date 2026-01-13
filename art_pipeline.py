from __future__ import annotations

from pathlib import Path
import argparse
import random

import torch
from PIL import Image, ImageFilter
from rembg import remove
from diffusers import AutoPipelineForText2Image


# Prompts for each card type
TYPE_PROMPTS = {
    "Fire": "volcanic cavern, molten lava, glowing embers, heat haze, cinematic fantasy background, ultra detailed",
    "Water": "underwater coral reef, sunbeams through water, bubbles, serene, cinematic fantasy background, ultra detailed",
    "Grass": "lush enchanted forest, soft sunlight rays, floating pollen, vibrant greenery, cinematic fantasy background, ultra detailed",
    "Lightning": "stormy sky, dramatic lightning bolts, electric arcs, energetic atmosphere, cinematic fantasy background, ultra detailed",
    "Psychic": "mystical crystal valley, dreamy aurora, sparkles, surreal magical atmosphere, cinematic fantasy background, ultra detailed",
    "Fighting": "rocky arena, dust particles, dynamic lighting, rugged environment, cinematic fantasy background, ultra detailed",
    "Darkness": "dark alley / shadow realm, moody fog, neon accents, ominous atmosphere, cinematic fantasy background, ultra detailed",
    "Metal": "futuristic steel chamber, chrome reflections, industrial lights, cinematic fantasy background, ultra detailed",
    "Colorless": "soft studio bokeh, neutral dreamy background, gentle light, cinematic fantasy background, ultra detailed",
}

# Things we want to avoid in the generation
NEG_PROMPT = (
    "cropped head, cut off, out of frame, close-up face, extreme close-up, "
    "deformed, extra limbs, blurry subject, low quality, watermark, text, logo"
)


def _ensure_rgba(img: Image.Image) -> Image.Image:
    """Ensure image has an alpha channel."""
    return img.convert("RGBA") if img.mode != "RGBA" else img


def _alpha_bbox(alpha: Image.Image, thr: int = 8):
    """Get bounding box of visible pixels."""
    a = alpha
    if a.mode != "L":
        a = a.convert("L")
    bw = a.point(lambda p: 255 if p > thr else 0)
    return bw.getbbox()


def _add_transparent_border(img_rgba: Image.Image, border_px: int) -> Image.Image:
    """Add transparent padding so edges are not clipped."""
    w, h = img_rgba.size
    out = Image.new("RGBA", (w + border_px * 2, h + border_px * 2), (0, 0, 0, 0))
    out.paste(img_rgba, (border_px, border_px))
    return out


def _resize_keep_aspect(img: Image.Image, target_h: int) -> Image.Image:
    """Resize to target height while keeping aspect ratio."""
    w, h = img.size
    if h <= 0:
        return img
    scale = target_h / h
    new_w = max(1, int(w * scale))
    return img.resize((new_w, target_h), Image.Resampling.LANCZOS)


def generate_background(
    ptype: str,
    width: int,
    height: int,
    seed: int | None,
    steps: int,
) -> Image.Image:
    """Create a themed background using the diffusion model."""
    prompt = TYPE_PROMPTS.get(ptype, TYPE_PROMPTS["Colorless"])
    generator = None
    if seed is not None:
        generator = torch.Generator(device="cuda" if torch.cuda.is_available() else "cpu").manual_seed(seed)

    device = "cuda" if torch.cuda.is_available() else "cpu"
    dtype = torch.float16 if device == "cuda" else torch.float32

    pipe = AutoPipelineForText2Image.from_pretrained(
        "stabilityai/sdxl-turbo",
        torch_dtype=dtype,
        variant="fp16" if device == "cuda" else None,
    )
    pipe.to(device)

    out = pipe(
        prompt=prompt,
        negative_prompt=NEG_PROMPT,
        num_inference_steps=steps,
        guidance_scale=0.0,
        width=width,
        height=height,
        generator=generator,
    ).images[0]

    return out


def main():
    """Cut out the subject, make a background, and merge them."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--photo", required=True)
    ap.add_argument("--type", required=True)
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--framing", default="waist")
    ap.add_argument("--bg_width", type=int, default=1024)
    ap.add_argument("--bg_height", type=int, default=768)
    ap.add_argument("--subject_height_ratio", type=float, default=0.55)
    ap.add_argument("--subject_center_y_ratio", type=float, default=0.72)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--steps", type=int, default=4)
    args = ap.parse_args()

    photo = Path(args.photo)
    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    bg_w, bg_h = int(args.bg_width), int(args.bg_height)

    # Step 1: Remove background from photo
    src = Image.open(photo).convert("RGBA")
    cut = remove(src)

    cut = _ensure_rgba(cut)
    
    # Blur edges slightly
    r, g, b, a = cut.split()
    a = a.filter(ImageFilter.GaussianBlur(radius=1.0))
    cut = Image.merge("RGBA", (r, g, b, a))

    # Add padding around cutout
    border_px = max(32, int(min(cut.size) * 0.06))
    cut_pad = _add_transparent_border(cut, border_px)
    cut_pad.save(outdir / "cutout.png")

    # Step 2: Generate background
    seed = None if args.seed == 0 else int(args.seed)
    if seed is None:
        seed = random.randint(1, 2_000_000_000)

    bg = generate_background(args.type, bg_w, bg_h, seed=seed, steps=int(args.steps)).convert("RGBA")
    bg.save(outdir / "background.png")

    # Step 3: Combine person with background
    alpha = cut_pad.split()[-1]
    bbox = _alpha_bbox(alpha, thr=8)
    if not bbox:
        person = cut_pad
    else:
        x0, y0, x1, y1 = bbox
        pad = int(min((x1 - x0), (y1 - y0)) * 0.06)
        x0 = max(0, x0 - pad); y0 = max(0, y0 - pad)
        x1 = min(cut_pad.width, x1 + pad); y1 = min(cut_pad.height, y1 + pad)
        person = cut_pad.crop((x0, y0, x1, y1))

    # Resize person to fit
    target_subject_h = max(1, int(bg_h * float(args.subject_height_ratio)))
    person = _resize_keep_aspect(person, target_subject_h)

    sub_w, sub_h = person.size
    target_cx = int(bg_w * 0.50)
    target_cy = int(bg_h * float(args.subject_center_y_ratio))

    # Center person on background
    x = target_cx - sub_w // 2
    y = target_cy - sub_h // 2
    x = max(0, min(x, bg_w - sub_w))
    y = max(0, min(y, bg_h - sub_h))

    comp = bg.copy()
    comp.alpha_composite(person, (x, y))
    comp.save(outdir / "composite.png")


if __name__ == "__main__":
    main()
