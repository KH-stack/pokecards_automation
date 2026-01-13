from pathlib import Path
import random
import torch
from diffusers import AutoPipelineForText2Image

# Where to save generated backgrounds
OUT = Path(r"C:\pokecards\assets\bg_library\Fairy")
OUT.mkdir(parents=True, exist_ok=True)

W, H = 1024, 768
PROMPT = "pokemon card background, pastel pink magical glow, sparkles, soft bokeh, whimsical fairy forest, high detail"
NEG = "text, watermark, logo, letters, blurry, lowres"

def main(n=3):
    """Generate n background images for the Fairy folder."""
    device = "cuda" if torch.cuda.is_available() else "cpu"
    dtype = torch.float16 if device == "cuda" else torch.float32
    pipe = AutoPipelineForText2Image.from_pretrained(
        "stabilityai/sdxl-turbo",
        torch_dtype=dtype,
        variant="fp16" if device == "cuda" else None,
    ).to(device)

    for i in range(1, n + 1):
        seed = random.randint(1, 2_000_000_000)
        g = torch.Generator(device=device).manual_seed(seed)
        img = pipe(
            prompt=PROMPT,
            negative_prompt=NEG,
            num_inference_steps=4,
            guidance_scale=0.0,
            generator=g,
            width=W, height=H,
        ).images[0]
        out = OUT / f"bg_{i}.png"
        img.save(out)
        print("Saved", out)

if __name__ == "__main__":
    main(3)
