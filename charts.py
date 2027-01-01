"""The charts, key figures and follow-up questions for each function's result.

charts_for(call) returns rows of cards. A card is (title, chart, note).
Red always means "look here": the item asked about, or a loss.
"""
import altair as alt
import pandas as pd

import tools

GREEN, SOFT, ORANGE, RED, GREY = "#1F4E3D", "#84B59A", "#E5562F", "#C62828", "#C9C4B8"
INK, MUTED = "#1F1F1F", "#5E5A52"
LEVEL_NAMES = {"entry": "Débutant", "intermediate": "Intermédiaire", "expert": "Expert"}
LEVEL_COLORS = {"Débutant": ORANGE, "Intermédiaire": SOFT, "Expert": GREEN}
SMALL_SAMPLE = "Barres claires : médiane indicative, calculée sur 30 à 99 montants."


def french(value, suffix="", signed=False):
    text = f"{value:+g}" if signed else f"{value:g}"
    return text.replace(".", ",").replace("-", "−") + suffix


def finish(chart, height):
    return chart.properties(height=height, background="#FFFFFF").configure_view(strokeWidth=0).configure_axis(
        labelColor=MUTED, labelFontSize=12, titleColor=MUTED, titleFontWeight="normal",
        gridColor="#EAE5D9", domain=False, ticks=False)


def bars(rows, name, value, suffix="", color=None, signed=False, room=1.45):
    """Horizontal bars with their value written at the end. color(row) picks each color."""
    data = pd.DataFrame(rows)
    data["label"] = [french(v, suffix, signed) for v in data[value]]
    data["color"] = [color(row) if color else GREEN for row in rows]
    low, high = min(0, data[value].min()), max(0, data[value].max())
    domain = [low * room, high * room] if signed else [0, (high or 1) * room]
    tooltip = [alt.Tooltip(f"{name}:N", title=" "), alt.Tooltip("label:N", title="Valeur")]
    if "n" in data:
        tooltip.append(alt.Tooltip("n:Q", title="Montants affichés (n)"))
    base = alt.Chart(data).encode(
        y=alt.Y(f"{name}:N", sort=None, title=None, axis=alt.Axis(labelLimit=190, grid=False)),
        x=alt.X(f"{value}:Q", axis=None, scale=alt.Scale(domain=domain)), tooltip=tooltip)
    marks = base.mark_bar(size=18, cornerRadiusEnd=4).encode(color=alt.Color("color:N", scale=None))
    layers = [marks]
    for test, align, dx in (("datum.value_ >= 0", "left", 5), ("datum.value_ < 0", "right", -5)):
        layers.append(base.transform_calculate(value_=f"datum['{value}']").transform_filter(test)
                      .mark_text(align=align, dx=dx, color=INK, fontSize=12).encode(text="label:N"))
    return finish(alt.layer(*layers), 32 * len(data) + 20)


def reliability_color(row):
    return GREEN if row["reliability"] == "reliable" else SOFT


def level_bar(counts):
    """One stacked bar: beginner, intermediate and expert postings."""
    total = sum(counts.values()) or 1
    data = pd.DataFrame([{"level": LEVEL_NAMES[k], "postings": n, "order": i,
                          "label": french(round(100 * n / total), " %") if n / total >= 0.08 else ""}
                         for i, (k, n) in enumerate(counts.items())])
    base = alt.Chart(data).encode(
        x=alt.X("postings:Q", stack="zero", axis=None), order="order:Q",
        tooltip=[alt.Tooltip("level:N", title="Niveau"), alt.Tooltip("postings:Q", title="Offres")])
    marks = base.mark_bar(size=34, stroke="#FFFFFF", strokeWidth=2).encode(
        color=alt.Color("level:N", title=None,
                        scale=alt.Scale(domain=list(LEVEL_COLORS), range=list(LEVEL_COLORS.values())),
                        legend=alt.Legend(orient="bottom", labelFontSize=12, labelColor=MUTED)))
    text = base.transform_stack(stack="postings", as_=["start", "end"], groupby=[],
                                sort=[alt.SortField("order")]).transform_calculate(
        middle="(datum.start + datum.end) / 2").mark_text(fontSize=13, fontWeight="bold").encode(
        x=alt.X("middle:Q", axis=None), text="label:N",
        color=alt.condition("datum.level == 'Intermédiaire'", alt.value(INK), alt.value("#FFFFFF")))
    return finish(alt.layer(marks, text), 110)


