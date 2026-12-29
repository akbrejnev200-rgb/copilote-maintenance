"""L'écran du responsable de maintenance, en salle de contrôle. Il ne calcule rien : tout vient de l'API.

Usage, depuis la racine du projet, avec l'API déjà lancée : streamlit run app/interface.py
Les couleurs sont dans .streamlit/config.toml, la mise en page dans app/style.css.
"""

import os
import re
from datetime import date, datetime
from html import escape
from pathlib import Path

import altair as alt
import httpx
import pandas as pd
import streamlit as st

API = os.environ.get("API_URL", "http://127.0.0.1:8000")
# L'assistant a déjà mis trois minutes à répondre pour deux pièces en alerte.
ATTENTE = 300
JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = {10: "octobre", 11: "novembre", 12: "décembre"}
ORANGE, CLAIR, GRIS, BANDE = "#FF7A4D", "#C9D3D6", "#A3B1B6", "#2F444C"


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


def moment(texte, jour):
    """« ce matin à 6 h » ou « samedi à 8 h »."""
    quand = datetime.fromisoformat(texte)
    return f"{'ce matin' if quand.date() == jour else JOURS[quand.weekday()]} à {quand.hour} h"


def avec_article(nom):
    return f"{'la' if nom.startswith('courroie') else 'le'} {nom}"


def montrer_entete(nombre, jour):
    gauche, droite, calendrier = st.columns([6, 4, 1.7], vertical_alignment="center")
    # nombre vaut None quand l'API est en panne : surtout ne pas annoncer « aucune machine ».
    debut = "Aucune machine" if nombre == 0 else f"<b>{nombre} machine{'s' if (nombre or 0) > 1 else ''}</b>"
    titre = "Données indisponibles" if nombre is None else f"{debut} à contrôler aujourd'hui"
    gauche.html(f'<h1 class="constat">{titre}</h1>')
    premier = "1er" if jour.day == 1 else jour.day
    droite.html(f'<div class="moment"><b>{JOURS[jour.weekday()].capitalize()} {premier} {MOIS[jour.month]}, 6 h</b>'
                "<span>Démonstration : données simulées de 2015, fiches fictives</span></div>")
    return calendrier


def montrer_parc(machines, alertes, choisie, choisir):
    """Les 100 machines, rangées par numéro. Un clic ouvre la machine."""
    st.html('<h2 class="titre">Les 100 machines</h2>')
    couleurs = "".join(f".st-key-parc .st-key-m{m['machine_id']} button {{ background: {ORANGE}; color: #1B2225; }}"
                       f".st-key-parc .st-key-m{m['machine_id']} button p {{ font-size: 1.1rem; font-weight: 700; }}"
                       for m in alertes)
    st.html(f"<style>{couleurs}.st-key-parc .st-key-m{choisie} button "
            "{ outline: 3px solid #E8EDEE; outline-offset: 2px; }</style>")
    with st.container(key="parc"):
        for machine in sorted(machines, key=lambda m: m["machine_id"]):
            numero = machine["machine_id"]
            st.button(str(numero), key=f"m{numero}", on_click=choisir, args=(numero,))
    st.html('<p class="discret">En couleur : panne probable dans les 24 heures, à confirmer sur place. '
            "En gris : pas d'alerte.</p>")
    if alertes:
        with st.container(key="file"):
            for machine in alertes:
                noms = " et ".join(a["nom"] for a in machine["alertes"])
                st.button(f"**{machine['machine_id']}** {noms[0].upper()}{noms[1:]} *{pourcent(machine['risque'])}*",
                          key=f"file{machine['machine_id']}", on_click=choisir, args=(machine["machine_id"],))


