# Dashboard WaterScope (Streamlit). Il appelle notre API Flask, pas Elasticsearch.
# Lancer avec :  streamlit run dashboard.py   (l'API doit tourner sur le port 5000)
import os

import pandas as pd
import requests
import streamlit as st

API_URL = os.environ.get("API_URL", "http://localhost:5000")

st.title("WaterScope : surface d'eau des lacs")

# --- 1. Courbe d'un lac (US4.1) ---
lacs = requests.get(f"{API_URL}/api/waterbodies").json()["lacs"]
lac = st.selectbox("Choisis un lac", lacs)                       # la liste déroulante

serie = requests.get(f"{API_URL}/api/waterbodies/{lac}/surface-area").json()["serie"]
df = pd.DataFrame(serie)
df["timestamp"] = pd.to_datetime(df["timestamp"])
st.subheader("Surface d'eau au cours du temps (hectares)")
st.line_chart(df, x="timestamp", y="surface_area_hectares")

# --- 2. Tableau des lacs en risque de sécheresse (US4.2) ---
st.subheader("Lacs en risque de sécheresse")
seuil = st.slider("Baisse minimale (%)", 5, 80, 40)
mois = st.slider("Sur combien de mois", 1, 24, 12)
risque = requests.get(f"{API_URL}/api/analytics/drought-risk",
                      params={"threshold": seuil, "months": mois}).json()
st.caption(f"Date de référence : {risque['date_reference']}")
st.dataframe(pd.DataFrame(risque["lacs"]))                       # tableau triable en cliquant

# --- 3. Anomalies (question avancée n°8) ---
st.subheader("Mesures anormales")
z = st.slider("Sensibilité (z-score)", 1.0, 4.0, 2.0)
anomalies = requests.get(f"{API_URL}/api/analytics/anomalies", params={"z": z}).json()
st.dataframe(pd.DataFrame(anomalies["anomalies"]))
