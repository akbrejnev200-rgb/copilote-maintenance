"""L'écran du responsable de maintenance. Il ne calcule rien : tout vient de l'API.

Usage, depuis la racine du projet, avec l'API déjà lancée : streamlit run app/interface.py
Les couleurs sont dans .streamlit/config.toml, la mise en page dans app/style.css.
"""

import os
import re
from datetime import date
from html import escape
from pathlib import Path

import httpx
import pandas as pd
import streamlit as st

API = os.environ.get("API_URL", "http://127.0.0.1:8000")
# Avec deux pièces en alerte, l'assistant a déjà mis trois minutes à répondre.
ATTENTE = 300
MOIS = {11: "novembre", 12: "décembre"}


def appeler(methode, chemin, **options):
    """La réponse de l'API, ou None après avoir affiché l'erreur en clair."""
    try:
        reponse = httpx.request(methode, API + chemin, timeout=ATTENTE, **options)
    except httpx.TimeoutException:
        st.error("Le service met trop de temps à répondre. Réessayez dans un moment.")
        return None
    except httpx.HTTPError:
        st.error("Le service de calcul ne répond pas. Vérifiez que l'API est lancée.")
        return None
    if reponse.status_code != 200:
        try:
            detail = reponse.json()["detail"]
        except (ValueError, KeyError, TypeError):
            detail = f"erreur {reponse.status_code}"
        st.error(detail if isinstance(detail, str) else "Demande refusée : vérifiez la date ou la question.")
        return None
    return reponse.json()


def pourcent(valeur):
    """99,97 % ne doit pas s'afficher « 100 % » : une panne annoncée n'est jamais certaine."""
    return "> 99 %" if valeur > 0.99 else "< 1 %" if valeur < 0.01 else f"{valeur:.0%}".replace("%", " %")


def date_longue(jour):
    return f"{'1er' if jour.day == 1 else jour.day} {MOIS[jour.month]} {jour.year}"


def montrer_constat(machines, alertes, jour):
    """La réponse à la question du matin."""
    nombre = len(alertes)
    if nombre:
        titre = f"{nombre} machine{'s' if nombre > 1 else ''} à contrôler aujourd'hui"
        suite = (f"{'Elles risquent' if nombre > 1 else 'Elle risque'} de tomber en panne dans les 24 heures. "
                 f"Pas d'alerte sur les {len(machines) - nombre} autres.")
    else:
        titre, suite = "Aucune machine à contrôler en priorité", f"Pas d'alerte sur les {len(machines)} machines."
    st.html(f"""<div class="constat"><h1>{titre}</h1>
        <p>{suite} Relevés du {date_longue(jour)} à 6 h.</p></div>""")


def choisir_machine(alertes, jour):
    """Les machines à contrôler, la plus menacée en premier."""
    st.html('<h2 class="intertitre">Par quelle machine commencer</h2>')

    def resume(machine):
        pieces = " et ".join(a["nom"] for a in machine["alertes"])
        return f"{pieces[0].upper()}{pieces[1:]}. Risque de panne : {pourcent(machine['risque'])}"
    with st.container(key="liste"):
        numero = st.radio("Machine à contrôler", [m["machine_id"] for m in alertes], label_visibility="collapsed",
                          format_func=lambda n: f"**Machine {n}**", captions=[resume(m) for m in alertes],
                          key=f"machine-{jour}", width="stretch")
    return next(m for m in alertes if m["machine_id"] == numero)


def montrer_autres(machines):
    """Les machines sans alerte : consultables, mais repliées."""
    autres = [m for m in machines if not m["en_alerte"]]
    with st.expander(f"Voir les {len(autres)} machines sans alerte"):
        st.dataframe(pd.DataFrame({"Machine": [str(m["machine_id"]) for m in autres],
                                   "Risque de panne sous 24 h": [pourcent(m["risque"]) for m in autres]}),
                     hide_index=True, height=320)


def jauge(mesure):
    """Un dessin de la mesure face à la zone normale. Les nombres exacts sont dans la phrase à côté."""
    valeur, bas, haut = mesure["valeur"], mesure["bas"], mesure["haut"]
    marge = 0.25 * (max(valeur, haut) - min(valeur, bas))
    debut, etendue = min(valeur, bas) - marge, max(valeur, haut) - min(valeur, bas) + 2 * marge

    def place(nombre):
        return f"{100 * (nombre - debut) / etendue:.1f}%"
    largeur = 100 * (haut - bas) / etendue
    return f"""<div class="jauge" aria-hidden="true"><div class="echelle">
        <div class="normale" style="left:{place(bas)};width:{largeur:.1f}%"></div>
        <div class="mesure" style="left:{place(valeur)}"></div></div>
        <div class="legende"><span style="left:{place((bas + haut) / 2)}">normale</span>
        <span class="rouge" style="left:{place(valeur)}">mesurée</span></div></div>"""


