# API web de WaterScope (Flask, comme dans le TP Docker).
# Elle lit les mesures dans Elasticsearch (pas Sentinel Hub) 
# Elle reçoit aussi de nouveaux lacs à surveiller (POST /api/waterbodies).
from flask import Flask, jsonify, request

from es_client import connexion, creer_index, INDEX

app = Flask(__name__)
es = connexion()


def lire_mesures(lac_id=None):
    """Toutes les mesures (d'un lac, ou de tous), de la plus ancienne à la plus récente."""
    query = {"term": {"waterbody_id": lac_id}} if lac_id else {"match_all": {}}
    rep = es.search(index=INDEX, query=query, sort=[{"timestamp": {"order": "asc"}}],
                    _source=["waterbody_id", "name", "timestamp", "surface_area_hectares"],
                    size=10000)
    return [hit["_source"] for hit in rep["hits"]["hits"]]


# --- Réception d'un nouveau lac : on lance l'ingestion Sentinel Hub ---
@app.route("/api/waterbodies", methods=["POST"])
def ajouter_lac():
    from ingestion import ingerer_lac     # importé ici : seulement utile pour cette route
    lac = request.get_json()             # {"id", "name", "geometry", "annee_debut", "annee_fin"}
    creer_index(es)
    ingerer_lac(es, lac["id"], lac["name"], lac["geometry"], lac["annee_debut"], lac["annee_fin"])
    return jsonify({"message": f"Lac {lac['id']} ingéré"}), 201


# --- Liste des lacs suivis (pour la liste déroulante du dashboard) ---
@app.route("/api/waterbodies")
def liste_lacs():
    rep = es.search(index=INDEX, size=0, aggs={"par_lac": {"terms": {"field": "waterbody_id"}}})
    lacs = [b["key"] for b in rep["aggregations"]["par_lac"]["buckets"]]
    return jsonify({"lacs": lacs})


# --- Fiche d'un lac : son nom et son polygone (pour la carte du dashboard) ---
@app.route("/api/waterbodies/<lac_id>")
def fiche_lac(lac_id):
    rep = es.search(index=INDEX, query={"term": {"waterbody_id": lac_id}},
                    sort=[{"timestamp": {"order": "desc"}}], size=1)
    if not rep["hits"]["hits"]:
        return jsonify({"erreur": "lac inconnu"}), 404
    doc = rep["hits"]["hits"][0]["_source"]
    return jsonify({"waterbody_id": lac_id, "name": doc["name"], "geometry": doc["geometry"]})


# --- Q1 : série temporelle de la surface d'un lac ---
# Exemple : /api/waterbodies/lake_mead/surface-area?start=2023-01-01&end=2024-12-31
@app.route("/api/waterbodies/<lac_id>/surface-area")
def surface_area(lac_id):
    start = request.args.get("start", "1900-01-01")
    end = request.args.get("end", "2100-01-01")
    query = {"bool": {"must": [                                  # comme la section 2.2 du TP
        {"term": {"waterbody_id": lac_id}},
        {"range": {"timestamp": {"gte": start, "lte": end}}},
    ]}}
    rep = es.search(index=INDEX, query=query, sort=[{"timestamp": {"order": "asc"}}],
                    _source=["timestamp", "surface_area_hectares"], size=10000)
    serie = [hit["_source"] for hit in rep["hits"]["hits"]]
    return jsonify({"waterbody_id": lac_id, "serie": serie})


# --- Q2 : dernière mesure comparée à la moyenne historique du même mois ---
@app.route("/api/waterbodies/<lac_id>/vs-historical")
def vs_historical(lac_id):
    mesures = lire_mesures(lac_id)
    if not mesures:
        return jsonify({"erreur": "lac inconnu"}), 404
    derniere = mesures[-1]
    mois = derniere["timestamp"][5:7]                           # "2024-07-11" -> "07"
    meme_mois = [m["surface_area_hectares"] for m in mesures[:-1] if m["timestamp"][5:7] == mois]
    if not meme_mois:
        return jsonify({"erreur": "pas d'historique pour ce mois"}), 404
    moyenne = sum(meme_mois) / len(meme_mois)
    ecart = (derniere["surface_area_hectares"] - moyenne) / moyenne * 100
    return jsonify({"waterbody_id": lac_id, "date": derniere["timestamp"],
                    "surface_actuelle": derniere["surface_area_hectares"],
                    "moyenne_historique": round(moyenne, 1), "ecart_pct": round(ecart, 1)})


# --- Q3 : lacs en risque de sécheresse (baisse de plus de X % en N mois) ---

@app.route("/api/analytics/drought-risk")
def drought_risk():
    seuil = float(request.args.get("threshold", 40))
    mois = int(request.args.get("months", 12))
    # Date de référence : la dernière mesure enregistrée
    derniere = es.search(index=INDEX, sort=[{"timestamp": {"order": "desc"}}], size=1)
    ref = derniere["hits"]["hits"][0]["_source"]["timestamp"]

    rep = es.search(index=INDEX, size=0, aggs={
        "par_lac": {
            "terms": {"field": "waterbody_id"},
            "aggs": {
                "periodes": {
                    "date_range": {"field": "timestamp", "ranges": [
                        {"key": "avant", "from": f"{ref}||-{mois}M", "to": f"{ref}||-{mois - 1}M"},
                        {"key": "apres", "from": f"{ref}||-1M", "to": f"{ref}||+1d"},
                    ]},
                    "aggs": {"moyenne": {"avg": {"field": "surface_area_hectares"}}},
                },
                "variation_pct": {"bucket_script": {
                    "buckets_path": {"a": "periodes['avant']>moyenne",
                                     "b": "periodes['apres']>moyenne"},
                    "script": "(params.b - params.a) / params.a * 100",
                }},
            },
        }
    })
    resultats = []
    for lac in rep["aggregations"]["par_lac"]["buckets"]:
        if "variation_pct" not in lac:          # pas de données sur une des deux périodes
            continue
        variation = lac["variation_pct"]["value"]
        resultats.append({"waterbody_id": lac["key"], "variation_pct": round(variation, 1),
                          "risque_secheresse": variation <= -seuil})
    return jsonify({"date_reference": ref, "seuil_pct": seuil, "mois": mois, "lacs": resultats})


