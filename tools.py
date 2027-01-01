"""The functions the chatbot is allowed to call.

Power BI computed the numbers. These functions only look them up.
Each one returns a plain dict, because the AI model receives it as JSON.
"""
import difflib
from pathlib import Path

import pandas as pd

TABLES = Path(__file__).parent / "tables"


def read(name):
    path = TABLES / f"{name}.csv"
    if not path.exists():
        raise FileNotFoundError(f"tables/{name}.csv is missing: do export '{name}' first (see README).")
    return pd.read_csv(path, keep_default_na=False, na_values=[""])


skills = read("skills").set_index("competence")  # one row per skill
pairs = read("pairs")                            # one row per pair (30 postings or more)
breakdown = read("breakdown")                    # postings per category, level and skill
categories = read("categories").set_index("category_group")  # one row per domain
category_levels = read("category_levels")        # pay per domain and experience level
trend = read("trend")                            # share of all postings, per month and domain
countries = read("countries")                    # per client country: all, by domain, by skill
conditions = read("conditions")                  # contract, duration and client checks per domain
CATEGORIES = sorted(breakdown["category_group"].dropna().unique())


# ---------- Helpers ----------

def find_skill(name):
    """Return (exact skill name, []) or (None, close matches)."""
    wanted = name.strip().casefold()
    by_lower = {s.casefold(): s for s in skills.index}  # most requested first
    if wanted in by_lower:
        return by_lower[wanted], []
    contains = [s for low, s in by_lower.items() if wanted and wanted in low]
    close = [by_lower[m] for m in difflib.get_close_matches(wanted, by_lower, n=5)]
    return None, list(dict.fromkeys(contains[:3] + close))[:5]


def unknown_skill(name, suggestions):
    return {"error": f"Unknown skill: {name}", "did_you_mean": suggestions}


def pay(row, contract):
    """Sample size, median and reliability from one row of skills or pairs."""
    n_col, median_col = (
        ("n_rates", "median_rate") if contract == "hourly" else ("n_budgets", "median_budget")
    )
    n = 0 if pd.isna(row[n_col]) else int(row[n_col])
    median = None if pd.isna(row[median_col]) else round(float(row[median_col]), 2)
    label = "reliable" if n >= 100 else "indicative" if n >= 30 else "insufficient"
    return {"n": n, "median_usd": median, "reliability": label}


LEVELS = ["entry", "intermediate", "expert"]
# Medians over all postings, shown on the report's first page.
OVERALL = {"hourly": 27, "fixed": 100}


def unknown_category(name):
    return {"error": f"Unknown category: {name}", "categories": CATEGORIES}


def levels_of(name):
    """Postings of one skill for each experience level."""
    counts = breakdown[breakdown["competence"] == name].groupby("experience_level")["postings"].sum()
    return {level: int(counts.get(level, 0)) for level in LEVELS}


def entry_pct(row):
    return round(100 * float(row["entry_share"]), 1) if pd.notna(row["entry_share"]) else 0.0


# ---------- The functions the AI model can call ----------

def skill_stats(skill, contract="hourly"):
    """Demand and pay for one skill. contract is "hourly" or "fixed"."""
    name, suggestions = find_skill(skill)
    if name is None:
        return unknown_skill(skill, suggestions)
    row = skills.loc[name]
    domains = breakdown[breakdown["competence"] == name].groupby("category_group")["postings"].sum()
    domains = domains.sort_values(ascending=False).head(5)
    listed = pay(row, contract)
    return {
        "skill": name,
        "postings": int(row["postings"]),
        "demand_rank": int((skills["postings"] > row["postings"]).sum()) + 1,
        "skills_in_data": len(skills),
        "entry_level_pct": entry_pct(row),
        "contract": contract,
        "pay": listed,
        # Nothing to compare with when there is too little data.
        "median_all_postings_usd": OVERALL[contract] if listed["median_usd"] is not None else None,
        "postings_by_level": levels_of(name),
        "main_categories": [{"category": c, "postings": int(n)} for c, n in domains.items()],
    }


def compare_skills(names, contract="hourly"):
    """Demand, pay and beginner share of 2 to 4 skills, side by side."""
    rows = []
    for text in names[:4]:
        name, suggestions = find_skill(text)
        if name is None:
            return unknown_skill(text, suggestions)
        row = skills.loc[name]
        rows.append({"skill": name, "postings": int(row["postings"]),
                     "entry_level_pct": entry_pct(row), **pay(row, contract)})
    return {"contract": contract, "compared": rows}


