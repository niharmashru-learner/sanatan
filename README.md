# Sanatan shorts: automatic Katha / Jeevan ki Seekh / Gyaan Quiz videos

- `content/bank.py`: the first 60 videos (20 katha, 20 seekh, 20 quiz sets of 3 questions), each with its granth reference.
- `data/Sanatan_Google_Sheet.xlsx`: import into Google Sheets. After that the Sheet is the source of truth (dates, times, scripts).
- `engine/sanatan.py`: renderer (1080x1920, 30 fps, 60-90 s) + QC. `engine/sarvam.py`: Roman Hinglish → Devanagari → Sarvam Bulbul voice.
- `tools/run_daily.py`: what GitHub Actions runs (today + tomorrow, 4 times a day). `apps_script/`: Sheet backend + mobile app page.
- Setup: see `SETUP.md`. Secrets live only in GitHub Secrets (`SARVAM_API_KEY`, `APPS_SCRIPT_URL`, `APPS_SCRIPT_KEY`) and the Sheet Settings tab.

Local preview (no Sarvam key = placeholder voice): `python3 -m engine.sanatan --id SD-001`
