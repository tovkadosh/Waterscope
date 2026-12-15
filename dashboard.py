# Dashboard WaterScope (Streamlit). Il appelle notre API Flask, pas Elasticsearch.
# Lancer avec :  streamlit run dashboard.py   (l'API doit tourner sur le port 5000)
import math
import os

import altair as alt
import pandas as pd
import pydeck as pdk
import requests
import streamlit as st

API_URL = os.environ.get("API_URL", "http://localhost:5000")
MOIS = ["Janv.", "Févr.", "Mars", "Avril", "Mai", "Juin",
        "Juil.", "Août", "Sept.", "Oct.", "Nov.", "Déc."]

st.set_page_config(page_title="WaterScope", page_icon="💧", layout="wide")


def api(route, **params):
    """Appelle une route de notre API et renvoie la réponse JSON."""
    return requests.get(f"{API_URL}{route}", params=params).json()


# =====================================================================
# Barre latérale : choix du lac et de la période
# =====================================================================
st.sidebar.title("💧 WaterScope")
st.sidebar.write("Surface d'eau des lacs mesurée par le satellite **Sentinel-2**.")

lacs = api("/api/waterbodies")["lacs"]
noms = {lac: api(f"/api/waterbodies/{lac}")["name"] for lac in lacs}
lac_id = st.sidebar.selectbox("Lac", lacs, format_func=lambda lac: noms[lac])
lac = api(f"/api/waterbodies/{lac_id}")

serie = pd.DataFrame(api(f"/api/waterbodies/{lac_id}/surface-area")["serie"])
serie["date"] = pd.to_datetime(serie["timestamp"])
serie["surface_km2"] = serie["surface_area_hectares"] / 100      # 1 km² = 100 hectares

annee_min, annee_max = int(serie["date"].dt.year.min()), int(serie["date"].dt.year.max())
if annee_min < annee_max:
    debut, fin = st.sidebar.slider("Période", annee_min, annee_max, (annee_min, annee_max))
    serie = serie[(serie["date"].dt.year >= debut) & (serie["date"].dt.year <= fin)]

st.sidebar.caption("1 km² = 100 hectares. Les dates sans mesure étaient trop nuageuses.")

# =====================================================================
# En-tête et chiffres clés
# =====================================================================
st.title(f"💧 {lac['name']}")
st.caption("Évolution de la surface d'eau visible depuis l'espace.")

derniere = serie.iloc[-1]
vs = api(f"/api/waterbodies/{lac_id}/vs-historical")                # question 2

c1, c2, c3, c4 = st.columns(4)
c1.metric("Dernière mesure", f"{derniere['surface_km2']:.0f} km²",
          help=f"Mesure du {derniere['date']:%d/%m/%Y}")
if "erreur" not in vs:
    c2.metric("Moyenne de ce mois-ci", f"{vs['moyenne_historique'] / 100:.0f} km²",
              help="Moyenne des autres années pour le même mois")
    c3.metric("Écart à la normale", f"{vs['ecart_pct']:+.1f} %", delta=f"{vs['ecart_pct']:+.1f} %")
c4.metric("Nombre de mesures", len(serie))

# =====================================================================
# Carte du lac + courbe
# =====================================================================
col_carte, col_courbe = st.columns([1, 2])

with col_carte:
    st.subheader("🗺️ Où est le lac ?")
    points = lac["geometry"]["coordinates"][0]                     # [longitude, latitude]
    lons, lats = [p[0] for p in points], [p[1] for p in points]
    taille = max(max(lons) - min(lons), max(lats) - min(lats))      # taille de la zone en degrés
    vue = pdk.ViewState(longitude=sum(lons) / len(lons), latitude=sum(lats) / len(lats),
                        zoom=math.log2(360 / taille) - 1.2)
    zone = pdk.Layer("PolygonLayer", data=[{"polygone": points, "nom": lac["name"]}],
                     get_polygon="polygone", filled=False,
                     get_line_color=[229, 57, 53], line_width_min_pixels=3, pickable=True)
    st.pydeck_chart(pdk.Deck(layers=[zone], initial_view_state=vue, tooltip={"text": "{nom}"},
                             map_style=f"{API_URL}/api/carte-style"))    # terre verte, eau bleue
    st.caption("🟩 Terre   🟦 Eau   🟥 Zone surveillée par le satellite")