def pair_stats(skill_a, skill_b, contract="hourly"):
    """Pay for postings that ask for BOTH skills, beside each skill alone."""
    a, suggestions = find_skill(skill_a)
    if a is None:
        return unknown_skill(skill_a, suggestions)
    b, suggestions = find_skill(skill_b)
    if b is None:
        return unknown_skill(skill_b, suggestions)

    # The table stores each pair once, so accept both orders.
    same_order = (pairs["competence_a"] == a) & (pairs["competence_b"] == b)
    reverse_order = (pairs["competence_a"] == b) & (pairs["competence_b"] == a)
    found = pairs[same_order | reverse_order]
    if found.empty:
        return {"skills": [a, b], "too_rare": True}

    row = found.iloc[0]
    return {
        "skills": [a, b],
        "postings": int(row["postings"]),
        "contract": contract,
        "pay_both": pay(row, contract),
        "pay_a": pay(skills.loc[a], contract),
        "pay_b": pay(skills.loc[b], contract),
    }


def related_skills(skill, limit=10):
    """Skills most often requested with this one, most frequent first."""
    name, suggestions = find_skill(skill)
    if name is None:
        return unknown_skill(skill, suggestions)
    total = int(skills.loc[name, "postings"])

    rows = pairs[(pairs["competence_a"] == name) | (pairs["competence_b"] == name)]
    rows = rows.sort_values("postings", ascending=False).head(limit)
    related = []
    for _, row in rows.iterrows():
        other = row["competence_b"] if row["competence_a"] == name else row["competence_a"]
        together = int(row["postings"])
        related.append({
            "skill": other,
            "postings_together": together,
            "share_pct": round(100 * together / total, 1),
        })
    return {"skill": name, "postings": total, "related": related}


def top_skills(category=None, level=None, limit=10):
    """Most requested skills, optionally for one category_group and one level."""
    rows = breakdown
    if category is not None:
        if category not in CATEGORIES:
            return unknown_category(category)
        rows = rows[rows["category_group"] == category]
    if level is not None:
        rows = rows[rows["experience_level"] == level]
    # Each posting has one category and one level, so these counts can be added.
    totals = rows.groupby("competence")["postings"].sum()
    totals = totals.sort_values(ascending=False).head(limit)
    return {
        "category": category,
        "level": level,
        "skills": [{"skill": name, "postings": int(n)} for name, n in totals.items()],
    }


def best_paid(what="skills", contract="hourly", limit=10):
    """Highest listed medians among skills or pairs with at least 30 amounts."""
    table = skills.reset_index() if what == "skills" else pairs
    median = "median_rate" if contract == "hourly" else "median_budget"
    rows = table.dropna(subset=[median])  # Power BI left it empty under 30 amounts
    rows = rows.sort_values([median, "postings"], ascending=False).head(limit)
    ranking = []
    for _, row in rows.iterrows():
        name = row["competence"] if what == "skills" else f"{row['competence_a']} + {row['competence_b']}"
        ranking.append({"name": name, **pay(row, contract)})
    return {"what": what, "contract": contract, "ranking": ranking}


def find_opportunities(min_entry_pct=0, min_postings=100, category=None, contract="hourly", limit=8):
    """Skills in demand, open enough to beginners, ranked by listed median pay.

    The median covers every experience level, not only beginner postings.
    """
    median = "median_rate" if contract == "hourly" else "median_budget"
    table = skills.reset_index().dropna(subset=[median])
    if category is not None:
        if category not in CATEGORIES:
            return unknown_category(category)
        # Keep skills for which this domain is the main one.
        sums = breakdown.groupby(["competence", "category_group"])["postings"].sum().reset_index()
        main = sums.sort_values("postings", ascending=False).drop_duplicates("competence")
        table = table[table["competence"].isin(main.loc[main["category_group"] == category, "competence"])]
    table = table[table["postings"] >= min_postings]
    kept = table[table["entry_share"].fillna(0) * 100 >= min_entry_pct]
    kept = kept.sort_values([median, "postings"], ascending=False)
    return {
        "filters": {"min_entry_pct": min_entry_pct, "min_postings": min_postings, "category": category},
        "contract": contract,
        "matching_skills": len(kept),
        "opportunities": [
            {"skill": row["competence"], "postings": int(row["postings"]),
             "entry_level_pct": entry_pct(row), **pay(row, contract)}
            for _, row in kept.head(limit).iterrows()
        ],
        "note": "The median covers all experience levels. Beginner postings usually list less.",
    }