def courbe(mesure, hauteur, alerte=True):
    """La mesure sur 7 jours, face à sa zone normale. En alerte, l'orange commence quand elle en sort."""
    points = pd.DataFrame(mesure["points"])
    points["date_heure"] = pd.to_datetime(points["date_heure"])
    debut, fin, derniere = points.date_heure.min(), points.date_heure.max(), points.valeur.iloc[-1]
    depuis = mesure["hors_normale_depuis"]
    sortie = pd.to_datetime(depuis) if depuis and alerte else None
    # Un espace à droite pour écrire la valeur et la normale sans toucher la courbe.
    axe = alt.X("date_heure:T", title=None, scale=alt.Scale(domain=[debut, fin + pd.Timedelta(hours=26 if hauteur >= 250 else 46)]),
                axis=alt.Axis(values=list(pd.date_range(debut.ceil("D"), fin, freq="D" if hauteur >= 250 else "2D")), grid=True, gridColor="#2A3438",
                              domain=False, ticks=False, labelAlign="left", labelPadding=8, labelColor=GRIS, labelFontSize=13,
                              labelExpr="['dim.','lun.','mar.','mer.','jeu.','ven.','sam.'][day(datum.value)]"
                                        " + ' ' + date(datum.value)"))
    bas, haut = min(points.valeur.min(), mesure["bas"]), max(points.valeur.max(), mesure["haut"])
    marge = 0.08 * (haut - bas)
    vertical = alt.Y("valeur:Q", title=None, axis=None, scale=alt.Scale(domain=[bas - marge, haut + marge], nice=False))
    bulle = [alt.Tooltip("date_heure:T", title="Moyenne sur 24 h au", format="%d/%m à %H h"),
             alt.Tooltip("valeur:Q", title=mesure["nom"], format=".0f")]
    bande = alt.Chart(pd.DataFrame([{"date_heure": debut, "fin": fin, "valeur": mesure["bas"], "haut": mesure["haut"]}]))
    couches = [bande.mark_rect(color=BANDE).encode(x=axe, x2="fin:T", y=vertical, y2="haut:Q")]
    normaux = points if sortie is None else points[points.date_heure <= sortie]
    couches.append(alt.Chart(normaux).mark_line(color=CLAIR, strokeWidth=2.5).encode(x=axe, y=vertical, tooltip=bulle))
    if sortie is not None:
        couches.append(alt.Chart(points[points.date_heure >= sortie]).mark_line(color=ORANGE, strokeWidth=4).encode(
            x=axe, y=vertical, tooltip=bulle))
    bout = alt.Chart(points.tail(1).assign(texte=f"{derniere:.0f}")).encode(x=axe, y=vertical)
    couleur = CLAIR if sortie is None else ORANGE
    couches += [bout.mark_point(filled=True, size=130, color=couleur, opacity=1),
                bout.mark_text(align="left", dx=13, fontSize=26, fontWeight="bold", color=couleur).encode(text="texte:N")]
    if sortie is not None:
        # Mesure normale : sa valeur est déjà dans la bande, une seconde étiquette la recouvrirait.
        milieu = pd.DataFrame([{"date_heure": fin, "valeur": (mesure["bas"] + mesure["haut"]) / 2,
                                "texte": f"Normale\n{mesure['bas']:.0f} à {mesure['haut']:.0f}"}])
        couches.append(alt.Chart(milieu).mark_text(align="left", dx=13, dy=-6, fontSize=13, color="#A9C3CC", lineBreak="\n")
                       .encode(x=axe, y=vertical, text="texte:N"))
    graphique = alt.layer(*couches).properties(height=hauteur).configure(
        background="transparent", font="B612", view=alt.ViewConfig(stroke="transparent"))
    st.altair_chart(graphique, width="stretch", theme=None)