# --- Q4 : changements rapides (plus de X % en moins de N jours) ---
@app.route("/api/analytics/rapid-change")
def rapid_change():
    from datetime import date
    seuil = float(request.args.get("threshold", 25))
    jours = int(request.args.get("days", 30))
    alertes = []
    mesures = lire_mesures()
    for i in range(1, len(mesures)):
        avant, apres = mesures[i - 1], mesures[i]
        # On cherche la mesure précédente du même lac
        j = i - 1
        while j >= 0 and mesures[j]["waterbody_id"] != apres["waterbody_id"]:
            j -= 1
        if j < 0:
            continue
        avant = mesures[j]
        ecart_jours = (date.fromisoformat(apres["timestamp"][:10])
                       - date.fromisoformat(avant["timestamp"][:10])).days
        variation = ((apres["surface_area_hectares"] - avant["surface_area_hectares"])
                     / avant["surface_area_hectares"] * 100)
        if ecart_jours <= jours and abs(variation) > seuil:
            alertes.append({"waterbody_id": apres["waterbody_id"], "du": avant["timestamp"],
                            "au": apres["timestamp"], "variation_pct": round(variation, 1)})
    return jsonify({"seuil_pct": seuil, "jours": jours, "alertes": alertes})


# --- Q5 : cycle saisonnier (moyenne de chaque mois de l'année) ---
@app.route("/api/waterbodies/<lac_id>/seasonal-cycle")
def seasonal_cycle(lac_id):
    par_mois = {}
    for m in lire_mesures(lac_id):
        mois = m["timestamp"][5:7]
        par_mois.setdefault(mois, []).append(m["surface_area_hectares"])
    cycle = [{"mois": mois, "moyenne": round(sum(v) / len(v), 1)}
             for mois, v in sorted(par_mois.items())]
    return jsonify({"waterbody_id": lac_id, "cycle": cycle})


# --- Q8 (question avancée) : détection d'anomalies ---
# Une mesure est anormale si elle s'éloigne trop de la moyenne du même mois de l'année
# pour ce lac. On mesure cet écart en "z-score" : (valeur - moyenne) / écart-type.
# Exemple : /api/analytics/anomalies?z=2
@app.route("/api/analytics/anomalies")
def anomalies():
    from statistics import mean, pstdev
    seuil_z = float(request.args.get("z", 2))
    mesures = lire_mesures()

    # 1. On range les surfaces par lac et par mois : {("lake_mead", "07"): [...], ...}
    groupes = {}
    for m in mesures:
        cle = (m["waterbody_id"], m["timestamp"][5:7])
        groupes.setdefault(cle, []).append(m["surface_area_hectares"])

    # 2. Pour chaque mesure, on calcule son z-score dans son groupe
    resultats = []
    for m in mesures:
        valeurs = groupes[(m["waterbody_id"], m["timestamp"][5:7])]
        if len(valeurs) < 3 or pstdev(valeurs) == 0:   # pas assez d'historique
            continue
        z = (m["surface_area_hectares"] - mean(valeurs)) / pstdev(valeurs)
        if abs(z) > seuil_z:
            resultats.append({"waterbody_id": m["waterbody_id"], "date": m["timestamp"],
                              "surface": m["surface_area_hectares"],
                              "moyenne_du_mois": round(mean(valeurs), 1), "z_score": round(z, 2)})
    return jsonify({"seuil_z": seuil_z, "anomalies": resultats})


# --- Style de la carte du dashboard : terre en vert, eau en bleu ---
# Les formes (côtes, lacs, rivières, villes) viennent des tuiles gratuites de Carto ;
# ici on choisit seulement les couleurs.
@app.route("/api/carte-style")
def carte_style():
    carto = "carto"
    style = {
        "version": 8,
        "sources": {carto: {"type": "vector",
                            "url": "https://tiles.basemaps.cartocdn.com/vector/carto.streets/v1/tiles.json"}},
        "glyphs": "https://tiles.basemaps.cartocdn.com/fonts/{fontstack}/{range}.pbf",
        "layers": [
            {"id": "terre", "type": "background", "paint": {"background-color": "#8bc34a"}},
            {"id": "eau", "type": "fill", "source": carto, "source-layer": "water",
             "paint": {"fill-color": "#1e88e5"}},
            {"id": "rivieres", "type": "line", "source": carto, "source-layer": "waterway",
             "paint": {"line-color": "#1e88e5", "line-width": 1.5}},
            {"id": "frontieres", "type": "line", "source": carto, "source-layer": "boundary",
             "paint": {"line-color": "#558b2f", "line-dasharray": [2, 2]}},
            {"id": "villes", "type": "symbol", "source": carto, "source-layer": "place",
             "filter": ["in", "class", "city", "town"],
             "layout": {"text-field": "{name}", "text-font": ["Montserrat Medium"], "text-size": 12},
             "paint": {"text-color": "#1b3a1b", "text-halo-color": "#ffffff", "text-halo-width": 1}},
        ],
    }
    reponse = jsonify(style)
    reponse.headers["Access-Control-Allow-Origin"] = "*"   # autorise le dashboard à lire ce style
    return reponse


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