def category_overview(category=None, contract="hourly"):
    """All 12 domains side by side, or the profile of one domain."""
    if category is None:
        rows = [{"category": name, "postings": int(row["postings"]),
                 "entry_level_pct": entry_pct(row), **pay(row, contract)}
                for name, row in categories.iterrows()]
        return {"contract": contract, "categories": rows}
    if category not in CATEGORIES:
        return unknown_category(category)
    row = categories.loc[category]
    by_level = category_levels[category_levels["category_group"] == category].set_index("experience_level")
    return {
        "category": category,
        "postings": int(row["postings"]),
        "entry_level_pct": entry_pct(row),
        "contract": contract,
        "pay": pay(row, contract),
        "pay_by_level": [{"level": level, "postings": int(by_level.loc[level, "postings"]),
                          **pay(by_level.loc[level], contract)}
                         for level in LEVELS if level in by_level.index],
        "top_skills": top_skills(category, limit=5)["skills"],
    }


def market_trend(category=None):
    """Share of all postings from January 2025 to November 2026, in percent."""
    if category is not None and category not in CATEGORIES:
        return unknown_category(category)
    table = trend.pivot(index="month", columns="category_group", values="share_pct")
    first, year_ago, last = table.index[0], table.index[-13], table.index[-1]
    changes = [{"category": name,
                "share_first_pct": round(float(table.loc[first, name]), 1),
                "share_year_ago_pct": round(float(table.loc[year_ago, name]), 1),
                "share_last_pct": round(float(table.loc[last, name]), 1),
                "one_year_change_points": round(float(table.loc[last, name] - table.loc[year_ago, name]), 1)}
               for name in ([category] if category else CATEGORIES)]
    changes.sort(key=lambda c: -c["one_year_change_points"])
    return {"category": category, "first_month": first, "year_ago_month": year_ago,
            "last_month": last, "changes": changes,
            "note": "A share of all postings, not a number of postings. A falling share does "
                    "not prove that demand fell."}


def client_countries(category=None, skill=None, contract="hourly", limit=10):
    """Where clients come from and what they list: overall, for one domain or one skill."""
    if skill is not None:
        name, suggestions = find_skill(skill)
        if name is None:
            return unknown_skill(skill, suggestions)
        rows, total = countries[(countries["scope"] == "skill") & (countries["name"] == name)], skills.loc[name, "postings"]
    elif category is not None:
        if category not in CATEGORIES:
            return unknown_category(category)
        name = category
        rows, total = countries[(countries["scope"] == "category") & (countries["name"] == name)], categories.loc[name, "postings"]
    else:
        name, rows = None, countries[countries["scope"] == "all"]
        total = rows["postings"].sum()

    def describe(row):
        return {"country": row["country"], "postings": int(row["postings"]),
                "share_pct": round(100 * float(row["postings"]) / float(total), 1), **pay(row, contract)}

    median = "median_rate" if contract == "hourly" else "median_budget"
    by_demand = rows.sort_values("postings", ascending=False)
    by_pay = rows.dropna(subset=[median]).sort_values([median, "postings"], ascending=False)
    return {
        "scope": name or "all postings",
        "contract": contract,
        "postings": int(total),
        "countries_with_enough_pay_data": len(by_pay),
        "by_demand": [describe(row) for _, row in by_demand.head(limit).iterrows()],
        "by_pay": [describe(row) for _, row in by_pay.head(limit).iterrows()],
        "note": "by_pay lists only countries with at least 30 amounts. Other countries may pay "
                "more or less: there is too little data to say. Countries differ in the levels "
                "and projects they ask for, so the country alone does not explain the gap.",
    }


def job_conditions(category=None):
    """Contract type, duration, weekly hours and client checks, overall or for one domain."""
    if category is not None and category not in CATEGORIES:
        return unknown_category(category)
    table = conditions.fillna({"category_group": ""}).set_index("category_group")
    row = table.loc[category or ""]

    def share(column, base):
        return round(100 * float(row[column]) / float(row[base]), 1)

    return {
        "category": category,
        "postings": int(row["postings"]),
        "hourly_pct": share("hourly_postings", "postings"),
        "payment_verified_pct": share("verified_postings", "postings"),
        "hourly_postings_listing_a_rate_pct": share("rates_listed", "hourly_postings"),
        "duration_pct": {name: share(name, "postings") for name in
                         ("under_1_month", "from_1_to_3_months", "from_3_to_6_months", "over_6_months")},
        "weekly_hours_pct_of_hourly_postings": {
            name: share(name, "hourly_postings") for name in ("under_30h", "over_30h", "hours_open")},
    }