def opportunity_map(result):
    """Demand against pay: every skill in grey, the selected ones in orange."""
    median = "median_rate" if result["contract"] == "hourly" else "median_budget"
    chosen = [row["skill"] for row in result["opportunities"]]
    data = tools.skills.reset_index().dropna(subset=[median])
    data = data[data["postings"] >= result["filters"]["min_postings"]]
    data = data[["competence", "postings", median]].rename(columns={median: "median"})
    data["chosen"] = data["competence"].isin(chosen)
    base = alt.Chart(data).encode(
        x=alt.X("postings:Q", title="Nombre d'offres (échelle log)",
                scale=alt.Scale(type="log", nice=False, padding=20),
                axis=alt.Axis(values=[50, 100, 200, 500, 1000, 2000], format="d", grid=False)),
        y=alt.Y("median:Q", title=unit(result["contract"]), axis=alt.Axis(tickCount=5)),
        tooltip=[alt.Tooltip("competence:N", title="Compétence"),
                 alt.Tooltip("postings:Q", title="Offres"), alt.Tooltip("median:Q", title="Médiane ($)")])
    others = base.transform_filter("!datum.chosen").mark_circle(size=60, color=GREY, opacity=0.7)
    picked = base.transform_filter("datum.chosen").mark_circle(
        size=130, color=ORANGE, opacity=1, stroke="#FFFFFF", strokeWidth=2)
    return finish(alt.layer(others, picked), 300)


def trend_lines(result):
    """Monthly shares: the domain asked about, or the biggest gain and loss."""
    changes = result["changes"]
    if result["category"]:
        colors = {result["category"]: RED}
    else:
        colors = {changes[0]["category"]: GREEN, changes[-1]["category"]: RED}
    data = tools.trend.rename(columns={"category_group": "category"}).copy()
    data["date"] = pd.to_datetime(data["month"] + "-01")
    data["share_label"] = [french(round(v, 1), " %") for v in data["share_pct"]]
    main = data[data["category"].isin(colors)]
    encode = dict(
        x=alt.X("date:T", title=None, scale=alt.Scale(padding=28), axis=alt.Axis(format="%m/%Y", tickCount=5, grid=False)),
        y=alt.Y("share_pct:Q", title="Part des offres (%)", axis=alt.Axis(tickCount=5)),
        detail="category:N",
        tooltip=[alt.Tooltip("category:N", title="Domaine"), alt.Tooltip("date:T", title="Mois", format="%m/%Y"),
                 alt.Tooltip("share_label:N", title="Part")])
    color = alt.Color("category:N", title=None,
                      scale=alt.Scale(domain=list(colors), range=list(colors.values())),
                      legend=alt.Legend(orient="top", labelFontSize=12, labelLimit=260, labelColor=MUTED,
                                        symbolOpacity=1, symbolType="circle"))
    others = alt.Chart(data[~data["category"].isin(colors)]).mark_line(
        color=GREY, strokeWidth=1.5).encode(**encode)
    lines = alt.Chart(main).mark_line(strokeWidth=3).encode(**encode, color=color)
    dots = alt.Chart(main).mark_circle(size=70, opacity=0.01).encode(**encode, color=color)
    ends = alt.Chart(main[main["month"].isin([data["month"].min(), data["month"].max()])])
    points = ends.mark_circle(size=70, opacity=1).encode(**encode, color=color)
    values = ends.mark_text(dy=-14, fontSize=12, fontWeight="bold", color=INK).encode(
        **encode, text="share_label:N")
    return finish(alt.layer(others, lines, dots, points, values), 320)


