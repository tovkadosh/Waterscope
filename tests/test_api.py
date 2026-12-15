# Tests de l'API avec des données "mock" : on remplace Elasticsearch par un faux,
# donc les tests marchent sans Docker et sans internet.
# Lancer avec :  python -m pytest
import api

# Fausses mesures : un lac qui baisse fortement, un lac stable
MESURES = [
    {"waterbody_id": "lac_a", "name": "Lac A", "timestamp": "2023-07-01", "surface_area_hectares": 1000.0},
    {"waterbody_id": "lac_a", "name": "Lac A", "timestamp": "2024-01-01", "surface_area_hectares": 900.0},
    {"waterbody_id": "lac_a", "name": "Lac A", "timestamp": "2024-01-20", "surface_area_hectares": 500.0},
    {"waterbody_id": "lac_a", "name": "Lac A", "timestamp": "2024-07-01", "surface_area_hectares": 400.0,
     "geometry": {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]}},
    {"waterbody_id": "lac_b", "name": "Lac B", "timestamp": "2024-07-01", "surface_area_hectares": 200.0},
]


class FauxElasticsearch:
    """Imite es.search : renvoie les fausses mesures, ou une agrégation pour la Q3."""

    def search(self, index, query=None, sort=None, size=10, aggs=None, _source=None):
        if aggs:   # Q3 : réponse d'agrégation toute faite
            return {"aggregations": {"par_lac": {"buckets": [
                {"key": "lac_a", "variation_pct": {"value": -60.0}},
                {"key": "lac_b", "variation_pct": {"value": -5.0}},
            ]}}}
        docs = MESURES
        if query and "term" in query:
            docs = [m for m in MESURES if m["waterbody_id"] == query["term"]["waterbody_id"]]
        if query and "bool" in query:
            lac = query["bool"]["must"][0]["term"]["waterbody_id"]
            docs = [m for m in MESURES if m["waterbody_id"] == lac]
        if sort and sort[0]["timestamp"]["order"] == "desc":
            docs = list(reversed(docs))
        return {"hits": {"hits": [{"_source": d} for d in docs[:size]]}}


def client(monkeypatch):
    monkeypatch.setattr(api, "es", FauxElasticsearch())
    return api.app.test_client()


def test_liste_lacs(monkeypatch):
    rep = client(monkeypatch).get("/api/waterbodies")
    assert rep.get_json()["lacs"] == ["lac_a", "lac_b"]


def test_q1_surface_area(monkeypatch):
    rep = client(monkeypatch).get("/api/waterbodies/lac_a/surface-area")
    assert rep.status_code == 200
    assert len(rep.get_json()["serie"]) == 4


def test_q2_vs_historical(monkeypatch):
    rep = client(monkeypatch).get("/api/waterbodies/lac_a/vs-historical")
    data = rep.get_json()
    assert data["moyenne_historique"] == 1000.0      # juillet 2023
    assert data["ecart_pct"] == -60.0                # 400 contre 1000


def test_q2_lac_inconnu(monkeypatch):
    rep = client(monkeypatch).get("/api/waterbodies/inconnu/vs-historical")
    assert rep.status_code == 404


def test_q3_drought_risk(monkeypatch):
    rep = client(monkeypatch).get("/api/analytics/drought-risk?threshold=40")
    lacs = {l["waterbody_id"]: l for l in rep.get_json()["lacs"]}
    assert lacs["lac_a"]["risque_secheresse"] is True
    assert lacs["lac_b"]["risque_secheresse"] is False


def test_q4_rapid_change(monkeypatch):
    rep = client(monkeypatch).get("/api/analytics/rapid-change?threshold=25&days=30")
    alertes = rep.get_json()["alertes"]
    assert len(alertes) == 1                         # 900 -> 500 en 19 jours
    assert alertes[0]["au"] == "2024-01-20"


def test_q5_seasonal_cycle(monkeypatch):
    rep = client(monkeypatch).get("/api/waterbodies/lac_a/seasonal-cycle")
    cycle = {c["mois"]: c["moyenne"] for c in rep.get_json()["cycle"]}
    assert cycle["07"] == 700.0                      # (1000 + 400) / 2
    assert cycle["01"] == 700.0                      # (900 + 500) / 2


def test_q8_anomalies(monkeypatch):
    c = client(monkeypatch)
    # 5 mesures en juillet : 4 normales autour de 1000 ha, 1 très basse
    juillets = [{"waterbody_id": "lac_a", "timestamp": f"{annee}-07-01", "surface_area_hectares": s}
                for annee, s in [(2020, 1000.0), (2021, 1010.0), (2022, 990.0), (2023, 1005.0), (2024, 300.0)]]
    monkeypatch.setattr(api, "lire_mesures", lambda lac_id=None: juillets)
    rep = c.get("/api/analytics/anomalies?z=1.5")
    anomalies = rep.get_json()["anomalies"]
    assert len(anomalies) == 1
    assert anomalies[0]["date"] == "2024-07-01"


def test_fiche_lac(monkeypatch):
    rep = client(monkeypatch).get("/api/waterbodies/lac_a")
    data = rep.get_json()
    assert data["name"] == "Lac A"
    assert data["geometry"]["type"] == "Polygon"
