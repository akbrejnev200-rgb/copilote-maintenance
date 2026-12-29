"""L'écran du responsable de maintenance. Il ne calcule rien : tout vient de l'API.

Usage, depuis la racine du projet, avec l'API déjà lancée : streamlit run app/interface.py
Les couleurs sont dans .streamlit/config.toml, la mise en page dans app/style.css.
"""

import os
from collections import Counter
from datetime import date
from html import escape
from pathlib import Path

import httpx
import pandas as pd
import streamlit as st

API = os.environ.get("API_URL", "http://127.0.0.1:8000")
# L'agent peut mettre jusqu'à 90 s à répondre : l'écran attend un peu plus longtemps que lui.
ATTENTE = 120
PIECES = ["comp1", "comp2", "comp3", "comp4"]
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
    """99,97 % ne doit pas s'afficher « 100 % » : le modèle n'est jamais certain."""
    return "> 99 %" if valeur > 0.99 else "< 1 %" if valeur < 0.01 else f"{valeur:.0%}".replace("%", " %")


def date_longue(jour):
    return f"{'1er' if jour.day == 1 else jour.day} {MOIS[jour.month]} {jour.year}"


def montrer_constat(machines, jour):
    """La réponse à la question du matin, puis le nombre d'alertes par pièce."""
    nombre = sum(m["en_alerte"] for m in machines)
    titre = ("Aucune machine en alerte" if not nombre else
             f"{nombre} machine{'s' if nombre > 1 else ''} à contrôler en priorité")
    st.html(f"""<div class="constat"><h1>{titre}</h1>
        <p>Prédiction du modèle pour les 24 heures à venir, calculée avec les relevés du {date_longue(jour)} à 6 h.</p>
        </div>""")
    par_piece = Counter(a["piece"] for m in machines for a in m["alertes"])
    cases = [("Machines suivies", len(machines), False), ("Machines en alerte", nombre, nombre > 0)]
    cases += [(f"Alertes {piece}", par_piece[piece], False) for piece in PIECES]
    st.html('<div class="chiffres">' + "".join(
        f'<div class="{"alerte" if alerte else ""}"><span>{nom}</span><strong>{valeur}</strong></div>'
        for nom, valeur, alerte in cases) + "</div>")


def choisir_machine(machines, jour):
    """Le tableau, trié par l'API. Renvoie la machine sélectionnée."""
    en_alerte = [m for m in machines if m["en_alerte"]]
    filtre = st.segmented_control("Machines affichées", ["Toutes", "En alerte"], default="Toutes", required=True,
                                  label_visibility="collapsed", disabled=not en_alerte, key=f"filtre-{jour}")
    if filtre == "En alerte":
        machines = en_alerte
    tableau = pd.DataFrame([{
        "Machine": str(m["machine_id"]),
        "Risque de panne sous 24 h": pourcent(m["risque"]),
        "Niveau": m["risque"],
        "Pièce menacée": ", ".join(a["piece"] for a in m["alertes"]),
    } for m in machines])
    styles = ["background-color: #FFFFFF; " + ("color: #B3261E; font-weight: 600" if m["en_alerte"] else "color: #4C5D67")
              for m in machines]
    choix = st.dataframe(
        tableau.style.apply(lambda colonne: styles), hide_index=True, key=f"tableau-{jour}-{filtre}",
        height=35 * min(len(machines) + 1, 17) + 3, on_select="rerun", selection_mode="single-row-required",
        column_config={"Machine": st.column_config.TextColumn(width=70),
                       "Niveau": st.column_config.ProgressColumn(min_value=0, max_value=1, format=" ", width=80,
                                                                 color="#B3261E")})
    return machines[choix.selection.rows[0] if choix.selection.rows else 0]


def tableau_causes(alerte):
    lignes = ""
    for cause in alerte["causes"]:
        nom, _, mesure = cause["phrase"].partition(" : ")
        part = pourcent(cause["part"])
        lignes += (f"<tr><td>{escape(nom)}</td><td>{escape(mesure)}"
                   f"{' <span class=note>(indice secondaire)</span>' if cause['secondaire'] else ''}</td>"
                   f'<td>{escape(part)}<div class="barre"><i style="width:{cause["part"]:.0%}"></i></div></td></tr>')
    return (f'<table class="causes"><caption>Pourquoi {escape(alerte["piece"])} est en alerte</caption>'
            f"<tr><th>Indice</th><th>Mesure</th><th>Poids dans l'alerte</th></tr>{lignes}</table>")