def constats(alerte):
    """Ce qui a été relevé d'anormal : d'abord les capteurs et les codes d'erreur."""
    principaux = [c for c in alerte["causes"] if not c["secondaire"] and (c["mesure"] or c["indice"].startswith("error"))]
    lignes = "".join(
        f'<div><div class="texte"><strong>{escape(c["titre"])}</strong>'
        f'<span>{escape(c["detail"][0].upper() + c["detail"][1:])}.</span></div>'
        f'{jauge(c["mesure"]) if c["mesure"] and not c["titre"].endswith("normale") else ""}</div>' for c in principaux)
    # Pour le type de machine, la phrase se suffit : « la machine 23 est de type 1 ».
    autres = " ; ".join(c["detail"] if c["indice"] == "modele" else f"{c['titre'].lower()}, {c['detail']}"
                        for c in alerte["causes"] if c not in principaux)
    return (f'<div class="constats">{lignes}</div>'
            + (f'<p class="note">Autre élément pris en compte : {escape(autres)}.</p>' if autres else ""))


def montrer_machine(machine):
    alertes = machine["alertes"]
    noms = " et ".join(f"{escape(a['nom'])} <small>({a['piece']})</small>" for a in alertes)
    corps = f"""<div class="entete"><div><span>Machine {machine['machine_id']}, à contrôler :</span><h2>{noms}</h2></div>
        <div class="risque"><span>Risque de panne sous 24 h</span><strong>{escape(pourcent(machine['risque']))}</strong>
        </div></div>"""
    for alerte in alertes:
        titre = "Ce qui a été relevé" if len(alertes) == 1 else alerte["nom"]
        corps += f'<h3 class="piece">{escape(titre)}</h3>{constats(alerte)}'
    st.html(corps + """<p class="note">La panne est probable, pas certaine : c'est le contrôle sur place qui
        confirme ou non le défaut.</p>""")


def interroger(cle, chemin, **options):
    """Appelle l'assistant, puis garde sa réponse à l'écran."""
    # L'ancienne réponse disparaît d'abord : après une erreur, elle passerait pour la nouvelle.
    st.session_state.pop(cle, None)
    with st.spinner("Recherche dans les fiches de procédure. Cela prend en général une minute, parfois trois."):
        resultat = appeler("POST", chemin, **options)
    if resultat:
        st.session_state[cle] = resultat


def montrer_reponse(resultat):
    if not resultat["fiches"]:
        st.warning(resultat["reponse"])
        return
    # Une ligne vide autour des titres, sinon ils se collent à l'étape précédente.
    st.markdown(re.sub(r"^(\*\*.+\*\*)$", r"\n\1\n", resultat["reponse"], flags=re.M))
    for numero in resultat["fiches"] + resultat["a_suivre"]:
        fiche = appeler("GET", f"/fiches/{numero}")
        if fiche:
            with st.expander(f"Fiche {numero} : {fiche['titre']}"):
                st.markdown(fiche["texte"])


def montrer_consignes(machine, jour):
    """La marche à suivre, écrite par l'assistant à partir des fiches."""
    numero = machine["machine_id"]
    cle = f"consignes-{jour}-{numero}"
    if st.button("Afficher la marche à suivre", type="primary"):
        interroger(cle, f"/machines/{numero}/explication", params={"jour": str(jour)})
    if cle in st.session_state:
        montrer_reponse(st.session_state[cle])


def montrer_question():
    st.html("""<h2 class="intertitre">Une question sur une procédure ?</h2>
        <p class="note" style="margin-top:0.2rem">L'assistant cherche dans les fiches et vous dit s'il n'a rien trouvé.</p>""")
    with st.form("formulaire", border=False):
        champ, bouton = st.columns([4, 1], vertical_alignment="bottom")
        question = champ.text_input("Votre question", max_chars=500, label_visibility="collapsed",
                                    placeholder="Exemple : la machine tourne trop lentement, que contrôler ?")
        envoyer = bouton.form_submit_button("Envoyer", width="stretch")
    if envoyer:
        interroger("question", "/questions", json={"question": question})
    if "question" in st.session_state:
        st.markdown(f"**{st.session_state['question']['question']}**")
        montrer_reponse(st.session_state["question"])


st.set_page_config(page_title="Copilote de maintenance", layout="wide")
st.html(Path(__file__).with_name("style.css"))
with st.container(key="bandeau"):
    marque, calendrier = st.columns([5, 1], vertical_alignment="center")
    marque.html('<div class="produit">Copilote de maintenance'
                "<span>Démonstration : données simulées de 2015, fiches de procédure fictives</span></div>")
    jour = calendrier.date_input("Matin à examiner", date(2015, 11, 15), format="DD/MM/YYYY",
                                 min_value=date(2015, 11, 1), max_value=date(2015, 12, 31),
                                 label_visibility="collapsed")
machines = appeler("GET", "/machines", params={"jour": str(jour)})
if machines:
    alertes = [m for m in machines if m["en_alerte"]]
    montrer_constat(machines, alertes, jour)
    gauche, droite = st.columns([1, 2], gap="medium")
    with gauche:
        machine = choisir_machine(alertes, jour) if alertes else None
        montrer_autres(machines)
    with droite:
        if machine:
            with st.container(border=True, key="detail"):
                montrer_machine(machine)
                montrer_consignes(machine, jour)
        with st.container(border=True, key="question"):
            montrer_question()