with col_courbe:
    st.subheader("📈 Surface d'eau au cours du temps")
    anomalies = pd.DataFrame(api("/api/analytics/anomalies")["anomalies"])   # question 8
    courbe = alt.Chart(serie).mark_line(point=True, color="#1e88e5").encode(
        x=alt.X("date:T", title="Date"),
        y=alt.Y("surface_km2:Q", title="Surface d'eau (km²)", scale=alt.Scale(zero=False)),
        tooltip=[alt.Tooltip("date:T", title="Date", format="%d/%m/%Y"),
                 alt.Tooltip("surface_km2:Q", title="Surface (km²)", format=".0f")],
    )
    if not anomalies.empty:
        anomalies = anomalies[anomalies["waterbody_id"] == lac_id].copy()
        anomalies["date"] = pd.to_datetime(anomalies["date"])
        anomalies["surface_km2"] = anomalies["surface"] / 100
        courbe = courbe + alt.Chart(anomalies).mark_circle(size=150, color="#e53935").encode(
            x="date:T", y="surface_km2:Q",
            tooltip=[alt.Tooltip("date:T", title="Mesure anormale", format="%d/%m/%Y")])
    st.altair_chart(courbe, width="stretch")
    st.caption("🔴 Points rouges : mesures anormales (souvent des nuages mal filtrés).")

# =====================================================================
# Analyses détaillées, une par onglet
# =====================================================================
st.divider()
onglet1, onglet2, onglet3, onglet4 = st.tabs(
    ["🏜️ Risque de sécheresse", "⚡ Changements rapides", "📅 Cycle saisonnier", "🔍 Mesures anormales"])

with onglet1:                                                        # question 3
    st.write("Un lac est **à risque** si sa surface a baissé de plus du seuil choisi sur la période.")
    a, b = st.columns(2)
    seuil = a.slider("Baisse minimale (%)", 5, 80, 40)
    mois = b.slider("Sur combien de mois", 2, 24, 12)
    risque = api("/api/analytics/drought-risk", threshold=seuil, months=mois)
    tableau = pd.DataFrame([{
        "Lac": noms.get(l["waterbody_id"], l["waterbody_id"]),
        "Évolution (%)": l["variation_pct"],
        "Statut": "⚠️ À risque" if l["risque_secheresse"] else "✅ Normal",
    } for l in risque["lacs"]])
    st.dataframe(tableau, hide_index=True, width="stretch",
                 column_config={"Évolution (%)": st.column_config.NumberColumn(format="%+.1f %%")})
    st.caption(f"Comparaison avec la dernière mesure, du {risque['date_reference']}.")

with onglet2:                                                        # question 4
    st.write("Variations brutales de surface entre deux mesures proches.")
    a, b = st.columns(2)
    seuil_r = a.slider("Variation minimale (%)", 5, 80, 25)
    jours = b.slider("En moins de (jours)", 5, 90, 30)
    rapides = pd.DataFrame(api("/api/analytics/rapid-change", threshold=seuil_r, days=jours)["alertes"])
    if rapides.empty:
        st.success("Aucun changement rapide détecté.")
    else:
        rapides["Lac"] = rapides["waterbody_id"].map(noms)
        st.dataframe(rapides[["Lac", "du", "au", "variation_pct"]].rename(
                         columns={"du": "Du", "au": "Au", "variation_pct": "Variation (%)"}),
                     hide_index=True, width="stretch")

with onglet3:                                                        # question 5
    st.write("Surface moyenne pour chaque mois de l'année : on voit quand le lac se remplit et se vide.")
    cycle = pd.DataFrame(api(f"/api/waterbodies/{lac_id}/seasonal-cycle")["cycle"])
    cycle["Mois"] = [MOIS[int(m) - 1] for m in cycle["mois"]]
    cycle["Surface (km²)"] = cycle["moyenne"] / 100
    st.altair_chart(alt.Chart(cycle).mark_bar(color="#1e88e5").encode(
        x=alt.X("Mois:N", sort=MOIS), y=alt.Y("Surface (km²):Q", scale=alt.Scale(zero=False)),
        tooltip=["Mois", alt.Tooltip("Surface (km²):Q", format=".0f")]), width="stretch")

with onglet4:                                                        # question 8
    st.write("Mesures très différentes des autres années pour le même mois (z-score).")
    z = st.slider("Sensibilité (plus petit = plus d'alertes)", 1.0, 4.0, 2.0)
    anomalies_z = pd.DataFrame(api("/api/analytics/anomalies", z=z)["anomalies"])
    if anomalies_z.empty:
        st.success("Aucune mesure anormale.")
    else:
        anomalies_z["Lac"] = anomalies_z["waterbody_id"].map(noms)
        st.dataframe(anomalies_z[["Lac", "date", "surface", "moyenne_du_mois", "z_score"]].rename(
                         columns={"date": "Date", "surface": "Surface (ha)",
                                  "moyenne_du_mois": "Moyenne du mois (ha)", "z_score": "Z-score"}),
                     hide_index=True, width="stretch")