def montrer_machine(machine):
    classe = "alerte" if machine["en_alerte"] else ""
    pieces = " et ".join(a["piece"] for a in machine["alertes"])
    etat = f"En alerte, pièce menacée : {pieces}" if pieces else "Pas d'alerte pour les prochaines 24 heures"
    st.html(f"""<div class="entete"><div><h2>Machine {machine['machine_id']}</h2><p class="{classe}">{escape(etat)}</p></div>
        <div class="risque {classe}"><strong>{escape(pourcent(machine['risque']))}</strong>
        <span>Risque de panne sous 24 h</span></div></div>""")
    if machine["alertes"]:
        st.html("".join(tableau_causes(alerte) for alerte in machine["alertes"])
                + '<p class="note">Ce sont les indices utilisés par le modèle, pas un diagnostic de la panne.</p>')


def interroger(cle, chemin, **options):
    """Appelle l'agent, puis garde sa réponse à l'écran."""
    # L'ancienne réponse disparaît d'abord : après une erreur, elle passerait pour la nouvelle.
    st.session_state.pop("reponse", None)
    with st.spinner("Recherche dans les fiches. La réponse peut prendre plus d'une minute."):
        resultat = appeler("POST", chemin, **options)
    if resultat:
        st.session_state["reponse"] = {"cle": cle, **resultat}


def montrer_reponse(resultat, titre):
    st.markdown(f"**{titre}**")
    if not resultat["fiches"]:
        st.warning(resultat["reponse"])
        return
    st.markdown(resultat["reponse"])
    for numero in resultat["fiches"]:
        fiche = appeler("GET", f"/fiches/{numero}")
        if fiche:
            with st.expander(f"Lire la fiche {numero} : {fiche['titre']}"):
                st.markdown(fiche["texte"])


def montrer_assistant(machine, jour):
    st.html("""<h2 class="titre">Assistant de procédure</h2>
        <p class="note">Il répond à partir des fiches de procédure et cite celle qu'il utilise.</p>""")
    numero, cle = machine["machine_id"], f"{jour}-{machine['machine_id']}"
    if machine["en_alerte"] and st.button(f"Obtenir la procédure pour la machine {numero}", type="primary"):
        interroger(cle, f"/machines/{numero}/explication", params={"jour": str(jour)})
    with st.form("question", border=False):
        champ, bouton = st.columns([4, 1], vertical_alignment="bottom")
        question = champ.text_input("Poser une autre question", max_chars=500,
                                    placeholder="La machine tourne trop lentement, que contrôler ?")
        envoyer = bouton.form_submit_button("Envoyer", width="stretch")
    if envoyer:
        interroger("question", "/questions", json={"question": question})
    # Une réponse sur une machine ne reste pas affichée quand on en choisit une autre.
    resultat = st.session_state.get("reponse")
    if resultat and resultat["cle"] == "question":
        montrer_reponse(resultat, f"Réponse à : {resultat['question']}")
    elif resultat and resultat["cle"] == cle:
        montrer_reponse(resultat, f"Procédure pour la machine {numero}")


st.set_page_config(page_title="Copilote de maintenance", layout="wide")
st.html(Path(__file__).with_name("style.css"))
with st.container(key="bandeau"):
    marque, calendrier = st.columns([5, 1], vertical_alignment="center")
    marque.html('<div class="produit">Copilote de maintenance prédictive'
                "<span>Démonstration sur un matin de 2015. Données simulées, fiches de procédure fictives.</span></div>")
    jour = calendrier.date_input("Matin à examiner", date(2015, 11, 15), format="DD/MM/YYYY",
                                 min_value=date(2015, 11, 1), max_value=date(2015, 12, 31),
                                 label_visibility="collapsed")
machines = appeler("GET", "/machines", params={"jour": str(jour)})
if machines:
    montrer_constat(machines, jour)
    gauche, droite = st.columns([2, 3], gap="medium")
    with gauche:
        machine = choisir_machine(machines, jour)
    with droite:
        with st.container(border=True, key="detail"):
            montrer_machine(machine)
        with st.container(border=True, key="assistant"):
            montrer_assistant(machine, jour)
