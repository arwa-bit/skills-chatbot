"""The chat page. Run it with:  python -m streamlit run app.py"""
import re
from html import escape
from pathlib import Path

import streamlit as st

import bot
from charts import alert_for, charts_for, figures_for, follow_ups

MAX_QUESTIONS = 20  # per visit, to protect the daily limit of the API key
ERRORS = {
    "quota": "La limite de questions est atteinte pour le moment. Réessayez dans une minute, "
             "ou demain si le message persiste.",
    "key": "La clé API est absente ou refusée. Vérifiez la configuration de l'application.",
    "busy": "Le service d'IA est momentanément indisponible. Réessayez dans un instant.",
    "unknown": "Je n'ai pas pu répondre à cette question. Essayez de la reformuler.",
}
EXAMPLES = [
    "Quelles compétences bien payées sont accessibles aux débutants ?",
    "Python ou JavaScript : que choisir ?",
    "Quels domaines progressent le plus ?",
    "Combien paie le domaine Design & Creative ?",
    "De quels pays viennent les clients qui paient le plus en développement web ?",
    "Parle-moi de la compétence WordPress",
]
STYLE = """<style>
h1 {font-size: 2rem !important}
.brand {font-family: Georgia, serif; font-size: 1.9rem; line-height: 1.15; color: #FFFFFF}
.brand em {color: #F0876A}
[data-testid="stSidebar"] h3 {font-size: 1.05rem; padding: .9rem 0 .2rem}
[data-testid="stSidebar"] li, [data-testid="stSidebar"] p {font-size: .93rem}
.card-title {font-family: Georgia, serif; font-weight: 700; font-size: 1.05rem; color: #1F1F1F}
.card-title::after {content: ""; display: block; width: 28px; height: 3px; margin-top: 5px; background: #E5562F}
.alert {border: 1px solid #C62828; border-left-width: 5px; border-radius: 8px; padding: .6rem .9rem;
        background: #FCEBEA; color: #8E1B1B; font-size: .95rem}
[class*="st-key-card"], [data-testid="stMetric"] {background: #FFFFFF}
[data-testid="stChatMessage"] {background: transparent}
.stButton button p {white-space: normal; overflow: visible; text-overflow: clip; line-height: 1.3}
.source {font-size: .8rem; color: #C9D8CF} .source a {color: #F0A08A}
/* White behind the logo, so that dark text stays readable on the green panel. 
.st-key-logo {background: #FBF8F1; border-radius: 8px; padding: 8px; margin-top: 1rem} */
</style>"""

st.set_page_config(page_title="Freelance à la loupe", page_icon="🔎", layout="centered")
st.html(STYLE)


@st.cache_resource
def get_client():
    try:
        key = st.secrets.get("GEMINI_API_KEY")  # online: the host's secrets
    except FileNotFoundError:
        key = None                              # on your computer: the .env file
    return bot.make_client(key)


def show_text(text):
    """The answer, with its **key facts** in red."""
    text = text.replace("$", "\\$")  # "$" would start a formula in Streamlit
    st.markdown(re.sub(r"\*\*([^*\[\]\n]+)\*\*", r":red[**\1**]", text))


def show_alert(text):
    st.html(f'<div class="alert">{escape(text)}</div>')


def show_visuals(calls, unsupported, key):
    """Key figures, warnings, charts, and the data behind the answer."""
    seen = []
    for index, call in enumerate(calls):
        if call["result"] in seen:
            continue
        seen.append(call["result"])
        if alert := alert_for(call):
            show_alert(alert)
        if figures := figures_for(call):
            for column, (label, value) in zip(st.columns(len(figures)), figures):
                column.metric(label, value, border=True)
        for r, cards in enumerate(charts_for(call)):
            for c, (column, (title, chart, note)) in enumerate(zip(st.columns(len(cards)), cards)):
                with column.container(border=True, key=f"card-{key}-{index}-{r}-{c}"):
                    st.html(f'<div class="card-title">{escape(title)}</div>')
                    st.altair_chart(chart, width="stretch", key=f"{key}-{index}-{r}-{c}")
                    if note:
                        st.caption(note)
    if unsupported:
        shown = ", ".join(f"{n:g}" for n in unsupported)
        show_alert(f"À vérifier : ces nombres ne viennent pas directement des données ({shown}).")
    if calls:
        with st.expander("Données utilisées"):
            for call in calls:
                st.caption(f"Fonction {call['name']}")
                st.json(call["result"], expanded=False)


