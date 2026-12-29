"""L'écran du responsable de maintenance. Il ne calcule rien : tout vient de l'API.

Usage, depuis la racine du projet, avec l'API déjà lancée : streamlit run app/interface.py
"""

import os
from datetime import date

import httpx
import pandas as pd
import streamlit as st

API = os.environ.get("API_URL", "http://127.0.0.1:8000")
# L'agent peut mettre jusqu'à 90 s à répondre : l'écran attend un peu plus longtemps que lui.
ATTENTE = 120


def appeler(methode, chemin, **options):
    """La réponse de l'API, ou None après avoir affiché l'erreur en clair."""
    try:
        reponse = httpx.request(methode, API + chemin, timeout=ATTENTE, **options)
    except httpx.TimeoutException:
        st.error("L'API met trop de temps à répondre. Réessaie dans un moment.")
        return None
    except httpx.HTTPError:
        st.error("L'API ne répond pas. Vérifie qu'elle est lancée.")
        return None
    if reponse.status_code != 200:
        try:
            detail = reponse.json()["detail"]
        except (ValueError, KeyError, TypeError):
            detail = f"erreur {reponse.status_code}"
        st.error(detail if isinstance(detail, str) else "Demande refusée : vérifie la date ou la question.")
        return None
    return reponse.json()


def pourcent(valeur):
    """99,97 % ne doit pas s'afficher « 100 % » : le modèle n'est jamais certain."""
    return "> 99 %" if valeur > 0.99 else "< 1 %" if valeur < 0.01 else f"{valeur:.0%}".replace("%", " %")


def tableau(machines):
    return pd.DataFrame([{
        "Machine": m["machine_id"],
        "État": "🔴 En alerte" if m["en_alerte"] else "Pas d'alerte",
        "Risque de panne sous 24 h": pourcent(m["risque"]),
        "Pièce menacée": ", ".join(a["piece"] for a in m["alertes"]) or "-",
    } for m in machines])


def demander(cle, texte, chemin, **options):
    """Appelle l'agent au clic seulement, puis garde sa réponse à l'écran."""
    if st.button(texte, key=f"bouton-{cle}"):
        # L'ancienne réponse disparaît d'abord : après une erreur, elle passerait pour la nouvelle.
        st.session_state.pop(cle, None)
        with st.spinner("L'agent cherche dans les fiches. Le modèle est gratuit : cela peut prendre plus d'une minute."):
            resultat = appeler("POST", chemin, **options)
        if resultat:
            st.session_state[cle] = resultat
    if cle in st.session_state:
        if cle == "question":
            # Rappelée ici, car le champ peut déjà contenir une autre question.
            st.caption(f"Réponse à : {st.session_state[cle]['question']}")
        montrer_reponse(st.session_state[cle])


def montrer_reponse(resultat):
    if not resultat["fiches"]:
        st.warning(resultat["reponse"])
        return
    st.markdown(resultat["reponse"])
    for numero in resultat["fiches"]:
        fiche = appeler("GET", f"/fiches/{numero}")
        if fiche:
            with st.expander(f"Vérifier dans la fiche {numero} : {fiche['titre']}"):
                st.markdown(fiche["texte"])


def montrer_machine(machine, jour):
    st.subheader(f"Machine {machine['machine_id']}")
    st.metric("Risque de panne sous 24 h, prédit par le modèle", pourcent(machine["risque"]))
    if not machine["en_alerte"]:
        st.success("Pas d'alerte pour les prochaines 24 heures.")
        return
    for alerte in machine["alertes"]:
        st.error(f"Pièce qui risque de tomber en panne : **{alerte['piece']}**")
        st.markdown("\n".join(f"{rang}. {c['phrase']}{' (indice secondaire)' if c['secondaire'] else ''}"
                              for rang, c in enumerate(alerte["causes"], 1)))
    st.caption("Ce sont les indices utilisés par le modèle, pas un diagnostic de la panne.")
    demander(f"alerte-{jour}-{machine['machine_id']}", "Expliquer et donner la procédure",
             f"/machines/{machine['machine_id']}/explication", params={"jour": str(jour)})


st.set_page_config(page_title="Copilote de maintenance", page_icon="🔧", layout="wide")
st.title("Quelles machines contrôler ce matin ?")
st.caption("Données simulées (Microsoft Azure, 2015). Les fiches de procédure sont fictives.")
jour = st.date_input("Matin à examiner, relevés de 6 h", date(2015, 11, 15), format="DD/MM/YYYY",
                     min_value=date(2015, 11, 1), max_value=date(2015, 12, 31))
machines = appeler("GET", "/machines", params={"jour": str(jour)})
if machines:
    nombre = sum(m["en_alerte"] for m in machines)
    st.subheader("Prédiction du modèle pour les 24 heures à venir")
    st.markdown(f"Calculée avec les relevés connus le {jour:%d/%m/%Y} à 6 h. L'application rejoue un matin de 2015 : "
                "dans une usine, les relevés arriveraient en direct.")
    st.markdown(f"**{nombre} machine{'s' if nombre > 1 else ''} en alerte** sur {len(machines)}")
    gauche, droite = st.columns(2, gap="large")
    with gauche:
        # La clé contient le jour : changer de date remet la sélection sur la première machine.
        choix = st.dataframe(tableau(machines), hide_index=True, height=500, key=f"tableau-{jour}",
                             on_select="rerun", selection_mode="single-row-required")
    with droite:
        lignes = choix.selection.rows
        montrer_machine(machines[lignes[0] if lignes else 0], jour)

st.divider()
st.subheader("Poser une question à l'agent")
question = st.text_input("Question", placeholder="La machine tourne trop lentement, que contrôler ?", max_chars=500)
demander("question", "Demander à l'agent", "/questions", json={"question": question})
