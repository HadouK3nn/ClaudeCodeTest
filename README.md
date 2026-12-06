# AI Lead Pipeline

Finds local service businesses, works out what they're missing, and uses Claude to write a personal cold email for each one. It runs every day on its own and leaves ready-to-send Gmail drafts.

I built this with Claude Code for my own outreach, and I run it on a daily schedule.

## How it works

1. **Find businesses.** Searches Google Places for a niche and city (for example, HVAC in Seattle), up to 60 per run.
2. **Spot signals.** Checks each business's reviews, opening hours and website. Does it close early, skip weekends, lack an online booking form, or have reviews about slow replies?
3. **Find the right email.** Scrapes the website for an email and filters out fake and generic ones (info@, support@, placeholders). If none pass, it asks Hunter.io for the owner's or manager's email.
4. **Write the email.** Sends the signals to Claude (Haiku 4.5), which writes a short, personal cold email and subject line.
5. **Save and sync.** Saves every lead to Google Sheets, pushes it to GoHighLevel, and creates a Gmail draft for each lead that has a valid email.

A daily scheduler rotates through a different niche and city each day.

## Tools

Python, Claude API (Anthropic), Google Places API, Hunter.io API, Google Sheets (gspread), Gmail API, GoHighLevel API

## Files

| File | What it does |
| --- | --- |
| `scraper.py` | The main pipeline: search, signals, emails, Claude, Sheets, GoHighLevel |
| `gmail_draft.py` | Checks each email and creates Gmail drafts |
| `schedule_config.py` | Picks today's niche and city |
| `run_scraper.bat` | Runs the pipeline from Windows Task Scheduler |

## Setup

```bash
pip install -r requirements.txt
cp .env.example .env   # then add your own keys
```

You also need a Google service account file (`credentials.json`) for Sheets and an OAuth client file (`gmail_credentials.json`) for Gmail. Both stay on your machine and are ignored by git.

## Run it

```bash
python scraper.py                    # today's scheduled niche and city
python scraper.py "Plumber" "Austin Texas"   # pick your own
```

## Lessons from running it live

The first version created drafts for addresses nobody reads, like info@, support@ and placeholder emails left on websites. I added a filter for fake and generic emails, a check that blocks any draft without a valid email, and a Hunter.io fallback that looks for decision makers. Now drafts only go to people who can reply.
