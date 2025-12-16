# SWAYAM Course Scraper

## Setup

1.  **Install Dependencies**:
    Open your terminal in this folder and run:
    ```bash
    pip install -r requirements.txt
    ```

2.  **Configuration**:
    Ensure `config.py` has the correct database credentials.

## How to Run

Execute the main script:

```bash
python scraper.py
```

The script will:
1.  Initialize the database table (`swayam_courses`) if it doesn't exist.
2.  Fetch courses from SWAYAM in batches.
3.  Scrape details for each course.
4.  Save data to your MySQL database.
