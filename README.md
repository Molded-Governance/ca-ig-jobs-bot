# Molded Governance — California Records & Information Governance Job Board

A live job crawler, weekly refresh scheduler, and Molded Governance–branded interactive web UI that aggregates California job postings from **GovernmentJobs.com** and **LinkedIn** focused on:

- **Information Governance**
- **Records Management**
- **Document Control**
- **Privacy**
- **AI Governance**
- **Data Governance**
- **Data Risk**

## Features

- **California-Only Enforcement**: Rejects non-California listings and maps every California city/county into one of six target regions:
  - Bay Area
  - Sacramento
  - Los Angeles
  - San Diego
  - Inland Empire
  - Northern California
- **Compensation Normalization & Salary Range Filter**: Parses annual, monthly, and hourly pay ranges from GovernmentJobs.com listings, LinkedIn salary badges, and California SB 1162 pay-transparency ranges embedded in LinkedIn job descriptions, with a dual-thumb annual salary range slider, min/max inputs, and quick presets (`$75k+`, `$120k+`, `$180k+`).
- **Weekly Automated Refresh**: Runs an in-process APScheduler weekly job (default: **Mondays at 6:00 AM America/Los_Angeles**), plus a CLI entrypoint for external `cron` scheduling and a **Refresh Now** button in the UI.
- **Molded Governance Branded UI**: Styled per Brand Guidelines (Merriweather headers, Verdana body, Terracotta `#A0543E`, Muted Olive `#A7A378`, Deep Teal `#1B4D4F`, Mustard Yellow `#D99B26`, Creamy Off-White `#F4F0EA`) with region pills, topic chips, slide-over job details, CSV export, and crawl telemetry.

## Quick Start

```bash
pip install -r requirements.txt

# Run an initial crawl
python3 -m bot.cli crawl

# Launch the web UI + weekly scheduler (default http://localhost:8080)
python3 -m bot.cli serve --port 8080
```

## Weekly Cron Alternative

If you prefer system `cron` over the built-in APScheduler, add:

```cron
0 6 * * 1 cd /home/antigravity/ca-ig-jobs-bot && /usr/bin/env python3 -m bot.cli crawl --trigger weekly >> data/crawl.log 2>&1
```

## Configuration (Environment Variables)

| Variable | Default | Description |
|---|---|---|
| `DB_PATH` | `data/jobs.db` | SQLite database path |
| `CRAWL_DAY_OF_WEEK` | `mon` | Weekly refresh day (`mon`–`sun`) |
| `CRAWL_HOUR` | `6` | Weekly refresh hour (0–23) |
| `CRAWL_MINUTE` | `0` | Weekly refresh minute (0–59) |
| `CRAWL_TIMEZONE` | `America/Los_Angeles` | Scheduler IANA timezone |
| `SERPAPI_API_KEY` | *(optional)* | Free SerpApi key (100 searches/mo) enabling **Google Jobs** & **Indeed** crawlers |
| `JSEARCH_API_KEY` | *(optional)* | Free RapidAPI JSearch key (200 reqs/mo) enabling **Google Jobs** & **Indeed** crawlers |