def raconter(alerte, historique, jour):
    """Ce qui a été relevé, en une ou deux phrases."""
    phrases, reste = [], []
    for cause in alerte["causes"]:
        mesure = next((m for m in historique["mesures"] if m["capteur"] == cause["indice"]), None)
        heures = [e["date_heure"] for e in historique["erreurs"] if e["erreur"] == cause["indice"]]
        if cause["secondaire"] or not (mesure or heures):
            reste.append(cause["detail"] if cause["indice"] == "modele" else f"{cause['titre'].lower()}, {cause['detail']}")
        elif mesure:
            depuis = mesure["hors_normale_depuis"]
            phrases.append(cause["titre"] + (f" depuis {moment(depuis, jour).replace(' à ', ' ')}" if depuis else ""))
        else:
            phrases.append(f"{cause['titre']} signalé {moment(heures[-1], jour)}")
    return ". ".join(phrases) + ".", " ; ".join(reste)


def gras(etape):
    """Le gras des fiches, écrit **ainsi** en Markdown."""
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", escape(etape))


def montrer_etapes(fiche, titres):
    """Les étapes telles qu'elles sont écrites dans la fiche : affichées tout de suite, sans l'assistant."""
    parties = [p for p in fiche["parties"] if p["titre"] in titres]
    st.html('<div class="etapes"><div class="colonnes">' + "".join(
        f"<div><h4>{rang}. {escape(titres[p['titre']])}</h4>" + "".join(f"<p>{gras(e)}</p>" for e in p["etapes"]) + "</div>"
        for rang, p in enumerate(parties, 1)) + "</div></div>")


def montrer_alerte(machine, historique, jour):
    alertes = machine["alertes"]
    plusieurs = len(alertes) > 1
    a_controler = " et ".join(avec_article(a["nom"]) for a in alertes)
    recits = [raconter(a, historique, jour) for a in alertes]
    intro = "" if plusieurs else f"<p>{escape(recits[0][0])}</p>"
    st.html(f'<div class="machine"><h2>Machine {machine["machine_id"]} : contrôler {escape(a_controler)}</h2>{intro}</div>')

    colonnes = st.columns(len(alertes), gap="medium")
    for colonne, alerte, (recit, reste) in zip(colonnes, alertes, recits):
        with colonne:
            if plusieurs:
                st.html(f'<h3 class="piece">{escape(alerte["nom"])}</h3><p class="discret">{escape(recit)}</p>')
            principal = next((c["indice"] for c in alerte["causes"] if c["mesure"]), None)
            mesure = next((m for m in historique["mesures"] if m["capteur"] == principal), None)
            if mesure:
                courbe(mesure, 200 if plusieurs else 270)
                st.html(f'<p class="discret">{escape(mesure["nom"])}, moyenne sur 24 h.'
                        f'{f" Autre élément pris en compte&nbsp;: {escape(reste)}." if reste else ""}</p>')

    fiches = [f for f in (appeler("GET", f"/fiches/{numero}") for numero in machine["fiches"]) if f]
    if plusieurs and fiches:
        montrer_etapes(fiches[0], {"Que faire": "Dans quel ordre", "Que décider": "Selon le résultat"})
    for fiche in fiches[1:] if plusieurs else fiches:
        if plusieurs:
            nom = alertes[machine["fiches"].index(fiche["numero"]) - 1]["nom"]
            st.html(f'<h3 class="piece">{escape(nom)}</h3>')
        montrer_etapes(fiche, {"Machine en marche": "Machine en marche", "Arrêter la machine": "Arrêter la machine",
                               "Contrôles, machine arrêtée": "Contrôler"})
    for fiche in fiches:
        with st.expander(f"Ouvrir la fiche {fiche['numero']} en entier"):
            st.markdown(fiche["texte"])


def montrer_sans_alerte(machine, historique):
    """Une machine sans alerte : ses quatre mesures, pour vérifier d'un coup d'œil."""
    st.html(f'<div class="machine"><h2>Machine {machine["machine_id"]} : pas d\'alerte</h2>'
            f"<p>Risque de panne dans les 24 heures : {escape(pourcent(machine['risque']))}. "
            "Ses mesures des 7 derniers jours, en moyenne sur 24 h :</p></div>")
    colonnes = st.columns(2, gap="medium")
    for rang, mesure in enumerate(historique["mesures"]):
        with colonnes[rang % 2]:
            st.html(f'<h3 class="piece">{escape(mesure["nom"])}</h3>'
                    f'<p class="discret">La normale va de {mesure["bas"]:.0f} à {mesure["haut"]:.0f}.</p>')
            courbe(mesure, 150, alerte=False)


