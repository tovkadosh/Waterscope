# Client Elasticsearch de WaterScope (calqué sur le TP Elasticsearch).
# Fonctions : santé du cluster, création de l'index, CRUD d'une mesure.
import os
from elasticsearch import Elasticsearch

# Adresse d'Elasticsearch : localhost sur le PC, "elasticsearch" dans Docker
ES_URL = os.environ.get("ES_URL", "http://localhost:9200")
INDEX = "waterbody_stats"

# Schéma de l'index : un document = une mesure d'un lac à une date
MAPPING = {
    "mappings": {
        "properties": {
            "waterbody_id": {"type": "keyword"},          # identifiant exact du lac
            "name": {"type": "text"},                     # nom du lac
            "timestamp": {"type": "date"},                # date de la mesure
            "surface_area_hectares": {"type": "float"},   # surface d'eau mesurée
            "geometry": {"type": "geo_shape"},            # polygone GeoJSON du lac
        }
    }
}


def connexion():
    return Elasticsearch(ES_URL)


# --- Santé du cluster ---
def sante_cluster(es):
    if not es.ping():
        return "injoignable"
    return es.cluster.health()["status"]   # green, yellow ou red


# --- Création de l'index ---
def creer_index(es):
    if es.indices.exists(index=INDEX):
        print("L'index existe déjà.")
    else:
        es.indices.create(index=INDEX, body=MAPPING)
        print("Index créé.")


# --- CRUD d'une mesure ---
def id_mesure(waterbody_id, date):
    # Un seul document par lac et par date : pas de doublon si on relance
    return f"{waterbody_id}_{date}"


def ajouter_mesure(es, mesure):                      # Create
    doc_id = id_mesure(mesure["waterbody_id"], mesure["timestamp"])
    es.index(index=INDEX, id=doc_id, document=mesure)
    return doc_id


def lire_mesure(es, doc_id):                         # Read
    return es.get(index=INDEX, id=doc_id)["_source"]


def modifier_mesure(es, doc_id, changements):        # Update
    es.update(index=INDEX, id=doc_id, doc=changements)


def supprimer_mesure(es, doc_id):                    # Delete
    es.delete(index=INDEX, id=doc_id)


# Petit essai : python es_client.py
if __name__ == "__main__":
    es = connexion()
    print("Santé du cluster :", sante_cluster(es))
    creer_index(es)

    essai = {
        "waterbody_id": "test",
        "name": "Lac de test",
        "timestamp": "2024-01-01",
        "surface_area_hectares": 100.0,
        "geometry": {"type": "Polygon",
                     "coordinates": [[[2.0, 48.0], [2.1, 48.0], [2.1, 48.1], [2.0, 48.0]]]},
    }
    doc_id = ajouter_mesure(es, essai)
    print("Créé :", lire_mesure(es, doc_id)["surface_area_hectares"], "ha")
    modifier_mesure(es, doc_id, {"surface_area_hectares": 120.0})
    print("Modifié :", lire_mesure(es, doc_id)["surface_area_hectares"], "ha")
    supprimer_mesure(es, doc_id)
    print("Supprimé.")
