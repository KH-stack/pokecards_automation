# Pokecard automation

This repo automates creating custom Pokemon-style cards locally.

Default workflow (no AI)
- You keep a local background library in assets/bg_library
- You run a local Streamlit page
- It opens your local Pokecardmaker (running in Docker), fills fields automatically
- It pauses at the Images section so you can adjust crop and placement
- You click CONTINUE
- It saves card PNG files and a 12x18 print sheet PDF

No paid APIs are used in the default workflow.

## Requirements

Windows 10 or 11
Python 3.12
Docker Desktop

## Project structure

Required:
- docker-compose.yml
- card_wizard.py
- run_card_job.py
- make_sheet_12x18_mixed.py
- requirements.txt
- assets/back.jpg
- assets/bg_library/<Type>/bg_1.png (and more)

Local only (not committed to git):
- inbox/ (customer photos)
- out/ (generated cards, print sheets, debug)

## Setup

1) Create and activate a Python environment

PowerShell in the repo folder:

py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -U pip
pip install -r requirements.txt
playwright install

Note: the first time you run background removal, rembg downloads a model once. After that it does not download again.

2) Start Pokecardmaker

Start Docker Desktop first, then:

docker compose up -d

Open this to confirm it works:
http://127.0.0.1:3000/creator

First startup can take a few minutes.

3) Add assets

- Put your card back at:
  assets/back.jpg

- Put backgrounds at:
  assets/bg_library/<Type>/bg_1.png etc

At minimum, create:
assets/bg_library/Colorless/bg_1.png

If a type folder is missing, the script will fall back to Colorless.

## Run

.\.venv\Scripts\Activate.ps1
streamlit run card_wizard.py

Open the local Streamlit URL shown in the terminal (usually http://localhost:8501).

## How to use

1) Choose how many cards (1 to 3)
2) Upload the photo for each card
3) Fill the fields
4) Click Generate cards and print sheet
5) A browser window opens Pokecardmaker and fills the card
6) Go to Images and adjust:
   - Background Image
   - Layer 1 (cutout)
7) Click CONTINUE
8) The script saves outputs to out/

## Outputs

Cards:
out/cards/

Print sheet:
out/sheet_mixed_12x18.pdf
out/sheet_mixed_12x18_preview.png

## Streamlit telemetry prompt

To disable the Streamlit usage statistics prompt, create:

%USERPROFILE%\.streamlit\config.toml

with:

[browser]
gatherUsageStats = false

## Optional AI background generation (not used by default)

If you want to generate backgrounds with Stable Diffusion and save them into assets/bg_library:
- install separate AI requirements (recommended in a separate venv)
- run your background generation script
- copy results into assets/bg_library/<Type>/

Do not enable AI generation if you want low resource usage during normal orders.
