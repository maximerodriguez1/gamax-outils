"""Le contexte du bien pour l'avis de valeur (Gamax Academy) : plans et points d'intérêt.

Sources publiques, sans clé :
  - plans : Plan IGN de la Géoplateforme (data.geopf.fr, service WMS, image JPEG) ;
  - points d'intérêt : OpenStreetMap, par le service Overpass (overpass-api.de) ;
  - taux des crédits immobiliers : Banque de France, publiés par la BCE (data-api.ecb.europa.eu).
Chaque appel est gardé en cache sur l'ordinateur. Si une source ne répond pas, la fonction renvoie None
et le dossier se fait sans la page concernée.
"""

import hashlib
import json
import math
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

import comparables as c

WMS = "https://data.geopf.fr/wms-r?"
COUCHE_PLAN = "GEOGRAPHICALGRIDSYSTEMS.PLANIGNV2"
OVERPASS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"]
SOURCE_PLAN = "Plan IGN"
SOURCE_POI = "© les contributeurs d'OpenStreetMap"


def _cache(nom):
    os.makedirs(c.CACHE, exist_ok=True)
    return os.path.join(c.CACHE, nom)


def emprise(lat, lon, largeur_m, hauteur_m):
    """(sud, ouest, nord, est) d'un cadre de largeur_m × hauteur_m centré sur le point."""
    dlat = hauteur_m / 2 / 111320
    dlon = largeur_m / 2 / (111320 * math.cos(math.radians(lat)))
    return lat - dlat, lon - dlon, lat + dlat, lon + dlon


def plan(lat, lon, largeur_m, hauteur_m, px_largeur=1500):
    """Plan IGN centré sur le point : {"chemin", "emprise"} ou None. L'image a les proportions du cadre."""
    px_hauteur = max(1, round(px_largeur * hauteur_m / largeur_m))
    s, o, n, e = emprise(lat, lon, largeur_m, hauteur_m)
    params = {"SERVICE": "WMS", "VERSION": "1.3.0", "REQUEST": "GetMap", "LAYERS": COUCHE_PLAN, "STYLES": "",
              "CRS": "EPSG:4326", "BBOX": f"{s:.6f},{o:.6f},{n:.6f},{e:.6f}", "WIDTH": px_largeur,
              "HEIGHT": px_hauteur, "FORMAT": "image/jpeg"}
    url = WMS + urllib.parse.urlencode(params)
    chemin = _cache("plan-" + hashlib.sha1(url.encode()).hexdigest()[:16] + ".jpg")
    if not (os.path.exists(chemin) and os.path.getsize(chemin) > 1000):
        try:
            code, corps = c.telecharger(url, timeout=60)
        except c.ReseauIndisponible:
            return None
        if code != 200 or corps[:2] != b"\xff\xd8":
            return None
        with open(chemin, "wb") as fh:
            fh.write(corps)
    return {"chemin": chemin, "emprise": (s, o, n, e), "source": SOURCE_PLAN}


def position_sur_plan(emprise_plan, x, y, largeur, hauteur, lat, lon):
    """Coordonnées (x, y) sur la page d'un point du plan posé dans le cadre (x, y, largeur, hauteur), ou None hors cadre."""
    s, o, n, e = emprise_plan
    if not (s <= lat <= n and o <= lon <= e):
        return None
    return x + (lon - o) / (e - o) * largeur, y + (n - lat) / (n - s) * hauteur


# --------------------------------------------------------------------------- points d'intérêt

CATEGORIES = {
    "Transports": [("railway", "station"), ("railway", "halt"), ("station", "subway"), ("railway", "tram_stop"),
                   ("amenity", "bus_station")],
    "Commerces": [("shop", "supermarket"), ("shop", "convenience"), ("shop", "bakery"), ("shop", "butcher"),
                  ("shop", "greengrocer"), ("amenity", "marketplace")],
    "Écoles": [("amenity", "kindergarten"), ("amenity", "school"), ("amenity", "college"),
               ("amenity", "university")],
    "Santé et loisirs": [("amenity", "pharmacy"), ("amenity", "doctors"), ("amenity", "clinic"),
                         ("leisure", "park"), ("leisure", "sports_centre"), ("amenity", "library"),
                         ("amenity", "cinema")],
}
ARRETS_DE_BUS = ("highway", "bus_stop")  # seulement s'il manque des transports