with st.sidebar:
    st.html('<div class="brand">Freelance<br><em>à la loupe</em></div>')
    st.markdown("""
### Le projet
Un projet de Business Intelligence qui analyse les offres d'emploi freelance pour aider à
choisir les compétences à développer.

### Les données
19 720 offres publiées sur Upwork en novembre 2026, et la part mensuelle de 12 domaines
depuis janvier 2025.

### Le tableau de bord
Cinq pages Power BI : vue d'ensemble, rémunération, compétences, paires de compétences et
évolution du marché. Cet assistant répond avec les mêmes chiffres.

### À qui ça sert ?
- **Freelances débutants** : repérer les domaines qui leur sont ouverts et ce que les clients paient.
- **Étudiants** : choisir une compétence à apprendre, puis celle à lui associer.
- **Formateurs** : adapter leurs cours aux compétences demandées.
""")
    st.html('<div class="source">Données : <a href="https://uphunt.io">uphunt.io</a>, via Kaggle.</div>')
    # Put the college's logo in assets/ as logo.png, logo.jpg, logo.jpeg or logo.webp.
    logo = next((path for path in sorted((Path(__file__).parent / "assets").glob("logo.*"))
                 if path.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp")), None)
    if logo:
        with st.container(key="logo", horizontal_alignment="center"):
            st.image(str(logo), width=100)

messages = st.session_state.setdefault("messages", [])
asked = st.session_state.get("asked", 0)
clicked = None

title, action = st.columns([3, 1], vertical_alignment="bottom")
title.title("Quelles compétences développer ?")
if messages and action.button("Nouvelle conversation", width="stretch"):
    messages.clear()
    st.rerun()
st.write("Posez une question sur les compétences, les domaines, les pays des clients ou le marché, en français ou en anglais.")

if not messages:
    for start in range(0, len(EXAMPLES), 2):
        for column, example in zip(st.columns(2), EXAMPLES[start:start + 2]):
            if column.button(example, width="stretch"):
                clicked = example

for number, message in enumerate(messages):
    if message["role"] == "user":
        with st.chat_message("user", avatar=":material/person:"):
            st.markdown(message["text"].replace("$", "\\$"))
    else:
        with st.chat_message("assistant", avatar=":material/search_insights:"):
            show_text(message["text"])
            show_visuals(message["calls"], message["unsupported"], number)

if messages and asked < MAX_QUESTIONS:
    if ideas := follow_ups(messages[-1].get("calls", [])):
        st.caption("Pour aller plus loin")
        for column, idea in zip(st.columns(len(ideas)), ideas):
            if column.button(idea, width="stretch"):
                clicked = idea

st.caption("Réponses rédigées par une IA qui peut se tromper. Ne saisissez "
           "aucune information personnelle. "
           "Toutes données ont comme origine notre analyse d’offres **publiées " 
           "sur Upwork** en novembre 2026 et de l’évolution du marché depuis janvier 2025 ")

typed = st.chat_input("Votre question", max_chars=500, disabled=asked >= MAX_QUESTIONS)
if asked >= MAX_QUESTIONS:
    st.info("Vous avez atteint la limite de questions pour cette visite.")

if (question := typed or clicked) and asked < MAX_QUESTIONS:
    with st.chat_message("user", avatar=":material/person:"):
        st.markdown(question.replace("$", "\\$"))
    with st.spinner("Je consulte les données…"):
        try:
            answer = bot.ask(get_client(), question, messages)
        except bot.BotError as error:
            show_alert(ERRORS[error.kind])
            st.stop()
    st.session_state["asked"] = asked + 1
    messages.append({"role": "user", "text": question})
    messages.append({"role": "model", "text": answer.text, "calls": answer.calls,
                     "unsupported": answer.unsupported})
    st.rerun()