def unit(contract):
    return "Taux horaire médian ($)" if contract == "hourly" else "Budget médian ($)"


def pay_title(contract):
    return "Taux horaire maximum médian" if contract == "hourly" else "Budget médian au forfait"


def known(rows):
    return [row for row in rows if row["median_usd"] is not None]


def small_sample_note(rows):
    return SMALL_SAMPLE if any(r["reliability"] == "indicative" for r in rows) else ""


def charts_for(call):
    name, r = call["name"], call["result"]
    if "error" in r:
        return []

    if name == "skill_stats":
        cards = [("Niveau demandé", level_bar(r["postings_by_level"]), "")]
        cards.append(("Principaux domaines", bars(r["main_categories"], "category", "postings"), ""))
        rows = [cards]
        if r["pay"]["median_usd"] is not None:
            pay_rows = [{"what": r["skill"], **r["pay"]},
                        {"what": "Toutes les offres", "median_usd": r["median_all_postings_usd"]}]
            rows.append([(pay_title(r["contract"]), bars(
                pay_rows, "what", "median_usd", " $",
                color=lambda row: RED if row["what"] == r["skill"] else SOFT), "")])
        return rows

    if name == "compare_skills":
        r_rows = r["compared"]
        row = [("Demande (offres)", bars(r_rows, "skill", "postings", room=1.5), ""),
               ("Offres ouvertes aux débutants",
                bars(r_rows, "skill", "entry_level_pct", " %", color=lambda _: ORANGE, room=1.6), "")]
        paid = known(r_rows)
        top = [(pay_title(r["contract"]), bars(paid, "skill", "median_usd", " $", color=reliability_color),
                small_sample_note(paid))] if paid else []
        return [row] + ([top] if top else [])

    if name == "pair_stats" and not r.get("too_rare"):
        a, b = r["skills"]
        rows = known([{"skill": f"{a} + {b}", **r["pay_both"]},
                      {"skill": f"{a}, toutes offres", **r["pay_a"]},
                      {"skill": f"{b}, toutes offres", **r["pay_b"]}])
        if len(rows) < 2:
            return []
        thin = [row["skill"] for row in rows[1:] if row["reliability"] == "indicative"]
        note = f"Médiane indicative (30 à 99 montants) : {' ; '.join(thin)}." if thin else ""
        return [[(pay_title(r["contract"]), bars(
            rows, "skill", "median_usd", " $",
            color=lambda row: RED if row["skill"] == f"{a} + {b}" else SOFT), ("En rouge : la paire. " + note).strip())]]

    if name == "related_skills" and r["related"]:
        return [[(f"Part des offres {r['skill']} qui demandent aussi…",
                  bars(r["related"], "skill", "share_pct", " %"), "")]]

    if name == "top_skills" and r["skills"]:
        scope = [x for x in (r["category"], LEVEL_NAMES.get(r["level"])) if x]
        color = ORANGE if r["level"] == "entry" else GREEN
        return [[("Compétences les plus demandées" + (f" : {', '.join(scope)}" if scope else ""),
                  bars(r["skills"], "skill", "postings", color=lambda _: color), "Nombre d'offres.")]]

    if name == "best_paid" and r["ranking"]:
        return [[(pay_title(r["contract"]), bars(
            r["ranking"], "name", "median_usd", " $", color=reliability_color),
            small_sample_note(r["ranking"]))]]

    if name == "find_opportunities" and r["opportunities"]:
        rows = r["opportunities"]
        return [[("Demande et rémunération", opportunity_map(r),
                  "En orange : les compétences retenues. La médiane couvre tous les niveaux d'expérience.")],
                [(pay_title(r["contract"]),
                  bars(rows, "skill", "median_usd", " $", color=reliability_color, room=1.5),
                  small_sample_note(rows)),
                 ("Part des offres pour débutants",
                  bars(rows, "skill", "entry_level_pct", " %", color=lambda _: ORANGE, room=1.5), "")]]

    if name == "category_overview" and r.get("category"):
        rows = known([{"level_name": LEVEL_NAMES[x["level"]], **x} for x in r["pay_by_level"]])
        cards = []
        if rows:
            cards.append((pay_title(r["contract"]) + " par niveau", bars(
                rows, "level_name", "median_usd", " $", color=reliability_color), small_sample_note(rows)))
        cards.append(("Compétences les plus demandées", bars(r["top_skills"], "skill", "postings"), ""))
        return [cards]

    if name == "category_overview":
        rows = sorted(known(r["categories"]), key=lambda row: -row["median_usd"])
        return [[("Demande (offres)", bars(r["categories"], "category", "postings", room=1.5), ""),
                 (pay_title(r["contract"]), bars(
                     rows, "category", "median_usd", " $", color=reliability_color, room=1.5),
                  small_sample_note(rows))]]

    if name == "market_trend":
        cards = [[("Part de marché mensuelle", trend_lines(r), "En gris : les autres domaines.")]]
        if not r["category"]:
            cards.append([("Évolution sur un an (points)", bars(
                r["changes"], "category", "one_year_change_points", signed=True,
                color=lambda row: RED if row["one_year_change_points"] < 0 else GREEN),
                "Novembre 2026 comparé à novembre 2025.")])
        return cards

    if name == "client_countries":
        cards = [("D'où viennent les clients ? (offres)",
                  bars(r["by_demand"], "country", "postings", room=1.5), "")] if r["by_demand"] else []
        if r["by_pay"]:
            cards.append((pay_title(r["contract"]), bars(
                r["by_pay"], "country", "median_usd", " $", color=reliability_color, room=1.5),
                ("Pays avec au moins 30 montants affichés. " + small_sample_note(r["by_pay"])).strip()))
        return [cards] if cards else []

    if name == "job_conditions":
        durations = {"under_1_month": "Moins d'un mois", "from_1_to_3_months": "1 à 3 mois",
                     "from_3_to_6_months": "3 à 6 mois", "over_6_months": "Plus de 6 mois"}
        hours = {"under_30h": "Moins de 30 h", "over_30h": "Plus de 30 h", "hours_open": "À définir"}
        return [[("Durée des projets", bars(
                      [{"what": durations[k], "share": v} for k, v in r["duration_pct"].items()],
                      "what", "share", " %", room=1.5), "Part des offres."),
                 ("Heures par semaine", bars(
                     [{"what": hours[k], "share": v} for k, v in
                      r["weekly_hours_pct_of_hourly_postings"].items()],
                     "what", "share", " %", color=lambda _: ORANGE, room=1.5),
                  "Part des offres payées à l'heure.")]]
    return []


