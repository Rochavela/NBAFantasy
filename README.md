> [!CAUTION]
> # 🛑 STOP: safety steps come first
> Finish the checklist in [AGENTS.md](AGENTS.md) before adding anything new.

# Courtside

Personal NBA fantasy helper. Public data only: NBA stats, schedules, injuries and % rostered from ESPN's public feeds, headlines from outlets' public news feeds, weather from Open-Meteo. No keys, no personal data.

- `scrape.py` (+ `news_sources.py`) runs on a schedule (`.github/workflows/scrape.yml`) and writes `data/*.json`
- `index.html` is the site (GitHub Pages); each visitor's team and settings stay in their own browser
