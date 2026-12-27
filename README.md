# SWAYAM Course Scraper

Collects courses from [SWAYAM](https://swayam.gov.in), India's free online course platform, and saves them in a MySQL database.

## What it saves

For each course: name, description, eligibility, length in weeks, hours, link, provider, category, faculty and other details. Courses already saved are updated, not repeated.

It remembers where it stopped (`cursor_state.txt`), so you can run it again and it carries on.

## Run it

You need Python 3 and a MySQL database.

```bash
pip install -r requirements.txt
python test_api.py    # optional: checks that the SWAYAM address answers
python scraper.py
```

Set your own database details in `config.py` before you run it. Don't commit real details. `BATCH_SIZE` and `REQUEST_DELAY` in the same file control how much it fetches and how long it waits.

The table is created the first time you run it. Progress goes to the screen and to `scraper.log`.