def figures_for(call):
    """Key figures shown above the charts: (label, value)."""
    name, r = call["name"], call["result"]
    if "error" in r or r.get("too_rare"):
        return []
    if name == "skill_stats" or (name == "category_overview" and r.get("category")):
        amount = r["pay"]["median_usd"]
        figures = [("Offres", f"{r['postings']:,}".replace(",", "\u202f")),
                   ("Taux horaire médian" if r["contract"] == "hourly" else "Budget médian",
                    french(amount, " $") if amount is not None else "—"),
                   ("Ouvertes aux débutants", french(r["entry_level_pct"], " %"))]
        return figures
    if name == "job_conditions":
        return [("Payées à l'heure", french(r["hourly_pct"], " %")),
                ("Paiement vérifié", french(r["payment_verified_pct"], " %")),
                ("Taux affiché", french(r["hourly_postings_listing_a_rate_pct"], " %"))]
    if name == "market_trend" and r["category"]:
        change = r["changes"][0]
        return [("Part en janvier 2025", french(change["share_first_pct"], " %")),
                ("Part en novembre 2026", french(change["share_last_pct"], " %")),
                ("Évolution sur un an", french(change["one_year_change_points"], " pts", signed=True))]
    return []


def alert_for(call):
    """A short warning in red when the data is too thin, or None."""
    name, r = call["name"], call["result"]
    if r.get("too_rare"):
        return f"{' + '.join(r['skills'])} : moins de 30 offres demandent les deux. C'est trop peu pour donner une rémunération."
    if name == "client_countries" and len(r["by_pay"]) < 2:
        return f"{r['scope']} : trop peu de montants affichés par pays pour comparer la rémunération."
    main = r.get("pay") or r.get("pay_both")
    if main and main["reliability"] == "insufficient":
        what = r.get("skill") or r.get("category") or " + ".join(r["skills"])
        return f"{what} : seulement {main['n']} montants affichés. Il en faut au moins 30 pour donner une médiane."
    if main and main["reliability"] == "indicative":
        what = r.get("skill") or r.get("category") or " + ".join(r["skills"])
        return f"{what} : médiane indicative, calculée sur {main['n']} montants seulement."
    return None