def _requete(lat, lon, rayon):
    morceaux = []
    for filtres in list(CATEGORIES.values()) + [[ARRETS_DE_BUS]]:
        for k, v in filtres:
            morceaux.append(f'nwr(around:{rayon},{lat:.5f},{lon:.5f})["{k}"="{v}"]["name"];')
    return "[out:json][timeout:40];(" + "".join(morceaux) + ");out center tags;"


def _categorie(tags):
    for nom, filtres in CATEGORIES.items():
        if any(tags.get(k) == v for k, v in filtres):
            return nom
    if tags.get(ARRETS_DE_BUS[0]) == ARRETS_DE_BUS[1]:
        return "Arrêts de bus"
    return None


def _overpass(requete, essais=3):
    """Envoie la requête aux serveurs Overpass (souvent saturés : 429, 502, 504) ; renvoie les éléments ou None."""
    corps = urllib.parse.urlencode({"data": requete}).encode()
    for n in range(essais):
        for serveur in OVERPASS:
            req = urllib.request.Request(serveur, data=corps, headers=c.ENTETES)
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    return json.loads(r.read().decode("utf-8")).get("elements", [])
            except (urllib.error.URLError, OSError, ValueError):
                continue
        time.sleep(3 * (n + 1))
    return None


def points_interet(lat, lon, rayon=800, par_categorie=5):
    """{"Transports": [{"nom", "distance_m", "lat", "lon"}, …], "Commerces": …, "Écoles": …} ou None.

    Les 5 plus proches de chaque catégorie, sans doublon de nom ; les arrêts de bus complètent les transports.
    """
    requete = _requete(lat, lon, rayon)
    chemin = _cache("poi-" + hashlib.sha1(requete.encode()).hexdigest()[:16] + ".json")
    if os.path.exists(chemin):
        with open(chemin, encoding="utf-8") as fh:
            elements = json.load(fh)
    else:
        elements = _overpass(requete)
        if elements is None:
            return None
        with open(chemin, "w", encoding="utf-8") as fh:
            json.dump(elements, fh)
    vus, par_cat = set(), {}
    for el in elements:
        tags = el.get("tags") or {}
        cat = _categorie(tags)
        la, lo = el.get("lat"), el.get("lon")
        if la is None and el.get("center"):
            la, lo = el["center"]["lat"], el["center"]["lon"]
        nom = (tags.get("name") or "").strip()
        if not cat or la is None or not nom:
            continue
        if tags.get("railway") in ("station", "halt") and tags.get("station") != "subway" and "gare" not in nom.lower():
            nom = f"Gare {'d’' if nom[:1].lower() in 'aeiouyéèh' else 'de '}{nom}"
        elif tags.get("station") == "subway" and "métro" not in nom.lower():
            nom = f"Métro {nom}"
        elif tags.get("railway") == "tram_stop" and "tram" not in nom.lower():
            nom = f"Tram {nom}"
        if cat == "Arrêts de bus":
            nom = re.sub(r"\s*[-–]?\s*(quai|qu\.)\s*\w+$", "", nom, flags=re.I).strip()
        d = c.distance_m(lat, lon, la, lo)
        cle = (cat, nom.lower())
        if cle in vus:
            continue
        vus.add(cle)
        par_cat.setdefault(cat, []).append({"nom": nom, "distance_m": int(round(d / 10) * 10), "lat": la, "lon": lo})
    out = {}
    for cat in CATEGORIES:
        out[cat] = sorted(par_cat.get(cat, []), key=lambda p: p["distance_m"])[:par_categorie]
    manque = par_categorie - len(out["Transports"])
    if manque > 0:
        bus = sorted(par_cat.get("Arrêts de bus", []), key=lambda p: p["distance_m"])[:min(manque, 3)]
        out["Transports"] += [dict(p, nom=f"Arrêt {p['nom']}") for p in bus]
        out["Transports"].sort(key=lambda p: p["distance_m"])
    return out if any(out.values()) else None


# --------------------------------------------------------------------------- INSEE (API Melodi, sans clé)

MELODI = "https://api.insee.fr/melodi/data/"
SOURCE_RP = "Insee, recensement de la population"
SOURCE_FILOSOFI = "Insee-DGFiP-Cnaf-Cnav-CCMSA, Filosofi"
_HORS_CRITERES = {"GEO", "TIME_PERIOD", "FREQ", "RP_MEASURE", "OCS", "UNIT_MEASURE"}


