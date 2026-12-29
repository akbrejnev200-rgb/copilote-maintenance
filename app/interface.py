"""L'écran du responsable de maintenance, en salle de contrôle. Il ne calcule rien : tout vient de l'API.

Usage, depuis la racine du projet, avec l'API déjà lancée : streamlit run app/interface.py
Les couleurs sont dans .streamlit/config.toml, la mise en page dans app/style.css.
"""

import os
import re
from datetime import date, datetime
from html import escape
from ipaddress import ip_address
from pathlib import Path
from uuid import uuid4

import altair as alt
import httpx
import pandas as pd
import streamlit as st

API = os.environ.get("API_URL", "http://127.0.0.1:8000")
# L'assistant a déjà mis trois minutes à répondre pour deux pièces en alerte.
ATTENTE = 300
JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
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


def majuscule(texte):
    return texte[0].upper() + texte[1:]


def avec_article(nom):
    return f"{'la' if nom.startswith('courroie') else 'le'} {nom}"


def montrer_entete(nombre):
    gauche, calendrier = st.columns([6, 1], vertical_alignment="center")
    # nombre vaut None quand l'API est en panne : surtout ne pas annoncer « aucune machine ».
    debut = "Aucune machine" if nombre == 0 else f"<b>{nombre} machine{'s' if (nombre or 0) > 1 else ''}</b>"
    gauche.html(f'<h1 class="constat">{"Données indisponibles" if nombre is None else f"{debut} à contrôler"}</h1>')
    return calendrier