def follow_ups(calls):
    """Up to three questions to ask next, chosen from what was just shown."""
    ideas = []
    shown = {call["name"] for call in calls}
    for call in calls:
        name, r = call["name"], call["result"]
        if "error" in r:
            continue
        if name == "skill_stats":
            if "related_skills" not in shown:
                ideas.append(f"Quelles compétences associer à {r['skill']} ?")
            ideas.append(f"Comment évolue le domaine {r['main_categories'][0]['category']} ?")
        elif name == "related_skills":
            if r["related"]:
                other = r["related"][0]["skill"]
                ideas += [f"Que paient les offres {r['skill']} + {other} ?", f"Compare {r['skill']} et {other}"]
            else:
                ideas.append("Quelles compétences bien payées sont accessibles aux débutants ?")
        elif name == "pair_stats":
            ideas += [f"Compare {r['skills'][0]} et {r['skills'][1]}", "Quelles paires sont les mieux payées ?"]
        elif name == "compare_skills":
            ideas += [f"Quelles compétences associer à {row['skill']} ?" for row in r["compared"][:2]]
        elif name == "top_skills":
            if r["category"]:
                ideas.append(f"Combien paie le domaine {r['category']} ?")
            ideas.append("Quelles compétences bien payées sont accessibles aux débutants ?")
        elif name in ("best_paid", "find_opportunities"):
            rows = r.get("ranking") or r.get("opportunities")
            if rows and r.get("what") != "pairs":
                first = rows[0].get("name") or rows[0]["skill"]
                ideas.append(f"Parle-moi de {first}")
            ideas.append("Quels domaines progressent le plus ?")
        elif name == "category_overview":
            if r.get("category"):
                ideas += [f"Comment évolue le domaine {r['category']} ?",
                          f"De quels pays viennent les clients en {r['category']} ?",
                          f"Quelles compétences pour débuter en {r['category']} ?"]
            else:
                ideas.append("Quels domaines progressent le plus ?")
        elif name == "client_countries":
            domain = call["args"].get("category")
            if domain:
                ideas += [f"Quelles conditions de travail en {domain} ?", f"Combien paie le domaine {domain} ?"]
            else:
                ideas += ["De quels pays viennent les clients qui paient le plus en développement web ?",
                          "Quels domaines paient le mieux ?"]
        elif name == "job_conditions":
            ideas += [f"De quels pays viennent les clients en {r['category']} ?" if r["category"]
                      else "De quels pays viennent les clients ?", "Quels domaines paient le mieux ?"]
        elif name == "market_trend":
            best = r["category"] or r["changes"][0]["category"]
            ideas += [f"Combien paie le domaine {best} ?", f"Quelles compétences pour débuter en {best} ?"]
    # A non-breaking space keeps "?" on the same line as the last word.
    return [idea.replace(" ?", "\u00a0?") for idea in dict.fromkeys(ideas)][:3]