def _melodi(jeu, geo, **filtres):
    """Observations d'un jeu Melodi pour un territoire (COM-80021, ARM-69383, FRANCE-F…) ; liste vide si rien."""
    params = [("GEO", geo)] + list(filtres.items())
    url = MELODI + jeu + "?" + urllib.parse.urlencode(params)
    chemin = _cache("insee-" + hashlib.sha1(url.encode()).hexdigest()[:16] + ".json")
    if os.path.exists(chemin):
        with open(chemin, encoding="utf-8") as fh:
            return json.load(fh)
    for essai in range(3):
        try:
            code, corps = c.telecharger(url, timeout=30)
        except c.ReseauIndisponible:
            return []
        if code == 429:
            time.sleep(2 * (essai + 1))
            continue
        if code != 200:
            return []
        try:
            obs = json.loads(corps.decode("utf-8")).get("observations", [])
        except ValueError:
            return []
        with open(chemin, "w", encoding="utf-8") as fh:
            json.dump(obs, fh)
        return obs
    return []


def _repartition(obs, dimension, filtres):
    """{modalité: valeur} pour la dimension voulue, les autres au total (_T), dernière année disponible."""
    annees = sorted({o["dimensions"].get("TIME_PERIOD", "") for o in obs})
    out = {}
    for o in obs:
        dm = o["dimensions"]
        if annees and dm.get("TIME_PERIOD") != annees[-1]:
            continue
        if any(dm.get(k) != v for k, v in filtres.items() if k in dm):
            continue
        if any(v != "_T" for k, v in dm.items() if k not in _HORS_CRITERES and k != dimension and k not in filtres):
            continue
        val = ((o.get("measures") or {}).get("OBS_VALUE_NIVEAU") or {}).get("value")
        if val is not None and dimension in dm:
            out[dm[dimension]] = val
    return out, (annees[-1] if annees else None)


def _parts(rep, ordre):
    """[(libellé, part en %, nombre)] dans l'ordre voulu, parts calculées sur le total de la répartition."""
    total = rep.get("_T") or sum(rep.get(k, 0) for k, _ in ordre)
    if not total:
        return []
    return [(lib, round(100 * rep.get(k, 0) / total), round(rep.get(k, 0))) for k, lib in ordre]


PIECES = [("R1", "1 p."), ("R2", "2 p."), ("R3", "3 p."), ("R4", "4 p."), ("R5", "5 p."), ("R_GE6", "6 p. et +")]
SURFACES = [("LT30", "< 30 m²"), ("30T39", "30-39"), ("40T59", "40-59"), ("60T79", "60-79"), ("80T99", "80-99"),
            ("100T119", "100-119"), ("GE120", "120 m² et +")]
EPOQUES = [("Y_LT1919", "avant 1919"), ("Y1919T1945", "1919-45"), ("Y1946T1970", "1946-70"),
           ("Y1971T1990", "1971-90"), ("Y1991T2005", "1991-2005"), ("Y2006TAAAA", "2006 et après")]
AGES = [("Y15T24", "15-24 ans"), ("Y25T39", "25-39 ans"), ("Y40T54", "40-54 ans"), ("Y55T64", "55-64 ans"),
        ("Y65T79", "65-79 ans"), ("Y_GE80", "80 ans et +")]
TAILLES = [("P1", "1 personne"), ("P2", "2 personnes"), ("P3", "3 personnes"), ("P4", "4 personnes"),
           ("P5", "5 personnes"), ("P_GE6", "6 et +")]
CSP = [("1", "Agriculteurs"), ("2", "Artisans, commerçants"), ("3", "Cadres"), ("4", "Prof. intermédiaires"),
       ("5", "Employés"), ("6", "Ouvriers"), ("7", "Retraités"), ("9", "Autres inactifs")]
STATUTS = [("100", "Propriétaires"), ("211", "Locataires (privé)"), ("212_222", "Locataires (meublé)"),
           ("221", "Locataires HLM"), ("300", "Logés gratuitement")]


def code_geo(code_commune):
    """Code Melodi : arrondissement pour Paris, Lyon, Marseille (ARM-75116), sinon commune (COM-80021)."""
    if code_commune[:3] in ("751", "693", "132") and code_commune not in ("75056", "69123", "13055"):
        return f"ARM-{code_commune}"
    return f"COM-{code_commune}"


