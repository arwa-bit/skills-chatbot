# Freelance à la loupe: skills advice chatbot

Power BI computed the numbers. The AI model picks a function, the function looks
the numbers up in tables exported from Power BI, and the model writes the sentence.

    question -> bot.py (Gemini) -> tools.py -> tables/*.csv -> answer + chart (app.py)

| File | Role |
|---|---|
| `tools.py` | eleven functions that look up the numbers |
| `bot.py` | the instructions for Gemini, the function calls, the check on numbers |
| `charts.py` | key figures, charts, warnings and follow-up questions |
| `app.py` | the chat page |
| `eval/` | 50 test questions and their automatic checker |
| `powerbi/`, `save_export.py` | the DAX queries and the script that saves their results |
| `tests/` | checks that run without Gemini |

## Run it (from this folder)

1. `python -m pip install -r requirements.txt`
2. `python -m pytest` : 48 tests should pass.
3. Create a free key at https://aistudio.google.com/apikey
4. Copy `.env.example` to a new file named `.env` and paste the key after `GEMINI_API_KEY=`.
5. `python bot.py` to try it in the terminal.
6. `python -m streamlit run app.py` to open the chat page.

If `skills.csv`, `pairs.csv` and `breakdown.csv` are missing from `tables/`, run the three queries in `powerbi/` in Power BI's DAX
query view. After each one, click Copy, then run `python save_export.py skills`
(then `pairs`, then `breakdown`).

## Where the tables come from

- `skills`, `pairs`, `breakdown`: exported from Power BI with the three DAX queries.
- `categories`, `category_levels`, `countries`, `conditions`: computed from the job postings in Python with the same
  cleaning rules. Several of these figures are checked against the dashboard in `tests/`.
- `trend`: each domain's share of the monthly postings in `monthly_categories.csv`. All 12
  one-year changes are checked against the dashboard.

## Colors

Dark green and orange come from the dashboard. Orange marks beginners and selected
skills. Red is kept for what matters most: the key facts of the answer, the item asked
about, warnings, and falling market shares.

## Test the answers

    python eval/run_eval.py --limit 5
    python eval/run_eval.py

The full run sends about 110 requests and takes around 10 minutes, because it waits
between questions to respect the free limit per minute. Google shows your real
limits at https://aistudio.google.com/rate-limit. To use another model, set
`GEMINI_MODEL` in `.env`.

Read the answers in `eval/results.csv` too. The checker verifies the function
chosen and the numbers, not the wording.

## Put it online (Streamlit Community Cloud)

1. Put this folder in a GitHub repository, including `tables/*.csv`. Never add `.env`,
   the `.pbix` file or `upwork_jobs_sample.csv`: the open licence does not cover the job rows.
2. On https://share.streamlit.io, click Create app and choose the repository and `app.py`.
3. In Advanced settings > Secrets, paste: `GEMINI_API_KEY = "your key"`

Before sharing the link widely, read Gemini's terms: https://ai.google.dev/gemini-api/terms
They require the paid service if the app is available to users in the EEA,
Switzerland or the UK, and bar apps likely to be used by under-18s. On the free
service, Google may use the questions to improve its products. All visitors share
your key's daily limit.

## Known limits

- One platform (Upwork). Pay and skills cover one month (November 2026).
- It reports what clients list. It does not show that a skill raises pay.
- Trends exist by domain only. Pay by country needs 30 amounts, so many countries are left out.
- "Best paid" cannot be filtered by category, because medians cannot be recombined.
