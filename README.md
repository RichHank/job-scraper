# job-scraper

A Streamlit app that searches multiple job boards at once using [JobSpy](https://github.com/Bunsly/JobSpy). Enter keywords, pick your boards, and get results in a filterable table you can export to CSV.

## Install

```bash
pip install -r requirements.txt
```

## Run

```bash
streamlit run job_scraper.py
```

## Notes

JobSpy scrapes LinkedIn, Indeed, Glassdoor, and others directly. If you run a lot of searches in quick succession those sites will rate-limit you and you'll start getting empty results — that's not a bug, just the boards pushing back. Space out your searches or look into JobSpy's proxy support for heavy use.
