"""Prépare Kibana : crée la « data view » waterbody_stats.

Une data view dit à Kibana : « lis l'index waterbody_stats,
et le temps est dans le champ timestamp ». Sans elle, Kibana ne peut pas tracer de courbe.
C'est la même chose que les clics « Stack Management > Data Views > Create data view ».
La courbe elle-même se fait ensuite à la main (voir le README).

Lancer avec :  python kibana_setup.py   (Kibana doit tourner : docker compose up -d)
"""
import requests

URL = "http://localhost:5601/api/data_views/data_view"

# Kibana refuse une requête qui modifie quelque chose si cet en-tête manque
# (c'est une protection de sécurité). La valeur n'a pas d'importance.
HEADERS = {"kbn-xsrf": "true"}

data_view = {
    "data_view": {
        "id": "waterbody_stats",         # un nom fixe pour la retrouver facilement
        "title": "waterbody_stats",      # l'index Elasticsearch à lire
        "timeFieldName": "timestamp",    # le champ qui sert d'axe du temps
    },
    "override": True,  # si elle existe déjà, on la remplace (pas d'erreur)
}

r = requests.post(URL, headers=HEADERS, json=data_view)  # json= : on envoie du JSON
if r.status_code == 200:
    print("Data view waterbody_stats prete dans Kibana.")
else:
    print("Erreur", r.status_code, ":", r.text[:300])