def montrer_parc(machines, alertes, choisie, choisir):
    """Les 100 machines, rangées par numéro. Un clic ouvre la machine."""
    couleurs = "".join(f".st-key-parc .st-key-m{m['machine_id']} button {{ background: {ORANGE}; color: #1B2225; }}"
                       f".st-key-parc .st-key-m{m['machine_id']} button p {{ font-size: 1.1rem; font-weight: 700; }}"
                       for m in alertes)
    st.html(f"<style>{couleurs}.st-key-parc .st-key-m{choisie} button "
            "{ outline: 3px solid #E8EDEE; outline-offset: 2px; }</style>")
    with st.container(key="parc"):
        for machine in sorted(machines, key=lambda m: m["machine_id"]):
            numero = machine["machine_id"]
            st.button(str(numero), key=f"m{numero}", on_click=choisir, args=(numero,))
    if alertes:
        st.html('<p class="discret">Panne probable dans les 24 heures</p>')
        with st.container(key="file"):
            for machine in alertes:
                noms = " et ".join(a["nom"] for a in machine["alertes"])
                st.button(f"**{machine['machine_id']}** {majuscule(noms)} *{pourcent(machine['risque'])}*",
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
                axis=alt.Axis(values=list(pd.date_range(debut.ceil("D"), fin, freq="2D")), grid=True, gridColor="#2A3438",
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
                bout.mark_text(align="left", dx=13, fontSize=26, fontWeight=600, color=couleur).encode(text="texte:N")]
    if sortie is not None:
        # Mesure normale : sa valeur est déjà dans la bande, une seconde étiquette la recouvrirait.
        milieu = pd.DataFrame([{"date_heure": fin, "valeur": (mesure["bas"] + mesure["haut"]) / 2,
                                "texte": f"Normale\n{mesure['bas']:.0f} à {mesure['haut']:.0f}"}])
        couches.append(alt.Chart(milieu).mark_text(align="left", dx=13, dy=-6, fontSize=13, color="#A9C3CC", lineBreak="\n")
                       .encode(x=axe, y=vertical, text="texte:N"))
    graphique = alt.layer(*couches).properties(height=hauteur).configure(
        background="transparent", font="Source Sans, sans-serif", view=alt.ViewConfig(stroke="transparent"))
    st.altair_chart(graphique, width="stretch", theme=None)


def raconter(alerte, historique, jour):
    """Ce qui a été relevé, en une ou deux phrases. Les causes secondaires restent dans l'explication de l'assistant."""
    phrases, codes = [], {}
    for cause in alerte["causes"]:
        mesure = next((m for m in historique["mesures"] if m["capteur"] == cause["indice"]), None)
        heures = [e["date_heure"] for e in historique["erreurs"] if e["erreur"] == cause["indice"]]
        if cause["secondaire"]:
            continue
        if mesure:
            depuis = mesure["hors_normale_depuis"]
            phrases.append(cause["titre"] + (f" depuis {moment(depuis, jour).replace(' à ', ' ')}" if depuis else ""))
        elif heures:
            codes.setdefault(moment(heures[-1], jour), []).append(cause["titre"])
    for quand, titres in codes.items():
        if len(titres) > 1:
            numeros = sorted(titre.split()[-1] for titre in titres)
            phrases.append(f"Codes d'erreur {', '.join(numeros[:-1])} et {numeros[-1]} signalés {quand}")
        else:
            phrases.append(f"{titres[0]} signalé {quand}")
    return ". ".join(phrases or [alerte["causes"][0]["titre"]]) + "."


def gras(etape):
    """Le gras des fiches, écrit **ainsi** en Markdown."""
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", escape(etape))


def montrer_etapes(fiche, titres):
    """Les étapes telles qu'elles sont écrites dans la fiche : pas besoin de l'assistant."""
    parties = [p for p in fiche["parties"] if p["titre"] in titres]
    st.html('<div class="etapes"><div class="colonnes">' + "".join(
        f"<div><h4>{rang}. {escape(titres[p['titre']])}</h4>" + "".join(f"<p>{gras(e)}</p>" for e in p["etapes"]) + "</div>"
        for rang, p in enumerate(parties, 1)) + "</div></div>")


def montrer_alerte(machine, historique, jour):
    alertes = machine["alertes"]
    plusieurs = len(alertes) > 1
    a_controler = f"{len(alertes)} pièces à contrôler" if plusieurs else f"contrôler {avec_article(alertes[0]['nom'])}"
    st.html(f'<div class="machine"><h2>Machine {machine["machine_id"]} : {escape(a_controler)}</h2></div>')
    for colonne, alerte in zip(st.columns(len(alertes), gap="medium"), alertes):
        with colonne:
            nom = f'<h3 class="piece">{escape(majuscule(alerte["nom"]))}</h3>' if plusieurs else ""
            st.html(f'{nom}<p class="constate">{escape(raconter(alerte, historique, jour))}</p>')
            principal = next((c["indice"] for c in alerte["causes"] if c["mesure"]), None)
            mesure = next((m for m in historique["mesures"] if m["capteur"] == principal), None)
            if mesure:
                courbe(mesure, 200 if plusieurs else 270)
    montrer_procedure(machine, alertes)


def montrer_texte(fiche, origine):
    """Le texte défile dans son cadre : le numéro et la pièce, au-dessus, restent toujours visibles."""
    with st.container(height=420, border=False, key=f"fiche-{origine}-{fiche['numero']}"):
        st.markdown(re.sub(r"^# .+\n", "", fiche["texte"]))


def montrer_procedure(machine, alertes):
    """Fermée par défaut pour alléger l'écran : son titre annonce donc qu'elle contient la mise en sécurité."""
    fiches = [f for f in (appeler("GET", f"/fiches/{numero}") for numero in machine["fiches"]) if f]
    if not fiches:
        return
    with st.container(key="procedure"), st.expander("Procédure : mise en sécurité, arrêt et contrôles"):
        for fiche in fiches:
            # Avec plusieurs pièces, l'API met en tête la fiche qui donne l'ordre des contrôles.
            if len(alertes) > 1 and fiche is fiches[0]:
                montrer_etapes(fiche, {"Que faire": "Dans quel ordre", "Que décider": "Selon le résultat"})
                continue
            if len(alertes) > 1:
                nom = alertes[machine["fiches"].index(fiche["numero"]) - 1]["nom"]
                st.html(f'<h3 class="piece">{escape(majuscule(nom))}</h3>')
            montrer_etapes(fiche, {"Machine en marche": "Machine en marche", "Arrêter la machine": "Arrêter la machine",
                                   "Contrôles, machine arrêtée": "Contrôler"})
        with st.container(horizontal=True):
            for fiche in fiches:
                intitule = f"Fiche {fiche['numero']} : {fiche['titre']}"
                with st.popover(intitule):
                    st.html(f'<h2 class="titre">{escape(intitule)}</h2>')
                    montrer_texte(fiche, "machine")


def montrer_sans_alerte(machine, historique):
    """Une machine sans alerte : ses quatre mesures, pour vérifier d'un coup d'œil."""
    st.html(f'<div class="machine"><h2>Machine {machine["machine_id"]} : pas d\'alerte</h2>'
            f"<p>Risque de panne dans les 24 heures : {escape(pourcent(machine['risque']))}</p></div>")
    colonnes = st.columns(2, gap="medium")
    for rang, mesure in enumerate(historique["mesures"]):
        with colonnes[rang % 2]:
            st.html(f'<h3 class="piece">{escape(mesure["nom"])}</h3>'
                    f'<p class="discret">Normale : {mesure["bas"]:.0f} à {mesure["haut"]:.0f}</p>')
            courbe(mesure, 150, alerte=False)


def visiteur():
    """L'adresse du visiteur, pour limiter les questions par personne. L'hébergeur l'ajoute à la fin de cet en-tête."""
    for adresse in reversed((st.context.headers.get("X-Forwarded-For") or "").split(",")):
        try:
            if ip_address(adresse.strip()).is_global:
                return adresse.strip()
        except ValueError:
            continue
    # Sans adresse publique, chaque onglet compte à part : sinon tous les visiteurs partageraient la même limite.
    return st.session_state.setdefault("visiteur", str(uuid4()))


def interroger(titre, jour, chemin, **options):
    """Appelle l'assistant, puis garde sa réponse à l'écran."""
    # L'ancienne réponse disparaît d'abord : après une erreur, elle passerait pour la nouvelle.
    st.session_state.pop("reponse", None)
    with st.spinner("Recherche dans les fiches. Cela prend en général une minute, parfois trois."):
        resultat = appeler("POST", chemin, headers={"X-Visiteur": visiteur()}, **options)
    if resultat:
        st.session_state["reponse"] = {**resultat, "titre": titre, "jour": jour}
    else:
        st.info("L'assistant est indisponible pour le moment. Les alertes, les mesures et les procédures "
                "ne dépendent pas de lui : elles restent complètes.")


def montrer_assistant(machine, jour):
    with st.container(key="assistant"):
        st.html('<h2 class="titre">Une question ?</h2>')
        with st.form("formulaire", border=False):
            champ, bouton = st.columns([4, 1], vertical_alignment="bottom")
            question = champ.text_input("Votre question", max_chars=500, label_visibility="collapsed",
                                        placeholder="Exemple : la machine tourne trop lentement")
            envoyer = bouton.form_submit_button("Envoyer", width="stretch")
        expliquer = machine and machine["en_alerte"] and st.button(
            "Expliquer cette alerte", type="tertiary")
        if envoyer:
            interroger(question, jour, "/questions", json={"question": question})
        elif expliquer:
            interroger(f"Machine {machine['machine_id']}", jour,
                       f"/machines/{machine['machine_id']}/explication", params={"jour": str(jour)})
        # Une réponse vaut pour le matin affiché : après un changement de date, elle tromperait.
        if st.session_state.get("reponse", {}).get("jour") == jour:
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
                montrer_texte(fiche, "assistant")


st.set_page_config(page_title="Copilote de maintenance", layout="wide")
st.html(Path(__file__).with_name("style.css"))
entete = st.container()
# Le calendrier s'affiche dans l'en-tête, mais sa valeur est nécessaire avant pour compter les alertes.
jour = st.session_state.get("jour") or date(2015, 11, 15)
machines = appeler("GET", "/machines", params={"jour": str(jour)})
alertes = [m for m in machines or [] if m["en_alerte"]]
with entete:
    montrer_entete(len(alertes) if machines else None).date_input(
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
                    "<p>Choisissez une machine pour voir ses mesures.</p></div>")
        montrer_assistant(machine, jour)
st.html('<p class="discret mention">Démonstration : données simulées de 2015, fiches fictives. '
        "Mesures en moyenne sur 24 h.</p>")
