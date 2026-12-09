# Courtside

Personal NBA fantasy helper. Public NBA data only (ESPN public feeds, Open-Meteo). No keys, no personal data.

- `scrape.py` runs on a schedule (`.github/workflows/scrape.yml`) and writes `data/*.json`
- `index.html` is the site (GitHub Pages); each visitor's team and settings stay in their own browser