def insee(code_commune, type_bien="appartement"):
    """Chiffres du recensement et des revenus pour la commune ; None si l'INSEE ne répond pas.

    Toutes les répartitions portent sur les résidences principales du type du bien (appartements ou maisons).
    """
    geo, tdw = code_geo(code_commune), ("2" if type_bien == "appartement" else "1")
    pop = _melodi("DS_RP_POPULATION_PRINC", geo, TIME_PERIOD="2023", AGE="_T", SEX="_T")
    log = _melodi("DS_RP_LOGEMENT_PRINC", geo, TIME_PERIOD="2023", RP_MEASURE="DWELLINGS")
    if not log:
        return None

    def un(obs, **crit):
        for o in obs:
            dm = o["dimensions"]
            if all(dm.get(k) == v for k, v in crit.items()) and all(
                    v == "_T" for k, v in dm.items() if k not in _HORS_CRITERES and k not in crit):
                return ((o.get("measures") or {}).get("OBS_VALUE_NIVEAU") or {}).get("value")
        return None

    ocs_total = {"OCS": "_T"}
    res = {"annee": "2023", "geo": geo, "type": type_bien,
           "habitants": round(un(pop) or 0) or None,
           "logements": round(un(log, **ocs_total) or 0) or None,
           "maisons": round(un(log, TDW="1", **ocs_total) or 0) or None,
           "appartements": round(un(log, TDW="2", **ocs_total) or 0) or None,
           "residences_principales": round(un(log, OCS="DW_MAIN") or 0) or None,
           "residences_secondaires": round(un(log, OCS="DW_SEC_DW_OCC") or 0) or None,
           "vacants": round(un(log, OCS="DW_VAC") or 0) or None,
           "hlm": round(un(log, OCS="DW_MAIN", TSH="221") or 0) or None}

    caract = dict(TDW=tdw, OCS="DW_MAIN", L_STAY="_T", TSH="_T", LIFT="_T")
    rep = {}
    for nom, jeu, dim, filtres, ordre in (
            ("pieces", "DS_RP_TD_LOGEMENT_CARACT_PRINC", "NOR", dict(caract, NOC="_T", BUILD_END="_T"), PIECES),
            ("epoques", "DS_RP_TD_LOGEMENT_CARACT_PRINC", "BUILD_END", dict(caract, NOR="_T", NOC="_T"), EPOQUES),
            ("tailles", "DS_RP_TD_LOGEMENT_CARACT_PRINC", "NOC", dict(caract, NOR="_T", BUILD_END="_T"), TAILLES),
            ("surfaces", "DS_RP_TD_LOGEMENT_PCS_COMP", "UFS", dict(TDW=tdw, PCS="_T"), SURFACES),
            ("csp", "DS_RP_TD_LOGEMENT_PCS_COMP", "PCS", dict(TDW=tdw, UFS="_T"), CSP),
            ("ages", "DS_RP_TD_LOGEMENT_AGE_PRINC", "AGE", dict(TDW=tdw, NOR="_T", TSH="_T"), AGES),
            ("statuts", "DS_RP_TD_LOGEMENT_AGE_PRINC", "TSH", dict(TDW=tdw, NOR="_T", AGE="_T"), STATUTS)):
        obs = _melodi(jeu, geo, **filtres)
        r, _ = _repartition(obs, dim, filtres)
        rep[nom] = _parts(r, ordre)
    for nom, jeu, dim, filtres, ordre in (
            ("pieces", "DS_RP_TD_LOGEMENT_CARACT_PRINC", "NOR", dict(caract, NOC="_T", BUILD_END="_T"), PIECES),
            ("surfaces", "DS_RP_TD_LOGEMENT_PCS_COMP", "UFS", dict(TDW=tdw, PCS="_T"), SURFACES)):
        r, _ = _repartition(_melodi(jeu, "FRANCE-F", **filtres), dim, filtres)
        rep[nom + "_france"] = _parts(r, ordre)
    res.update(rep)

    fil = _melodi("DS_FILOSOFI_CC", geo)
    fr = _melodi("DS_FILOSOFI_CC", "FRANCE-FM")

    def mesure_filo(obs, m):
        for o in obs:
            if o["dimensions"].get("FILOSOFI_MEASURE") == m:
                return ((o.get("measures") or {}).get("OBS_VALUE_NIVEAU") or {}).get("value")
        return None
    res["revenu_median"] = mesure_filo(fil, "MED_SL")
    res["taux_pauvrete"] = mesure_filo(fil, "PR_MD60")
    res["revenu_median_france"] = mesure_filo(fr, "MED_SL")
    res["annee_revenus"] = next((o["dimensions"].get("TIME_PERIOD") for o in fil), None)
    return res