def interroger(titre, chemin, **options):
    """Appelle l'assistant, puis garde sa réponse à l'écran."""
    # L'ancienne réponse disparaît d'abord : après une erreur, elle passerait pour la nouvelle.
    st.session_state.pop("reponse", None)
    with st.spinner("Recherche dans les fiches. Cela prend en général une minute, parfois trois."):
        resultat = appeler("POST", chemin, **options)
    if resultat:
        st.session_state["reponse"] = {**resultat, "titre": titre}


def montrer_assistant(machine, jour):
    with st.container(key="assistant"):
        st.html('<h2 class="titre">Une question ?</h2><p class="discret" style="margin-top:0.3rem">'
                "L'assistant répond à partir des fiches, cite la sienne et vous dit s'il n'a rien trouvé.</p>")
        with st.form("formulaire", border=False):
            champ, bouton = st.columns([4, 1], vertical_alignment="bottom")
            question = champ.text_input("Votre question", max_chars=500, label_visibility="collapsed",
                                        placeholder="Exemple : la machine tourne trop lentement, que contrôler ?")
            envoyer = bouton.form_submit_button("Envoyer", width="stretch")
        expliquer = machine and machine["en_alerte"] and st.button(
            f"Demander une explication sur la machine {machine['machine_id']}", type="tertiary")
        if envoyer:
            interroger(question, "/questions", json={"question": question})
        elif expliquer:
            interroger(f"Machine {machine['machine_id']}, {JOURS[jour.weekday()]} {jour.day} {MOIS[jour.month]}",
                       f"/machines/{machine['machine_id']}/explication", params={"jour": str(jour)})
        if "reponse" in st.session_state:
            montrer_reponse(st.session_state["reponse"])


def montrer_reponse(resultat):
    st.markdown(f"**{resultat['titre']}**")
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


st.set_page_config(page_title="Copilote de maintenance", layout="wide")
st.html(Path(__file__).with_name("style.css"))
entete = st.container()
# Le calendrier s'affiche dans l'en-tête, mais sa valeur est nécessaire avant pour compter les alertes.
jour = st.session_state.get("jour") or date(2015, 11, 15)
machines = appeler("GET", "/machines", params={"jour": str(jour)})
alertes = [m for m in machines or [] if m["en_alerte"]]
with entete:
    montrer_entete(len(alertes) if machines else None, jour).date_input(
        "Choisir un matin", date(2015, 11, 15), format="DD/MM/YYYY", key="jour", label_visibility="collapsed",
        min_value=date(2015, 11, 1), max_value=date(2015, 12, 31))
if machines:
    # Le choix est gardé par jour : changer de date revient à la machine la plus urgente.
    cle = f"machine-{jour}"
    choisie = st.session_state.get(cle, alertes[0]["machine_id"] if alertes else None)

    def choisir(numero):
        st.session_state[cle] = numero

    gauche, droite = st.columns([1, 1.85], gap="large")
    with gauche:
        montrer_parc(machines, alertes, choisie, choisir)
    with droite:
        machine = next((m for m in machines if m["machine_id"] == choisie), None)
        historique = appeler("GET", f"/machines/{choisie}/historique", params={"jour": str(jour)}) if machine else None
        if historique and machine["en_alerte"]:
            montrer_alerte(machine, historique, jour)
        elif historique:
            montrer_sans_alerte(machine, historique)
        elif not alertes:
            st.html('<div class="machine"><h2>Rien à signaler ce matin</h2>'
                    "<p>Choisissez une machine pour voir ses mesures des 7 derniers jours.</p></div>")
        montrer_assistant(machine, jour)
