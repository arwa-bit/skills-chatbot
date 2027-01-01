"""Expected numbers. Those marked (dashboard) are also visible in Power BI."""
import pytest

import tools


# ---------- skill_stats ----------

@pytest.mark.parametrize("skill, postings, n, median, entry", [        # (dashboard)
    ("Video Editing", 1772, 615, 25, 10.1),
    ("Lead Generation", 1178, 512, 15, 7.0),
    ("Data Entry", 855, 450, 14, 22.1),
])
def test_skill_stats(skill, postings, n, median, entry):
    r = tools.skill_stats(skill)
    assert (r["postings"], r["entry_level_pct"]) == (postings, entry)
    assert (r["pay"]["n"], r["pay"]["median_usd"]) == (n, median)


def test_fixed_price():
    assert tools.skill_stats("python", "fixed")["pay"] == {
        "n": 141, "median_usd": 250, "reliability": "reliable"}


def test_too_little_data_gives_no_median():
    r = tools.skill_stats("Microsoft Power BI")
    assert r["postings"] == 20
    assert r["pay"] == {"n": 10, "median_usd": None, "reliability": "insufficient"}


def test_unknown_skill_suggests_names():
    assert "Microsoft Power BI" in tools.skill_stats("power bi")["did_you_mean"]


# ---------- pair_stats ----------

@pytest.mark.parametrize("a, b, postings, n, median, label", [         # (dashboard)
    ("Video Editing", "Video Production", 603, 178, 27, "reliable"),
    ("Sales", "Cold Calling", 360, 185, 12, "reliable"),               # stored as (b, a)
    ("Web Development", "WordPress", 292, 94, 27, "indicative"),
])
def test_pair_stats(a, b, postings, n, median, label):
    r = tools.pair_stats(a, b)
    assert r["postings"] == postings
    assert r["pay_both"] == {"n": n, "median_usd": median, "reliability": label}


def test_pair_stats_shows_each_skill_alone():
    r = tools.pair_stats("video editing", "video production")
    assert r["skills"] == ["Video Editing", "Video Production"]
    assert (r["pay_a"]["median_usd"], r["pay_b"]["median_usd"]) == (25, 30)


def test_pair_stats_rare_pair():
    assert tools.pair_stats("Python", "Data Entry") == {
        "skills": ["Python", "Data Entry"], "too_rare": True}


def test_pair_stats_unknown_skill():
    assert "Python" in tools.pair_stats("SQL", "pyton")["did_you_mean"]


# ---------- related_skills ----------

def test_related_skills():
    r = tools.related_skills("python", limit=3)
    assert r["skill"] == "Python" and r["postings"] == 383
    assert r["related"] == [
        {"skill": "JavaScript", "postings_together": 94, "share_pct": 24.5},
        {"skill": "API Integration", "postings_together": 77, "share_pct": 20.1},
        {"skill": "Machine Learning", "postings_together": 75, "share_pct": 19.6},
    ]


def test_related_skills_without_frequent_pair():
    assert tools.related_skills("Microsoft Power BI")["related"] == []


# ---------- top_skills ----------

def test_top_skills_overall():                                         # (dashboard)
    assert tools.top_skills(limit=2)["skills"] == [
        {"skill": "Video Editing", "postings": 1772},
        {"skill": "Graphic Design", "postings": 1570},
    ]


def test_top_skills_filtered():
    r = tools.top_skills("Web, Mobile & Software Dev", "entry", limit=1)
    assert r["skills"] == [{"skill": "Web Development", "postings": 52}]


def test_top_skills_unknown_category():
    assert len(tools.top_skills("Cooking")["categories"]) == 12


# ---------- best_paid ----------

def test_best_paid_is_sorted_and_has_enough_data():
    for what in ("skills", "pairs"):
        ranking = tools.best_paid(what)["ranking"]
        medians = [r["median_usd"] for r in ranking]
        assert len(ranking) == 10 and medians == sorted(medians, reverse=True)
        assert all(r["n"] >= 30 for r in ranking)


# ---------- skill profile, comparison and opportunities ----------

def test_skill_levels_add_up():
    r = tools.skill_stats("Video Editing")
    assert r["demand_rank"] == 1
    assert sum(r["postings_by_level"].values()) in range(1770, 1773)  # 2 postings have no level


def test_compare_skills():
    r = tools.compare_skills(["sales", "data entry"])
    assert [(x["skill"], x["postings"], x["median_usd"]) for x in r["compared"]] == [
        ("Sales", 862, 15), ("Data Entry", 855, 14)]
    assert "did_you_mean" in tools.compare_skills(["Sales", "pyton"])


def test_opportunities_respect_the_filters():
    r = tools.find_opportunities(min_entry_pct=15, min_postings=100)
    assert r["opportunities"]
    for row in r["opportunities"]:
        assert row["entry_level_pct"] >= 15 and row["postings"] >= 100 and row["n"] >= 30
    medians = [row["median_usd"] for row in r["opportunities"]]
    assert medians == sorted(medians, reverse=True)


# ---------- domains and trend (all visible in the dashboard) ----------

@pytest.mark.parametrize("name, postings, rate, budget", [
    ("Design & Creative", 5434, 28, 100),
    ("Web, Mobile & Software Dev", 3145, 30, 150),
    ("Legal", 401, 98, 275),
    ("IT & Networking", 395, 50, 300),
    ("Admin Support", 1654, 15, 58),
    ("Translation", 435, 20, 40),
])
def test_domains(name, postings, rate, budget):
    r = tools.category_overview(name)
    assert (r["postings"], r["pay"]["median_usd"]) == (postings, rate)
    assert tools.category_overview(name, "fixed")["pay"]["median_usd"] == budget


def test_one_year_changes():
    changes = {c["category"]: c["one_year_change_points"] for c in tools.market_trend()["changes"]}
    assert changes == {
        "Sales & Marketing": 4.1, "Engineering & Architecture": 1.3,
        "Accounting & Consulting": 0.9, "Legal": 0.9, "Design & Creative": 0.6,
        "Admin Support": 0.4, "Writing": 0.4, "Customer Service": 0.3, "Translation": 0.3,
        "IT & Networking": -0.3, "Data Science & Analytics": -0.8,
        "Web, Mobile & Software Dev": -8.2}


# ---------- client countries and job conditions ----------

def test_countries_overall():                                          # (dashboard)
    r = tools.client_countries(limit=3)
    assert [(c["country"], c["postings"]) for c in r["by_demand"]] == [
        ("United States", 8827), ("United Kingdom", 1298), ("India", 1179)]


def test_countries_for_coding():
    r = tools.client_countries("Web, Mobile & Software Dev")
    pay = {c["country"]: (c["median_usd"], c["n"]) for c in r["by_pay"]}
    assert pay["United States"] == (35, 544) and len(pay) == 7
    assert all(c["n"] >= 30 for c in r["by_pay"])


def test_countries_for_one_skill():
    r = tools.client_countries(skill="python")
    assert r["scope"] == "Python" and r["by_demand"][0]["country"] == "United States"


def test_conditions_overall():                                         # (dashboard)
    r = tools.job_conditions()
    assert (r["hourly_pct"], r["payment_verified_pct"], r["hourly_postings_listing_a_rate_pct"]) == (57.5, 77.3, 70.7)