# --------------------------------------------------------------------------- DPE (ADEME, sans clé)

ADEME = "https://data.ademe.fr/data-fair/api/v1/datasets/dpe03existant/values_agg?"
SOURCE_DPE = "ADEME, DPE des logements existants (depuis juillet 2021)"
CLASSES = "ABCDEFG"


def _agregat_dpe(requete):
    params = {"field": "etiquette_dpe", "size": 0, "agg_size": 10}
    if requete:
        params["qs"] = requete
    url = ADEME + urllib.parse.urlencode(params)
    chemin = _cache("dpe-" + hashlib.sha1(url.encode()).hexdigest()[:16] + ".json")
    if os.path.exists(chemin):
        with open(chemin, encoding="utf-8") as fh:
            return json.load(fh)
    try:
        code, corps = c.telecharger(url, timeout=60)
    except c.ReseauIndisponible:
        return None
    if code != 200:
        return None
    try:
        aggs = {a["value"]: a["total"] for a in json.loads(corps.decode("utf-8")).get("aggs", [])}
    except (ValueError, KeyError, TypeError):
        return None
    with open(chemin, "w", encoding="utf-8") as fh:
        json.dump(aggs, fh)
    return aggs


def dpe(code_commune, type_bien="appartement"):
    """Étiquettes DPE des logements du même type dans la commune (et en France) : parts de A à G, ou None."""
    genre = "appartement" if type_bien == "appartement" else "maison"
    ici = _agregat_dpe(f"code_insee_ban:{code_commune} AND type_batiment:{genre}")
    if not ici or sum(ici.get(k, 0) for k in CLASSES) < 30:
        return None
    france = _agregat_dpe(f"type_batiment:{genre}")

    def parts(aggs):
        total = sum(aggs.get(k, 0) for k in CLASSES)
        return [(k, round(100 * aggs.get(k, 0) / total), aggs.get(k, 0)) for k in CLASSES] if total else []
    total = sum(ici.get(k, 0) for k in CLASSES)
    return {"type": genre, "total": total, "classes": parts(ici), "france": parts(france) if france else [],
            "part_f_g": round(100 * (ici.get("F", 0) + ici.get("G", 0)) / total),
            "part_f_g_france": (round(100 * (france.get("F", 0) + france.get("G", 0))
                                      / sum(france.get(k, 0) for k in CLASSES)) if france else None)}


# --------------------------------------------------------------------------- taux des crédits immobiliers

# Taux moyen des nouveaux crédits à l'habitat aux particuliers en France (taux annuel, mensuel), collecté par la
# Banque de France et publié par la BCE en accès libre.
SERIE_TAUX = "https://data-api.ecb.europa.eu/service/data/MIR/M.FR.B.A2C.AM.R.A.2250.EUR.N"
SOURCE_TAUX = "Banque de France (données publiées par la Banque centrale européenne)"


def taux_credit():
    """{"serie": [("2025-10", 2.99), …, ("2026-10", 3.23)], "source"} : les 13 derniers mois, ou None."""
    chemin = _cache("taux-" + time.strftime("%Y-%m-%d") + ".json")
    if os.path.exists(chemin):
        with open(chemin, encoding="utf-8") as fh:
            serie = [tuple(x) for x in json.load(fh)]
    else:
        try:
            code, corps = c.telecharger(SERIE_TAUX + "?format=csvdata&detail=dataonly&lastNObservations=13", timeout=30)
        except c.ReseauIndisponible:
            return None
        if code != 200 or not corps:
            return None
        lignes = corps.decode("utf-8", "replace").strip().splitlines()
        tete = lignes[0].split(",")
        if "TIME_PERIOD" not in tete or "OBS_VALUE" not in tete:
            return None
        ip, iv = tete.index("TIME_PERIOD"), tete.index("OBS_VALUE")
        serie = []
        for l in lignes[1:]:
            morceaux = l.split(",")
            try:
                serie.append((morceaux[ip], float(morceaux[iv])))
            except (IndexError, ValueError):
                continue
        serie = sorted(serie)[-13:]
        if len(serie) < 13:
            return None
        with open(chemin, "w", encoding="utf-8") as fh:
            json.dump(serie, fh)
    return {"serie": serie, "source": SOURCE_TAUX}
