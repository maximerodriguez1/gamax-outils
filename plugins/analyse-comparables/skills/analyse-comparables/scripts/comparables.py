#!/usr/bin/env python3
"""
Analyse des comparables (Gamax Academy), version 2.

Cherche les ventes réellement signées autour d'un bien (données publiques DVF),
garde celles qui ressemblent au bien, et calcule la fourchette de prix, l'écart
avec le prix demandé et la place du bien parmi les ventes.

Sources, toutes publiques (data.gouv.fr) :
  - les fichiers « geo-dvf » d'Etalab (une commune, une année, avec GPS) ;
  - les fichiers DVF bruts plus récents que geo-dvf (par exemple le 1er semestre
    de l'année en cours), localisés par la parcelle cadastrale ou par l'adresse.

Aucune dépendance : Python 3.8+ et la bibliothèque standard.

Trois façons de l'utiliser :
  1. Par l'adresse (il télécharge lui-même les ventes, il faut internet) :
     python3 comparables.py --adresse "14 rue Ferrandière 69002 Lyon" \
         --type appartement --surface 68 --pieces 3 --prix 379800 --prix-affiche 395000
  2. Avec des fichiers geo-dvf de commune déjà téléchargés (.csv ou .csv.gz) :
     python3 comparables.py --fichiers 69382-2024.csv 69382-2025.csv --type appartement ...
  3. Avec les ventes données par l'agent (CSV : date, prix, surface, et si
     possible pieces, adresse, distance_m) :
     python3 comparables.py --ventes ventes.csv --type appartement --surface 45 --prix 215000

Sortie : un résumé lisible (Markdown) sur la sortie standard, et toutes les
valeurs en JSON avec --json fichier.json.
Codes de sortie : 0 analyse faite, 2 zone non couverte par DVF,
3 pas d'accès à internet, 4 adresse introuvable, 1 autre erreur.
"""

import argparse
import csv
import gzip
import io
import json
import math
import os
import re
import statistics
import sys
import tempfile
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime

GEO_DVF = "https://files.data.gouv.fr/geo-dvf/latest/csv"  # ancien dossier par commune (archive, livraison d'avril 2026)
JEU_DVF = "https://www.data.gouv.fr/api/1/datasets/demandes-de-valeurs-foncieres/"
# geo-dvf d'Etalab depuis octobre 2026 : un fichier national par année ou semestre, interrogé commune par
# commune par le service tabulaire de data.gouv.fr (200 lignes par page au plus).
JEU_GEO = "https://www.data.gouv.fr/api/1/datasets/demandes-de-valeurs-foncieres-geolocalisees/"
TABULAIRE = "https://tabular-api.data.gouv.fr/api/resources/{rid}/data/"
COLONNES = ("id_mutation,date_mutation,nature_mutation,valeur_fonciere,adresse_numero,adresse_suffixe,"
            "adresse_nom_voie,code_postal,code_commune,nom_commune,id_parcelle,lot1_numero,lot1_surface_carrez,"
            "lot2_surface_carrez,lot3_surface_carrez,lot4_surface_carrez,lot5_surface_carrez,type_local,"
            "surface_reelle_bati,nombre_pieces_principales,code_nature_culture,surface_terrain,latitude,longitude")
# Fichiers connus (livraison d'octobre 2026), si la liste de data.gouv.fr ne répond pas : année -> (id, couvre jusqu'au)
RESSOURCES_CONNUES = {
    2021: ("57ec266f-be5f-4daf-a9ce-b3af60391708", date(2021, 12, 31)),
    2022: ("8e32f824-9382-40b3-b0f5-3997aa4c4351", date(2022, 12, 31)),
    2023: ("c7cc1608-2e27-4754-8f59-54391ef363c6", date(2023, 12, 31)),
    2024: ("e7421d40-c719-459c-a942-38d3a0a23fdf", date(2024, 12, 31)),
    2025: ("b3a0c6d2-2a5a-45a3-81a8-9e860caf5e14", date(2025, 12, 31)),
    2026: ("4fa87df4-ac08-447f-8460-2daed16c2cfb", date(2026, 6, 30)),
}
PAGE_TABULAIRE = 200
LECTURES_EN_PARALLELE = 6
RECHERCHE = ["https://data.geopf.fr/geocodage/search?", "https://api-adresse.data.gouv.fr/search/?"]
INVERSE = ["https://data.geopf.fr/geocodage/reverse?", "https://api-adresse.data.gouv.fr/reverse/?"]
ENTETES = {"User-Agent": "analyse-comparables/2.0 (skill Claude)"}
# Les seules adresses dont l'analyse a besoin dans claude.ai : www.data.gouv.fr et static.data.gouv.fr
# (fichiers bruts récents) y coupent la connexion, le programme s'en passe.
DOMAINES_UTILES = ("data.geopf.fr", "files.data.gouv.fr", "geo-dvf.s3.sbg.io.cloud.ovh.net")
ALERTE_RECENTS = ("Ventes publiées après le {fin} inaccessibles d'ici (le site de l'État ne répond pas) : "
                  "l'analyse s'arrête au {fin}. Propose à l'agent d'ajouter les ventes récentes qu'il connaît.")
MESSAGE_SANS_INTERNET = (
    "Pas d'accès à internet depuis cet environnement : impossible de télécharger les ventes signées. "
    "Solutions : sur une offre payante de Claude, autoriser ces adresses dans Réglages > Capacités ("
    + ", ".join(DOMAINES_UTILES) + "), ou relancer avec --ventes et les ventes que l'agent connaît.")
CACHE = os.path.join(tempfile.gettempdir(), "analyse-comparables")

# Départements absents de DVF : Alsace-Moselle (livre foncier) et Mayotte.
NON_COUVERTS = {"57", "67", "68", "976"}
TYPES = {"appartement": "Appartement", "maison": "Maison"}
LOCAUX = ("Appartement", "Maison", "Local industriel. commercial ou assimilé")

# Ordre de recherche : d'abord proche, récent et de surface voisine, puis on élargit
# pas à pas (rayon en mètres, période en mois, écart de surface toléré).
ETAPES = [
    # On part du quartier (500 m, 12 mois, surface à ± 25 %) : mêmes ventes que le dossier.
    (500, 12, 0.25), (300, 24, 0.25), (500, 24, 0.25), (800, 24, 0.25),
    (500, 24, 0.40), (800, 24, 0.40), (1200, 24, 0.25), (1200, 24, 0.40), (1200, 36, 0.40),
    (2000, 24, 0.40), (2000, 36, 0.40), (3000, 36, 0.40), (5000, 36, 0.40), (5000, 60, 0.40),
]
ETAPES_SANS_POSITION = [(None, 12, 0.25), (None, 24, 0.25), (None, 24, 0.40), (None, 36, 0.40), (None, 60, 0.40)]
MAX_GEOCODAGES = 150

MOIS = {"janvier": 1, "janv": 1, "jan": 1, "fevrier": 2, "fevr": 2, "fev": 2, "mars": 3, "mar": 3,
        "avril": 4, "avr": 4, "mai": 5, "juin": 6, "juillet": 7, "juil": 7, "aout": 8,
        "septembre": 9, "sept": 9, "sep": 9, "octobre": 10, "oct": 10, "novembre": 11, "nov": 11,
        "decembre": 12, "dec": 12}
NOMS_MOIS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]


class ReseauIndisponible(Exception):
    pass


# --------------------------------------------------------------------------- réseau

def telecharger(url, timeout=40):
    """Renvoie (code HTTP, contenu). Lève ReseauIndisponible si internet est coupé ou filtré."""
    req = urllib.request.Request(url, headers=ENTETES)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        if e.code == 407 or (e.code == 403 and e.headers.get("x-deny-reason")):
            raise ReseauIndisponible(f"accès refusé ({e.code}) à {url}")
        return e.code, b""
    except (urllib.error.URLError, OSError) as e:
        raise ReseauIndisponible(str(e))


def telecharger_en_cache(url, nom):
    """Télécharge un gros fichier une seule fois (dossier temporaire)."""
    os.makedirs(CACHE, exist_ok=True)
    chemin = os.path.join(CACHE, nom)
    if not os.path.exists(chemin) or os.path.getsize(chemin) == 0:
        code, corps = telecharger(url, timeout=300)
        if code != 200 or not corps:
            raise RuntimeError(f"téléchargement impossible ({code}) : {url}")
        with open(chemin + ".part", "wb") as fh:
            fh.write(corps)
        os.replace(chemin + ".part", chemin)
    return chemin


def json_get(urls, params):
    """Essaie chaque service d'adresses dans l'ordre ; renvoie le premier JSON valide."""
    derniere = None
    for base in urls:
        try:
            code, corps = telecharger(base + urllib.parse.urlencode(params), timeout=20)
        except ReseauIndisponible as e:
            derniere = e
            continue
        if code == 200 and corps:
            try:
                return json.loads(corps.decode("utf-8"))
            except ValueError:
                continue
        if code in (403, 407):
            derniere = ReseauIndisponible(f"accès refusé ({code})")
    if derniere:
        raise derniere
    return None


def geocoder(adresse, code_commune=None):
    params = {"q": adresse, "limit": 1}
    if code_commune:
        params["citycode"] = code_commune
    data = json_get(RECHERCHE, params)
    if not data or not data.get("features"):
        return None
    f = data["features"][0]
    p = f["properties"]
    lon, lat = f["geometry"]["coordinates"]
    return {
        "adresse_trouvee": p.get("label"),
        "code_commune": p.get("citycode"),
        "commune": p.get("city"),
        "code_postal": p.get("postcode"),
        "lat": lat,
        "lon": lon,
        "precision": p.get("type"),
        "score": round(float(p.get("score", 0)), 2),
    }


def commune_du_point(lat, lon):
    try:
        data = json_get(INVERSE, {"lat": f"{lat:.6f}", "lon": f"{lon:.6f}", "limit": 1})
    except ReseauIndisponible:
        return None
    if data and data.get("features"):
        return data["features"][0]["properties"].get("citycode")
    return None


def point_a_distance(lat, lon, metres, cap_degres):
    cap = math.radians(cap_degres)
    dlat = metres * math.cos(cap) / 111320.0
    dlon = metres * math.sin(cap) / (111320.0 * math.cos(math.radians(lat)))
    return lat + dlat, lon + dlon


def distance_m(lat1, lon1, lat2, lon2):
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def departement(code_commune):
    return code_commune[:3] if code_commune.startswith("97") else code_commune[:2]


# --------------------------------------------------------------------------- lecture DVF

def f(x):
    if x in (None, ""):
        return None
    try:
        return float(str(x).replace(",", "."))
    except ValueError:
        return None


def lire_csv(octets):
    if octets[:2] == b"\x1f\x8b":
        octets = gzip.decompress(octets)
    texte = octets.decode("utf-8-sig")
    return list(csv.DictReader(io.StringIO(texte)))


def en_date(s):
    try:
        return datetime.strptime(s, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


class Chargeur:
    """Télécharge et garde en mémoire les ventes DVF : fichiers geo-dvf et fichiers bruts récents."""

    def __init__(self):
        self.lignes = {}        # (code commune, année) -> lignes geo-dvf
        self.annees_dispo = None
        self.recents = None     # fichiers bruts plus récents que geo-dvf
        self.brut = {}          # département -> lignes brutes converties
        self.parcelles = {}     # id de parcelle -> (lat, lon), appris dans geo-dvf
        self.geocodages = 0
        self.cache_adresses = {}
        self.alertes = []
        self.ressources = None  # année -> {"id", "jusqu_au", "maj"} : fichiers geo-dvf nationaux
        self.tabulaire_ok = True

    # geo-dvf
    def fichiers_geo(self):
        """Les fichiers geo-dvf nationaux (un par année ou semestre), d'après la liste de data.gouv.fr."""
        if self.ressources is None:
            trouvees = {}
            try:
                code, corps = telecharger(JEU_GEO, timeout=15)
                for res in (json.loads(corps.decode("utf-8")).get("resources", []) if code == 200 else []):
                    m = re.match(r"DVF (\d{4})(?: \((1er|2nd) semestre\))?$", (res.get("title") or "").strip())
                    if not m:
                        continue
                    annee = int(m.group(1))
                    jusqu_au = date(annee, 6, 30) if m.group(2) == "1er" else date(annee, 12, 31)
                    trouvees[annee] = {"id": res["id"], "jusqu_au": jusqu_au, "maj": res.get("last_modified") or ""}
            except (ReseauIndisponible, ValueError, KeyError):
                pass
            if not trouvees:
                trouvees = {a: {"id": rid, "jusqu_au": j, "maj": ""} for a, (rid, j) in RESSOURCES_CONNUES.items()}
            self.ressources = trouvees
        return self.ressources

    def annees(self):
        if self.annees_dispo is None:
            trouvees = sorted(self.fichiers_geo())
            if not trouvees:
                code, corps = telecharger(GEO_DVF + "/")
                if code != 200:
                    raise ReseauIndisponible(f"files.data.gouv.fr répond {code}")
                trouvees = sorted({int(a) for a in re.findall(r"/latest/csv/(\d{4})/", corps.decode("utf-8", "ignore"))})
            if not trouvees:
                raise RuntimeError("liste des années DVF introuvable")
            self.annees_dispo = trouvees
        return self.annees_dispo

    def fin_de(self, annee):
        """Dernier jour couvert par le fichier de cette année (30 juin pour un 1er semestre)."""
        res = (self.ressources or {}).get(annee)
        return res["jusqu_au"] if res else date(annee, 12, 31)

    def _tabulaire(self, res, code_commune):
        """Toutes les ventes d'une commune dans un fichier national, page par page, gardées en cache sur l'ordinateur."""
        os.makedirs(CACHE, exist_ok=True)
        marque = re.sub(r"\W", "", res["maj"])[:14]
        chemin = os.path.join(CACHE, f"tab-{res['id'][:8]}-{marque}-{code_commune}.json.gz")
        if os.path.exists(chemin):
            with gzip.open(chemin, "rt", encoding="utf-8") as fh:
                return json.load(fh)

        def page(n):
            params = {"code_commune__exact": code_commune, "nature_mutation__exact": "Vente",
                      "columns": COLONNES, "page_size": PAGE_TABULAIRE, "page": n}
            url = TABULAIRE.format(rid=res["id"]) + "?" + urllib.parse.urlencode(params)
            for essai in range(3):
                code, corps = telecharger(url, timeout=60)
                if code == 200:
                    return json.loads(corps.decode("utf-8"))
                if code not in (429, 500, 502, 503, 504):
                    break
            raise RuntimeError(f"service tabulaire de data.gouv.fr : réponse {code}")

        premiere = page(1)
        total = (premiere.get("meta") or {}).get("total") or 0
        pages = [premiere]
        reste = range(2, math.ceil(total / PAGE_TABULAIRE) + 1)
        if reste:
            with ThreadPoolExecutor(LECTURES_EN_PARALLELE) as ex:
                pages.extend(ex.map(page, reste))
        lignes = []
        for p in pages:
            for r in p.get("data", []):
                r = {k: ("" if v is None else str(v)) for k, v in r.items() if not k.startswith("__")}
                for k in ("code_commune", "code_postal"):
                    if r.get(k, "").isdigit() and len(r[k]) < 5:
                        r[k] = r[k].zfill(5)
                lignes.append(r)
        with gzip.open(chemin + ".part", "wt", encoding="utf-8") as fh:
            json.dump(lignes, fh)
        os.replace(chemin + ".part", chemin)
        return lignes

    def charger(self, code_commune, annee):
        cle = (code_commune, annee)
        if cle not in self.lignes:
            lignes = None
            res = (self.ressources or {}).get(annee)
            if res and self.tabulaire_ok:
                try:
                    lignes = self._tabulaire(res, code_commune)
                except (ReseauIndisponible, RuntimeError, ValueError):
                    self.tabulaire_ok = False  # service injoignable d'ici (claude.ai) : on passe à l'ancien dossier
            if lignes is None:
                url = f"{GEO_DVF}/{annee}/communes/{departement(code_commune)}/{code_commune}.csv"
                code, corps = telecharger(url)
                lignes = lire_csv(corps) if code == 200 and corps else []
                if not lignes and res and res["jusqu_au"].year == annee and annee == max(self.ressources):
                    self._alerte_recents(date(annee - 1, 12, 31))
            for r in lignes:
                la, lo = f(r.get("latitude")), f(r.get("longitude"))
                if la is not None and r.get("id_parcelle"):
                    self.parcelles[r["id_parcelle"]] = (la, lo)
            self.lignes[cle] = lignes
        return self.lignes[cle]

    def toutes(self, codes, annees):
        out = []
        for c in sorted(codes):
            for a in annees:
                out.extend(self.charger(c, a))
        return out

    # fichiers bruts récents
    def fichiers_recents(self, fin_geo):
        """Fichiers DVF bruts qui contiennent des ventes postérieures à la fin de geo-dvf."""
        if self.recents is None:
            self.recents = []
            try:
                code, corps = telecharger(JEU_DVF, timeout=15)
                ressources = json.loads(corps.decode("utf-8")).get("resources", []) if code == 200 else []
            except (ReseauIndisponible, ValueError):
                self._alerte_recents(fin_geo)
                ressources = []
            for res in ressources:
                m = re.match(r"Valeurs fonci[eè]res (\d{4})(?: - (Premier|Second) semestre)?", res.get("title") or "")
                if not m or not (res.get("url") or "").endswith(".zip"):
                    continue
                annee, sem = int(m.group(1)), m.group(2)
                couvre_jusqu_au = date(annee, 6, 30) if sem == "Premier" else date(annee, 12, 31)
                if couvre_jusqu_au > fin_geo:
                    self.recents.append({"titre": res["title"], "url": res["url"], "jusqu_au": couvre_jusqu_au})
        return self.recents

    def _alerte_recents(self, fin):
        """Une seule alerte, claire, quand les ventes plus récentes que geo-dvf sont inaccessibles."""
        texte = ALERTE_RECENTS.format(fin=fin.strftime("%d/%m/%Y"))
        if texte not in self.alertes:
            self.alertes.append(texte)

    def lignes_brutes(self, codes, apres):
        """Lignes des fichiers bruts récents pour ces communes, datées après `apres`, au format geo-dvf."""
        voulus = {departement(c) for c in codes}
        a_lire = voulus - set(self.brut)
        if a_lire and self.recents:
            for d in a_lire:
                self.brut[d] = []
            for fic in self.recents:
                nom = os.path.basename(urllib.parse.urlparse(fic["url"]).path)
                try:
                    chemin = telecharger_en_cache(fic["url"], nom)
                except (RuntimeError, ReseauIndisponible):
                    self._alerte_recents(apres)
                    continue
                self._lire_brut(chemin, a_lire)
        out = []
        for d in voulus:
            for r in self.brut.get(d, []):
                if r["code_commune"] in codes and en_date(r["date_mutation"]) and en_date(r["date_mutation"]) > apres:
                    out.append(r)
        return out

    def _lire_brut(self, chemin, deps):
        cle_prec, numero = None, 0
        with zipfile.ZipFile(chemin) as z:
            with z.open(z.namelist()[0]) as fh:
                texte = io.TextIOWrapper(fh, encoding="utf-8", errors="replace")
                texte.readline()
                for ligne in texte:
                    c = ligne.rstrip("\n").split("|")
                    if len(c) < 43:
                        continue
                    dep_brut = c[18]
                    code = dep_brut[:2] + c[19].zfill(3)
                    d = departement(code)
                    if d not in deps:
                        continue
                    j, m, a = (c[8].split("/") + ["", "", ""])[:3]
                    cle = (c[8], c[9], c[10], code)
                    if cle != cle_prec:
                        numero += 1
                        cle_prec = cle
                    lots = {}
                    for i, (col_num, col_surf) in enumerate(((24, 25), (26, 27), (28, 29), (30, 31), (32, 33)), start=1):
                        lots[f"lot{i}_numero"] = c[col_num]
                        lots[f"lot{i}_surface_carrez"] = c[col_surf]
                    r = {
                        "id_mutation": f"brut-{os.path.basename(chemin)}-{numero}",
                        "date_mutation": f"{a}-{m}-{j}",
                        "nature_mutation": c[9],
                        "valeur_fonciere": c[10],
                        "adresse_numero": c[11],
                        "adresse_suffixe": c[12],
                        "adresse_nom_voie": f"{c[13]} {c[15]}".strip(),
                        "code_postal": c[16],
                        "code_commune": code,
                        "nom_commune": c[17].title(),
                        "id_parcelle": code + (c[20] or "000").zfill(3) + c[21].zfill(2) + c[22].zfill(4),
                        "nombre_lots": c[34],
                        "type_local": c[36],
                        "surface_reelle_bati": c[38],
                        "nombre_pieces_principales": c[39],
                        "code_nature_culture": c[40],
                        "surface_terrain": c[42],
                        "latitude": "",
                        "longitude": "",
                        "source": "brut",
                    }
                    r.update(lots)
                    self.brut[d].append(r)

    def localiser(self, ventes):
        """Donne une position aux ventes des fichiers bruts : par la parcelle, sinon par l'adresse."""
        for v in ventes:
            if v["lat"] is not None:
                continue
            pos = self.parcelles.get(v.get("parcelle"))
            if pos:
                v["lat"], v["lon"], v["localisation"] = pos[0], pos[1], "parcelle"
                continue
            if not v.get("adresse") or self.geocodages >= MAX_GEOCODAGES:
                continue
            cle = (v["adresse"], v["code_commune"])
            if cle not in self.cache_adresses:
                self.geocodages += 1
                try:
                    g = geocoder(f"{v['adresse']} {v.get('code_postal') or ''} {v.get('commune') or ''}", v["code_commune"])
                except ReseauIndisponible:
                    g = None
                ok = g and g["score"] >= 0.5 and g["precision"] in ("housenumber", "street")
                self.cache_adresses[cle] = (g["lat"], g["lon"]) if ok else None
            pos = self.cache_adresses[cle]
            if pos:
                v["lat"], v["lon"], v["localisation"] = pos[0], pos[1], "adresse"


def construire_ventes(lignes, type_cible):
    """Regroupe les lignes DVF par vente et ne garde que les ventes simples d'un seul logement du type voulu."""
    par_vente = {}
    for r in lignes:
        par_vente.setdefault(r.get("id_mutation"), []).append(r)
    ventes = []
    for idm, rs in par_vente.items():
        r0 = rs[0]
        if r0.get("nature_mutation") != "Vente":
            continue  # VEFA, adjudications, échanges : prix pas comparables
        valeur = f(r0.get("valeur_fonciere"))
        if not valeur or valeur < 10000:
            continue
        locaux, dependances, terrains = {}, set(), {}
        lat = lon = None
        for r in rs:
            t = r.get("type_local") or ""
            if t in LOCAUX:
                cle = (t, r.get("id_parcelle"), r.get("lot1_numero"), r.get("surface_reelle_bati"), r.get("nombre_pieces_principales"))
                locaux[cle] = r
            elif t == "Dépendance":
                dependances.add((r.get("id_parcelle"), r.get("lot1_numero")))
            st = f(r.get("surface_terrain"))
            if st:
                terrains[(r.get("id_parcelle"), r.get("code_nature_culture"), st)] = st
            if lat is None and f(r.get("latitude")) is not None:
                lat, lon = f(r.get("latitude")), f(r.get("longitude"))
        if len(locaux) != 1:
            continue  # plusieurs logements ou locaux dans la même vente : prix global inexploitable
        (t, *_), r = next(iter(locaux.items()))
        if t != type_cible:
            continue
        surface = f(r.get("surface_reelle_bati"))
        if not surface or surface < 9:
            continue
        carrez = [f(r.get(f"lot{i}_surface_carrez")) for i in range(1, 6)]
        carrez = round(sum(c for c in carrez if c), 1) or None
        if f(r.get("latitude")) is not None:
            lat, lon = f(r.get("latitude")), f(r.get("longitude"))
        numero = (r.get("adresse_numero") or "") + (r.get("adresse_suffixe") or "")
        pieces = f(r.get("nombre_pieces_principales"))
        ventes.append({
            "date": r0.get("date_mutation"),
            "adresse": " ".join(x for x in (numero, r.get("adresse_nom_voie") or "") if x).strip(),
            "rue": (r.get("adresse_nom_voie") or "").strip(),
            "commune": r.get("nom_commune"),
            "code_commune": r.get("code_commune"),
            "code_postal": r.get("code_postal"),
            "parcelle": r.get("id_parcelle"),
            "surface": surface,
            "carrez": carrez,
            "pieces": int(pieces) if pieces else None,
            "terrain": round(sum(terrains.values())) if terrains and type_cible == "Maison" else None,
            "dependances": len(dependances),
            "prix": round(valeur),
            "prix_m2": valeur / surface,
            "lat": lat,
            "lon": lon,
            "source": r.get("source") or "geo-dvf",
        })
    return ventes


ALIAS = {
    "date": ("date", "date_vente", "date_mutation", "vendu_le", "date de vente", "mois"),
    "prix": ("prix", "prix_vente", "valeur", "valeur_fonciere", "price", "prix de vente"),
    "surface": ("surface", "surface_m2", "m2", "surface_reelle_bati", "surface habitable"),
    "pieces": ("pieces", "nb_pieces", "nombre_pieces", "nombre_pieces_principales", "pièces"),
    "adresse": ("adresse", "rue", "address"),
    "distance": ("distance", "distance_m", "distance (m)"),
}


def sans_accents(s):
    return "".join(ch for ch in unicodedata.normalize("NFD", s) if unicodedata.category(ch) != "Mn")


def lire_date_libre(s):
    """Accepte 2025-03-12, 12/03/2025, 03/2025, 2025-03, « mars 2025 », « 12 mars 2025 ». Mois seul : le 15."""
    s = sans_accents((s or "").strip().lower()).replace(".", "")
    if not s:
        return None
    m = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})$", s)
    if m:
        return f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    m = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{2,4})$", s)
    if m:
        a = int(m.group(3)) + (2000 if len(m.group(3)) == 2 else 0)
        return f"{a}-{int(m.group(2)):02d}-{int(m.group(1)):02d}"
    m = re.match(r"^(\d{1,2})/(\d{4})$", s) or re.match(r"^(\d{4})-(\d{1,2})$", s)
    if m:
        a, mo = (m.group(2), m.group(1)) if "/" in s else (m.group(1), m.group(2))
        return f"{a}-{int(mo):02d}-15"
    m = re.match(r"^(?:(\d{1,2}) )?([a-z]+) (\d{2,4})$", s)
    if m and m.group(2) in MOIS:
        a = int(m.group(3)) + (2000 if len(m.group(3)) == 2 else 0)
        return f"{a}-{MOIS[m.group(2)]:02d}-{int(m.group(1) or 15):02d}"
    return None


def ventes_fournies(chemin):
    """Lit un CSV simple donné par l'agent (séparateur virgule ou point-virgule)."""
    brut = open(chemin, "rb").read().decode("utf-8-sig")
    sep = ";" if brut.count(";") > brut.count(",") else ","
    lignes = list(csv.DictReader(io.StringIO(brut), delimiter=sep))
    if not lignes:
        return []
    cols = {c.strip().lower(): c for c in lignes[0].keys() if c}

    def col(nom):
        for a in ALIAS[nom]:
            if a in cols:
                return cols[a]
        return None

    c = {k: col(k) for k in ALIAS}
    if not (c["prix"] and c["surface"]):
        raise RuntimeError("le fichier des ventes doit avoir au moins une colonne prix et une colonne surface")
    ventes = []
    for r in lignes:
        prix = f(re.sub(r"[^\d,.]", "", r.get(c["prix"], "") or ""))
        surface = f(re.sub(r"[^\d,.]", "", r.get(c["surface"], "") or ""))
        if not prix or not surface:
            continue
        pieces = f(r.get(c["pieces"])) if c["pieces"] else None
        dist = f(re.sub(r"[^\d,.]", "", r.get(c["distance"], "") or "")) if c["distance"] else None
        ventes.append({
            "date": lire_date_libre(r.get(c["date"])) if c["date"] else None,
            "adresse": (r.get(c["adresse"]) or "").strip() if c["adresse"] else "",
            "rue": "", "commune": "", "code_commune": "", "surface": surface, "carrez": None,
            "pieces": int(pieces) if pieces else None, "terrain": None, "dependances": 0,
            "prix": round(prix), "prix_m2": prix / surface, "lat": None, "lon": None,
            "distance_m": dist, "source": "agent",
        })
    return ventes


ALIAS_ANNONCES = {
    "prix": ("prix", "prix_affiche", "prix affiché", "prix affiche", "price", "prix fai"),
    "surface": ALIAS["surface"],
    "pieces": ALIAS["pieces"],
    "adresse": ("adresse", "rue", "quartier", "localisation", "secteur", "address"),
    "en_ligne": ("en_ligne_depuis", "en ligne depuis", "depuis", "anciennete", "ancienneté", "publiee_le",
                 "publiée le", "date_publication", "date de publication", "date"),
    "baisse": ("baisse", "baisse_prix", "baisse de prix", "prix_baisse"),
    "prix_initial": ("prix_initial", "prix initial", "ancien_prix", "ancien prix"),
}


def jours_en_ligne(valeur):
    """« 3 mois », « 12 jours », « 2 semaines », « aujourd'hui » ou une date de publication → nombre de jours."""
    v = sans_accents((valeur or "").strip().lower())
    if not v:
        return None
    if v in ("aujourd'hui", "aujourdhui", "nouveau", "nouvelle", "hier"):
        return 0 if v != "hier" else 1
    m = re.match(r"^(\d+(?:[.,]\d+)?)\s*(j|jour|jours|sem|semaine|semaines|mois|an|ans)\b", v)
    if m:
        n = float(m.group(1).replace(",", "."))
        unite = m.group(2)
        mult = 1 if unite.startswith("j") else 7 if unite.startswith("sem") else 365 if unite.startswith("an") else 30.4
        return round(n * mult)
    d = en_date(lire_date_libre(valeur) or "")
    return (date.today() - d).days if d else None


def lire_annonces(chemin):
    """Lit les annonces en cours recopiées par l'agent (capture d'écran, export) : prix affiché et surface au minimum."""
    brut = open(chemin, "rb").read().decode("utf-8-sig")
    sep = ";" if brut.count(";") > brut.count(",") else ","
    lignes = list(csv.DictReader(io.StringIO(brut), delimiter=sep))
    if not lignes:
        return []
    cols = {c.strip().lower(): c for c in lignes[0].keys() if c}
    c = {k: next((cols[a] for a in alias if a in cols), None) for k, alias in ALIAS_ANNONCES.items()}
    if not (c["prix"] and c["surface"]):
        raise RuntimeError("le fichier des annonces doit avoir au moins une colonne prix et une colonne surface")
    out = []
    for r in lignes:
        prix = f(re.sub(r"[^\d,.]", "", r.get(c["prix"], "") or ""))
        surface = f(re.sub(r"[^\d,.]", "", r.get(c["surface"], "") or ""))
        if not prix or not surface or surface < 9:
            continue
        pieces = f(r.get(c["pieces"])) if c["pieces"] else None
        baisse = None
        if c["baisse"]:
            baisse = sans_accents((r.get(c["baisse"]) or "").strip().lower()) in ("oui", "o", "yes", "y", "1", "x", "vrai", "true")
        if c["prix_initial"]:
            initial = f(re.sub(r"[^\d,.]", "", r.get(c["prix_initial"], "") or ""))
            if initial and initial > prix:
                baisse = True
        out.append({
            "adresse": (r.get(c["adresse"]) or "").strip() if c["adresse"] else "",
            "surface": surface, "pieces": int(pieces) if pieces else None, "prix": round(prix),
            "prix_m2": prix / surface,
            "jours_en_ligne": jours_en_ligne(r.get(c["en_ligne"])) if c["en_ligne"] else None,
            "baisse": baisse,
        })
    return out


EXTRAS = ("Balcon", "Terrasse", "Jardin", "Cave", "Parking", "Garage", "Dernier étage", "Ascenseur", "Piscine")
RE_PRIX_PAGE = re.compile(r"^Prix\s*:\s*([\d\s  .]+)\s*€")
RE_DESCRIPTION = re.compile(r"^(Appartement|Maison|Terrain|Parking|Autre)\s*·\s*(?:(\d+)\s*pi[eè]ces?\s*·\s*)?([\d\s  ,.]+)\s*m²(.*)$")


def lire_page_annonces(texte):
    """Lit le texte d'une page de résultats Leboncoin (copiée par l'agent ou lue dans son navigateur).

    Renvoie (annonces, infos). Chaque annonce : prix affiché, surface, pièces, quartier, baisse de prix,
    neuf ou ancien, étage, DPE, extérieurs. Rien n'est deviné : une annonce sans prix ou sans surface est laissée.
    """
    lignes = [l.strip() for l in texte.replace("\r", "").split("\n")]
    infos = {"annonces_sur_le_site": None, "lues": 0}
    m = re.search(r"(\d[\d\s  ]*)\s+annonces", texte)
    if m:
        infos["annonces_sur_le_site"] = int(re.sub(r"\D", "", m.group(1)))
    annonces, fin_prec = [], 0
    i = 0
    while i < len(lignes):
        mp = RE_PRIX_PAGE.match(lignes[i])
        if not mp:
            i += 1
            continue
        avant = lignes[fin_prec:i]
        j = i + 1
        while j < len(lignes) and not lignes[j].startswith("Située à") and not RE_PRIX_PAGE.match(lignes[j]):
            j += 1
        bloc = lignes[i:j + 1] if j < len(lignes) and lignes[j].startswith("Située à") else lignes[i:j]
        fin_prec = i + len(bloc)
        i = fin_prec
        infos["lues"] += 1
        a = {"prix": round(f(re.sub(r"\D", "", mp.group(1))) or 0), "baisse": "Baisse de prix" in bloc[0],
             "neuf": any(l in ("Bien neuf", "Neuf") for l in bloc) or "À partir de" in avant[-3:],
             "pro": "Vendeur professionnel." in bloc, "urgent": "Annonce urgente." in avant,
             "type": None, "surface": None, "pieces": None, "etage": None, "dpe": None, "extras": [], "adresse": ""}
        for l in bloc:
            md = RE_DESCRIPTION.match(l)
            if md and a["surface"] is None:
                a["type"] = md.group(1)
                a["pieces"] = int(md.group(2)) if md.group(2) else None
                a["surface"] = f(re.sub(r"[\s  ]", "", md.group(3)))
                reste = md.group(4)
                me = re.search(r"(Étage\s*\d+(?:/\d+)?|RDC(?:/\d+)?)", reste)
                a["etage"] = me.group(1).replace("Étage ", "") if me else None
            elif l.startswith("Classe énergie"):
                a["dpe"] = l.split()[-1]
            elif l in EXTRAS and l not in a["extras"]:
                a["extras"].append(l)
            elif l.startswith("Située à"):
                lieu = l[len("Située à"):].strip().rstrip(".")
                ml = re.match(r"^(.*?)\s+(\d{5})\s*(.*)$", lieu)
                a["adresse"] = (f"{ml.group(3)}, {ml.group(1)}" if ml.group(3) else ml.group(1)) if ml else lieu
        if a["prix"] and a["surface"] and a["surface"] >= 9:
            a["prix_m2"] = a["prix"] / a["surface"]
            a["jours_en_ligne"] = None  # pas affiché dans la page de résultats
            annonces.append(a)
    return annonces, infos


def garder_annonces_comparables(annonces, type_cible, surface_bien, tolerance=0.25):
    """Garde l'ancien du même type et de surface proche ; compte ce qui est écarté, et pourquoi."""
    vues, gardees = set(), []
    ecartees = {"neuf": 0, "autre type": 0, "surface trop différente": 0, "en double": 0}
    for a in annonces:
        cle = (a["prix"], a["surface"], a.get("adresse"))
        if cle in vues:
            ecartees["en double"] += 1
            continue
        vues.add(cle)
        if a.get("neuf"):
            ecartees["neuf"] += 1
        elif a.get("type") and a["type"] != type_cible:
            ecartees["autre type"] += 1
        elif abs(a["surface"] - surface_bien) / surface_bien > tolerance:
            ecartees["surface trop différente"] += 1
        else:
            gardees.append(a)
    return gardees, {k: v for k, v in ecartees.items() if v}


def lien_leboncoin(type_cible, surface, pieces, commune, code_postal):
    """Lien d'une recherche Leboncoin déjà réglée sur le bien (ancien, même type, surface ± 25 %, mêmes pièces)."""
    if not commune or not code_postal:
        return None
    ville = re.sub(r"\s+\d+(er|e|ème)?\s+Arrondissement$", "", commune, flags=re.I).strip()
    params = [("category", "9"), ("locations", f"{ville.replace(' ', '-')}_{code_postal}"),
              ("real_estate_type", "2" if type_cible == "Appartement" else "1"), ("immo_sell_type", "old"),
              ("square", f"{int(surface * 0.75)}-{math.ceil(surface * 1.25)}")]
    if pieces:
        params.append(("rooms", f"{pieces}-{pieces}"))
    return "https://www.leboncoin.fr/recherche?" + urllib.parse.urlencode(params, safe="_-")


def lien_leboncoin_elargi(type_cible, surface, pieces, commune, code_postal, lat, lon, rayon_km=10):
    """La même recherche à rayon_km autour de la commune, à une pièce près : quand la commune seule ne donne rien."""
    lien = lien_leboncoin(type_cible, surface, None, commune, code_postal)
    if not lien or lat is None or lon is None:
        return None
    ville = re.search(r"locations=([^&]+)", lien).group(1)
    lien = lien.replace(f"locations={ville}", f"locations={ville}__{lat:.5f}_{lon:.5f}_5000_{rayon_km * 1000}")
    if pieces:
        lien += f"&rooms={max(1, pieces - 1)}-{pieces + 1}"
    return lien


def analyser_concurrence(annonces, surface_bien, prix_affiche_bien, med_signe, haut_signe):
    """Les annonces en cours, à part des ventes signées : ce que voit l'acheteur aujourd'hui."""
    if not annonces:
        return None
    pm2 = [a["prix_m2"] for a in annonces]
    q1, med, q3 = quartiles(pm2)
    jours = [a["jours_en_ligne"] for a in annonces if a["jours_en_ligne"] is not None]
    baisses = [a["baisse"] for a in annonces if a["baisse"] is not None]
    res = {
        "nombre": len(annonces),
        "prix_m2_median": arrondi(med, 10), "prix_m2_min": arrondi(min(pm2), 10), "prix_m2_max": arrondi(max(pm2), 10),
        "prix_m2_bas": arrondi(q1, 10) if len(pm2) >= 4 else None, "prix_m2_haut": arrondi(q3, 10) if len(pm2) >= 4 else None,
        "valeur_mediane_affichee": arrondi(med * surface_bien, 1000),
        "anciennete_mediane_jours": round(statistics.median(jours)) if jours else None,
        "en_ligne_plus_de_3_mois": sum(1 for j in jours if j > 91) if jours else None,
        "avec_baisse": sum(1 for b in baisses if b) if baisses else None,
        "ecart_affiche_signe_pct": pct((med - med_signe) / med_signe) if med_signe else None,
        "au_dessus_des_ventes_signees": sum(1 for p in pm2 if p > haut_signe) if haut_signe else None,
        "part_annonces_moins_cheres_que_le_bien_pct": (pct(sum(1 for p in pm2 if p < prix_affiche_bien / surface_bien) / len(pm2))
                                                       if prix_affiche_bien else None),
    }
    if jours and haut_signe:
        cheres = [a["jours_en_ligne"] for a in annonces if a["prix_m2"] > haut_signe and a["jours_en_ligne"] is not None]
        autres = [a["jours_en_ligne"] for a in annonces if a["prix_m2"] <= haut_signe and a["jours_en_ligne"] is not None]
        if cheres and autres:
            res["anciennete_mediane_trop_cheres_jours"] = round(statistics.median(cheres))
            res["anciennete_mediane_autres_jours"] = round(statistics.median(autres))
    res["annonces"] = [{
        "adresse": a["adresse"], "surface": a["surface"], "pieces": a["pieces"], "prix": a["prix"],
        "prix_m2": arrondi(a["prix_m2"], 10), "jours_en_ligne": a["jours_en_ligne"], "baisse": a["baisse"],
        **{k: a[k] for k in ("etage", "dpe", "extras", "pro", "urgent") if k in a},
    } for a in sorted(annonces, key=lambda a: a["prix_m2"])]
    return res


# --------------------------------------------------------------------------- calculs

def quartiles(valeurs):
    v = sorted(valeurs)
    if len(v) >= 4:
        q1, med, q3 = statistics.quantiles(v, n=4, method="inclusive")
    else:
        q1, med, q3 = v[0], statistics.median(v), v[-1]
    return q1, med, q3


def sans_valeurs_aberrantes(ventes):
    ventes = [v for v in ventes if 300 <= v["prix_m2"] <= 40000]
    if len(ventes) < 8:
        return ventes
    logs = [math.log(v["prix_m2"]) for v in ventes]
    q1, _, q3 = quartiles(logs)
    ecart = q3 - q1
    bas, haut = q1 - 1.5 * ecart, q3 + 1.5 * ecart
    return [v for v in ventes if bas <= math.log(v["prix_m2"]) <= haut]


def moins_mois(d, mois):
    a, m = d.year, d.month - mois
    while m <= 0:
        m += 12
        a -= 1
    return date(a, m, min(d.day, 28))


def arrondi(x, pas):
    return int(round(x / pas) * pas)


def pct(x):
    return round(100 * x, 1)


def tendance_par_periode(base, fin):
    """Prix au m² du milieu par année ; la dernière année est marquée si elle est incomplète."""
    par_annee = {}
    for v in base:
        d = en_date(v["date"])
        if d:
            par_annee.setdefault(d.year, []).append(v["prix_m2"])
    out = []
    for a in sorted(par_annee):
        periode = str(a)
        if fin and a == fin.year and fin.month < 12:
            periode = f"{a} (janv. à {NOMS_MOIS[fin.month - 1]})"
        out.append({"annee": a, "periode": periode, "prix_m2_median": arrondi(statistics.median(par_annee[a]), 10),
                    "ventes": len(par_annee[a])})
    return out


def lire_tendance(t):
    """Variation sur la dernière période et depuis le plus haut, seulement sur des années d'au moins 5 ventes."""
    fiables = [x for x in t if x["ventes"] >= 5]
    if len(fiables) < 2:
        return None
    dernier, avant = fiables[-1], fiables[-2]
    fragile = dernier["ventes"] < 30 or avant["ventes"] < 30
    # « Depuis le plus haut / le plus bas » : mesuré depuis la dernière période solide (30 ventes ou plus).
    solides = [x for x in fiables if x["ventes"] >= 30]
    ref = solides[-1] if solides else dernier
    bas = min(fiables, key=lambda x: x["prix_m2_median"])
    haut = max(fiables, key=lambda x: x["prix_m2_median"])
    return {
        "fragile": fragile,
        "derniere_periode": dernier["periode"],
        "periode_precedente": avant["periode"],
        "variation_derniere_periode_pct": pct((dernier["prix_m2_median"] - avant["prix_m2_median"]) / avant["prix_m2_median"]),
        "periode_de_reference": ref["periode"],
        "plus_haut": haut["periode"],
        "depuis_plus_haut_pct": pct((ref["prix_m2_median"] - haut["prix_m2_median"]) / haut["prix_m2_median"]),
        "plus_bas": bas["periode"],
        "depuis_plus_bas_pct": pct((ref["prix_m2_median"] - bas["prix_m2_median"]) / bas["prix_m2_median"]),
    }


RAYON_QUARTIER = 500
TOLERANCE_QUARTIER = 0.25


def quartier_du_bien(ventes, lat, lon, surface, fin, ventes_tendance=None):
    """Les ventes du quartier : même type (déjà filtré), surface à ± 25 %, à 500 m au plus.
    La liste et ses chiffres portent sur les 12 derniers mois connus ; l'évolution, sur `ventes_tendance`
    (plusieurs années) si on la donne, sinon sur `ventes`."""
    if lat is None or not fin:
        return None

    def autour(liste):
        out = []
        for v in liste:
            d = en_date(v.get("date"))
            if not d or v.get("lat") is None or abs(v["surface"] - surface) / surface > TOLERANCE_QUARTIER:
                continue
            dist = distance_m(lat, lon, v["lat"], v["lon"])
            if dist <= RAYON_QUARTIER:
                out.append((v, d, dist))
        return out

    proches = autour(ventes)
    debut = moins_mois(fin, 12)
    recents = sorted([p for p in proches if p[1] > debut], key=lambda p: p[1], reverse=True)
    if not recents:
        return None
    pm = [v["prix_m2"] for v, _, _ in recents]
    q1, med, q3 = quartiles(pm)
    ecart = q3 - q1
    tendance = tendance_par_periode([v for v, _, _ in (autour(ventes_tendance) if ventes_tendance is not None else proches)], fin)
    return {
        "rayon_m": RAYON_QUARTIER, "periode_mois": 12, "du": debut.isoformat(), "au": fin.isoformat(),
        "surface_min": round(surface * (1 - TOLERANCE_QUARTIER)), "surface_max": round(surface * (1 + TOLERANCE_QUARTIER)),
        "nombre": len(recents), "prix_m2_median": arrondi(med, 10),
        "prix_m2_tous": sorted(arrondi(p, 10) for p in pm),
        "tendance": tendance, "lecture_tendance": lire_tendance(tendance),
        "ventes": [{
            "date": v["date"], "rue": v.get("rue") or "", "commune": v.get("commune"), "surface": v["surface"],
            "pieces": v.get("pieces"), "prix": v["prix"], "prix_m2": arrondi(v["prix_m2"], 10),
            "distance_m": arrondi(dist, 10),
            "lat": round(v["lat"], 5) if v.get("lat") is not None else None,
            "lon": round(v["lon"], 5) if v.get("lon") is not None else None,
            "remarque": ("prix au m² très éloigné des autres ventes" if len(pm) >= 8 and ecart > 0 and
                         (v["prix_m2"] < q1 - 1.5 * ecart or v["prix_m2"] > q3 + 1.5 * ecart) else None),
        } for v, _, dist in recents],
    }


# --------------------------------------------------------------------------- analyse

def analyser(args):
    type_cible = TYPES[args.type]
    alertes = []
    quartier = None  # calculé seulement quand on connaît la position du bien et les ventes publiées
    bien = {"type": args.type, "surface": args.surface, "pieces": args.pieces,
            "prix_compare": args.prix, "prix_affiche": args.prix_affiche or args.prix}
    lat, lon, code = args.lat, args.lon, args.code_commune

    if args.adresse and (lat is None or code is None):
        g = geocoder(args.adresse)
        if not g:
            return 4, {"erreur": "adresse_introuvable", "message": f"Adresse introuvable : {args.adresse}"}
        bien.update(g)
        lat, lon, code = g["lat"], g["lon"], g["code_commune"]
        if g["score"] < 0.6 or g["precision"] not in ("housenumber", "street"):
            alertes.append(f"Adresse trouvée de façon approximative ({g['adresse_trouvee']}). Vérifiez que c'est bien le bon endroit.")
        elif g["precision"] == "street":
            alertes.append("Pas de numéro : la recherche part du milieu de la rue.")
    bien.update({"lat": lat, "lon": lon, "code_commune": code})

    if code and departement(code) in NON_COUVERTS:
        return 2, {"erreur": "non_couvert", "message": (
            "Les ventes de ce département ne sont pas publiées dans DVF (Alsace-Moselle et Mayotte "
            "relèvent du livre foncier). Il faut partir des ventes que l'agent connaît : "
            "relancer avec --ventes."), "bien": bien}

    annonces = lire_annonces(args.annonces) if args.annonces else []
    page_annonces = None
    if getattr(args, "page_annonces", None):
        lues, total = [], None
        for chemin in args.page_annonces:
            a, infos = lire_page_annonces(open(chemin, "rb").read().decode("utf-8", "replace"))
            lues += a
            total = total or infos["annonces_sur_le_site"]
        gardees, ecartees = garder_annonces_comparables(lues, type_cible, args.surface)
        annonces += gardees
        page_annonces = {"lues": len(lues), "gardees": len(gardees), "ecartees": ecartees,
                         "annonces_sur_le_site": total, "pages": len(args.page_annonces)}
        if not lues:
            alertes.append("Aucune annonce lisible dans la page Leboncoin fournie : vérifiez qu'il s'agit bien de la page de résultats.")
    args.infos_annonces = {"page": page_annonces,
                           "lien": lien_leboncoin(type_cible, args.surface, args.pieces, bien.get("commune"), bien.get("code_postal")),
                           "lien_elargi": lien_leboncoin_elargi(type_cible, args.surface, args.pieces, bien.get("commune"),
                                                                bien.get("code_postal"), bien.get("lat"), bien.get("lon"))}
    if annonces:
        alertes.append("Les annonces sont des prix demandés, honoraires en général compris ; les ventes signées sont des prix d'acte, "
                       "en général sans les honoraires payés par l'acquéreur. L'écart entre les deux comprend donc les honoraires et la négociation.")
    chargeur = Chargeur()
    tendance, reference, fin, lecture = [], None, None, None
    sources = []

    if args.ventes:
        selection = ventes_fournies(args.ventes)
        sources.append("ventes fournies par l'agent")
        dates = [en_date(v["date"]) for v in selection if en_date(v["date"])]
        fin = max(dates) if dates else None
        if len(dates) < len(selection):
            alertes.append("Certaines ventes n'ont pas de date lisible.")
        if dates and min(dates) < moins_mois(fin, 36):
            alertes.append("Certaines ventes ont plus de 3 ans : le marché a pu bouger depuis.")
        if not any(v.get("distance_m") is not None for v in selection):
            alertes.append("Pas de distance pour ces ventes : vérifiez qu'elles sont bien dans le même secteur que le bien.")
        criteres = {"rayon_m": None, "periode_mois": None, "tolerance_surface_pct": None,
                    "note": "toutes les ventes fournies par l'agent sont gardées"}
        annees = sorted({d.year for d in dates})
        communes = []
    else:
        if args.fichiers:
            lignes_fichiers = []
            for chemin in args.fichiers:
                lignes_fichiers.extend(lire_csv(open(chemin, "rb").read()))
            toutes = sans_valeurs_aberrantes(construire_ventes(lignes_fichiers, type_cible))
            codes_fichiers = sorted({r.get("code_commune") for r in lignes_fichiers if r.get("code_commune")})
            if not code and len(codes_fichiers) == 1:
                code = codes_fichiers[0]
                bien["code_commune"] = code
            lignes_commune = [r for r in lignes_fichiers if not code or r.get("code_commune") == code]
            dispo = sorted({int(r["date_mutation"][:4]) for r in lignes_fichiers if r.get("date_mutation")})
            sources.append("fichiers DVF fournis")
            fin_geo = None
        else:
            if not code:
                return 1, {"erreur": "parametres", "message": "Il faut --adresse, ou --lat, --lon et --code-commune."}
            dispo = chargeur.annees()
            lignes_commune = chargeur.toutes({code}, dispo[-5:])
            fin_geo = chargeur.fin_de(dispo[-1])  # 30 juin quand le dernier fichier est un 1er semestre
            jusqu = str(dispo[-1]) if fin_geo.month == 12 else f"{NOMS_MOIS[fin_geo.month - 1]} {fin_geo.year}"
            sources.append(f"DVF géolocalisé d'Etalab ({dispo[-5]} à {jusqu})")
            if not args.sans_recents:
                recents = chargeur.fichiers_recents(fin_geo)
                if recents:
                    ajout = chargeur.lignes_brutes({code}, fin_geo)
                    lignes_commune = lignes_commune + ajout
                    sources.append("DVF brut plus récent (" + ", ".join(r["titre"] for r in recents) + ")")
            if not lignes_commune:
                return 0, {"bien": bien, "donnees": {"source": " ; ".join(sources)}, "criteres": {},
                           "comparables": {"nombre": 0}, "fiabilite": "insuffisante",
                           "alertes": ["Aucune vente DVF publiée pour cette commune ces 5 dernières années. Demandez à l'agent les ventes qu'il connaît (--ventes)."]}
        dates_commune = [en_date(r.get("date_mutation")) for r in lignes_commune if en_date(r.get("date_mutation"))]
        fin = max(dates_commune) if dates_commune else None
        if fin is None:
            return 1, {"erreur": "autre", "message": "Aucune date de vente lisible dans les données."}

        communes_par_seuil = {0: {code} if code else set()}

        def seuil(r):
            if r is None or r <= 500:
                return 0
            return 1200 if r <= 1200 else (3000 if r <= 3000 else 5000)

        def communes_pour(s):
            # Communes voisines touchées par le cercle : 8 points sur le cercle et 8 à mi-distance.
            if s not in communes_par_seuil:
                trouvees = set(communes_par_seuil[max(k for k in communes_par_seuil if k < s)])
                for dist in (s, s / 2):
                    for cap in range(0, 360, 45):
                        la, lo = point_a_distance(lat, lon, dist, cap)
                        c = commune_du_point(la, lo)
                        if c and departement(c) not in NON_COUVERTS:
                            trouvees.add(c)
                communes_par_seuil[s] = trouvees
            return communes_par_seuil[s]

        zones = {}

        def ventes_zone(s, annees_utiles):
            if args.fichiers:
                return toutes
            cle = (s, tuple(annees_utiles))
            if cle not in zones:
                codes = communes_pour(s)
                lignes = chargeur.toutes(codes, [a for a in annees_utiles if a in dispo])
                if fin_geo and fin > fin_geo:
                    lignes = lignes + chargeur.lignes_brutes(codes, fin_geo)
                vs = sans_valeurs_aberrantes(construire_ventes(lignes, type_cible))
                # Les ventes des fichiers bruts n'ont pas de position : on la cherche pour celles qui peuvent servir.
                chargeur.localiser([v for v in vs if v["lat"] is None and abs(v["surface"] - args.surface) / args.surface <= 0.40])
                zones[cle] = vs
            return zones[cle]

        selection, criteres = [], {}
        for r, mois, tol in (ETAPES if lat is not None else ETAPES_SANS_POSITION):
            debut = moins_mois(fin, mois)
            annees_utiles = list(range(debut.year, fin.year + 1))
            sel = []
            for v in ventes_zone(seuil(r), annees_utiles):
                d = en_date(v["date"])
                if not d or d <= debut or abs(v["surface"] - args.surface) / args.surface > tol:
                    continue
                if r is not None:
                    if v["lat"] is None:
                        continue
                    v["distance_m"] = distance_m(lat, lon, v["lat"], v["lon"])
                    if v["distance_m"] > r:
                        continue
                else:
                    v["distance_m"] = None
                sel.append(v)
            selection = sel
            criteres = {"rayon_m": r, "periode_mois": mois, "tolerance_surface_pct": int(tol * 100),
                        "surface_min": round(args.surface * (1 - tol)), "surface_max": round(args.surface * (1 + tol)),
                        "du": debut.isoformat(), "au": fin.isoformat()}
            if len(selection) >= args.minimum:
                break

        communes = sorted(communes_pour(seuil(criteres.get("rayon_m")))) if not args.fichiers else codes_fichiers
        annees = sorted({en_date(v["date"]).year for v in selection if en_date(v["date"])})
        if lat is None:
            alertes.append("Position du bien inconnue : les ventes sont prises sur toute la commune, sans tenir compte de la distance.")
        if not args.fichiers and chargeur.geocodages >= MAX_GEOCODAGES:
            alertes.append("Une partie des ventes récentes n'a pas pu être localisée : elles ne sont pas prises en compte.")
        alertes.extend(chargeur.alertes)

        # Le quartier (500 m, même type, surface proche) : pour le résumé et la liste complète du dossier.
        quartier = None
        if lat is not None and not args.ventes:
            # Mêmes ventes que l'estimation quand elle s'arrête au quartier (500 m, 12 mois) : mêmes chiffres.
            debut_q = moins_mois(fin, 12)
            quartier = quartier_du_bien(ventes_zone(seuil(RAYON_QUARTIER), list(range(debut_q.year, fin.year + 1))),
                                        lat, lon, args.surface, fin,
                                        ventes_tendance=ventes_zone(seuil(RAYON_QUARTIER), dispo[-5:]))

        # Tendance et référence : toute la commune du bien, tous les logements du type.
        base = sans_valeurs_aberrantes(construire_ventes(lignes_commune, type_cible))
        tendance = tendance_par_periode(base, fin)
        lecture = lire_tendance(tendance)
        recentes = [v["prix_m2"] for v in base if en_date(v["date"]) and en_date(v["date"]) > moins_mois(fin, 12)]
        if len(recentes) >= 3:
            q1, med, q3 = quartiles(recentes)
            reference = {"periode": f"12 derniers mois connus (jusqu'au {fin.strftime('%d/%m/%Y')})",
                         "prix_m2_median": arrondi(med, 10), "prix_m2_bas": arrondi(q1, 10),
                         "prix_m2_haut": arrondi(q3, 10), "ventes": len(recentes)}
        retard = (date.today() - fin).days / 30.4
        alertes.insert(0, f"Les ventes publiées s'arrêtent au {fin.strftime('%d/%m/%Y')} (environ {round(retard)} mois avant aujourd'hui) : "
                          "les ventes signées depuis ne sont pas encore connues.")

    if not selection:
        return 0, {"bien": bien, "donnees": {"source": " ; ".join(sources)}, "criteres": criteres,
                   "comparables": {"nombre": 0}, "fiabilite": "insuffisante",
                   "concurrence": analyser_concurrence(annonces, args.surface, args.prix_affiche or args.prix, None, None),
                   "alertes": alertes + ["Aucune vente comparable trouvée. Demandez à l'agent les ventes qu'il connaît (--ventes)."]}

    prix_m2 = [v["prix_m2"] for v in selection]
    q1, med, q3 = quartiles(prix_m2)
    n = len(selection)
    S = args.surface
    if n >= 8:
        bas, haut, base_fourchette = q1, q3, "la moitié centrale des ventes"
    else:
        bas, haut, base_fourchette = min(prix_m2), max(prix_m2), "du prix au m² le plus bas au plus haut des ventes, appliqué à la surface du bien (peu de ventes)"
    estimation = {"valeur_mediane": arrondi(med * S, 1000), "fourchette_basse": arrondi(bas * S, 1000),
                  "fourchette_haute": arrondi(haut * S, 1000), "base_fourchette": base_fourchette}
    ecart = None
    if args.prix:
        prix_m2_bien = args.prix / S
        position = sum(1 for p in prix_m2 if p < prix_m2_bien) / n
        ecart = {"prix_compare": args.prix, "prix_m2_bien": arrondi(prix_m2_bien, 10),
                 "ecart_euros": arrondi(args.prix - med * S, 1000), "ecart_pct": pct((args.prix - med * S) / (med * S)),
                 "ecart_haut_fourchette_pct": pct((args.prix - haut * S) / (haut * S)),
                 "part_des_ventes_moins_cheres_pct": pct(position)}
        if position == 1:
            alertes.append("Le prix au m² du bien dépasse celui de toutes les ventes comparables.")
        elif position >= 0.9 and n >= 10:
            alertes.append("Le prix au m² du bien dépasse au moins 9 ventes comparables sur 10.")
    concurrence = analyser_concurrence(annonces, S, args.prix_affiche or args.prix, med, haut)

    r, mois = criteres.get("rayon_m"), criteres.get("periode_mois")
    if args.ventes:
        fiabilite = "bonne" if n >= 8 else ("moyenne" if n >= 5 else "faible")
    elif n >= 10 and (r is None or r <= 1200) and mois <= 24:
        fiabilite = "bonne"
    elif n >= 6 and mois <= 36:
        fiabilite = "moyenne"
    else:
        fiabilite = "faible"
    if n >= 4 and (q3 - q1) / med > 0.35:
        alertes.append("Les prix signés varient beaucoup d'une vente à l'autre (état, travaux, terrain, étage) : "
                       "c'est l'état du bien qui le place dans la fourchette.")
        if fiabilite == "bonne":
            fiabilite = "moyenne"
    if n < 5:
        alertes.append("Moins de 5 ventes comparables : la fourchette n'est qu'un ordre de grandeur.")
    if r and r >= 2000:
        alertes.append(f"Peu de ventes près du bien : la recherche a été élargie à {r / 1000:g} km.".replace(".", ","))

    # Ventes atypiques : à ne pas montrer au vendeur sans explication.
    ecart_q = q3 - q1
    for v in selection:
        rem = []
        if v.get("carrez") and abs(v["carrez"] - v["surface"]) / v["surface"] > 0.15:
            rem.append(f"surface Carrez ({v['carrez']:g} m²) très différente de la surface DVF")
        if n >= 8 and ecart_q > 0 and (v["prix_m2"] < q1 - 1.5 * ecart_q or v["prix_m2"] > q3 + 1.5 * ecart_q):
            rem.append("prix au m² très éloigné des autres ventes")
        v["remarque"] = " ; ".join(rem) or None

    def note(v):
        d = en_date(v["date"])
        age = (fin - d).days / 30.4 if d and fin else 12
        dist = (v.get("distance_m") or 0) / (r or 1000)
        return (dist + abs(v["surface"] - S) / S * 3 + age / 24
                + (0.5 if args.pieces and v["pieces"] and abs(v["pieces"] - args.pieces) > 1 else 0)
                + (1 if v.get("remarque") else 0))

    ventes_out = []
    for v in sorted(selection, key=note)[: args.lignes]:
        ventes_out.append({
            "date": v["date"], "adresse": v["adresse"], "rue": v["rue"], "commune": v["commune"],
            "surface": v["surface"], "carrez": v["carrez"], "pieces": v["pieces"], "terrain": v["terrain"],
            "dependances": v["dependances"], "prix": v["prix"], "prix_m2": arrondi(v["prix_m2"], 10),
            "distance_m": arrondi(v["distance_m"], 10) if v.get("distance_m") is not None else None,
            "source": v.get("source"), "remarque": v.get("remarque"),
            "lat": round(v["lat"], 5) if v.get("lat") is not None else None,
            "lon": round(v["lon"], 5) if v.get("lon") is not None else None,
        })

    return 0, {
        "bien": bien,
        "donnees": {"source": " ; ".join(sources), "derniere_vente_connue": fin.isoformat() if fin else None,
                    "annees": annees, "communes": communes},
        "criteres": criteres,
        "comparables": {"nombre": n, "prix_m2_tous": sorted(arrondi(p, 10) for p in prix_m2),
                        "prix_m2_median": arrondi(med, 10), "prix_m2_bas": arrondi(q1, 10),
                        "prix_m2_haut": arrondi(q3, 10), "prix_m2_min": arrondi(min(prix_m2), 10),
                        "prix_m2_max": arrondi(max(prix_m2), 10)},
        "estimation": estimation,
        "ecart": ecart,
        "concurrence": concurrence,
        "tendance_commune": tendance,
        "lecture_tendance": lecture,
        "reference_commune": reference,
        "fiabilite": fiabilite,
        "alertes": alertes,
        "ventes": ventes_out,
        "quartier": quartier,
    }


# --------------------------------------------------------------------------- affichage

def euros(x):
    return f"{x:,.0f} €".replace(",", " ") if x is not None else "?"


def nombre(x, signe=False):
    t = f"{x:+.1f}" if signe else f"{x:.1f}"
    if t.endswith(".0"):
        t = t[:-2]
    return t.replace(".", ",")


def jour(iso):
    d = en_date(iso)
    return d.strftime("%d/%m/%Y") if d else (iso or "?")


def resume(res):
    b, c = res.get("bien", {}), res.get("comparables", {})
    l = ["# Analyse des comparables", ""]
    if b.get("adresse_trouvee"):
        l.append(f"Bien : {b['adresse_trouvee']} · {b['type']} · {b['surface']:g} m²"
                 + (f" · {b['pieces']} pièces" if b.get("pieces") else ""))
    if b.get("prix_compare"):
        l.append(f"Prix comparé : {euros(b.get('prix_compare'))} (prix affiché : {euros(b.get('prix_affiche'))})")
    else:
        l.append("Pas encore de prix : estimation à partir des ventes signées.")
    l.append(f"Sources : {res.get('donnees', {}).get('source')}")
    cr = res.get("criteres", {})
    if cr.get("periode_mois"):
        l.append(f"Ventes retenues : {c.get('nombre', 0)} ventes signées entre le {jour(cr['du'])} et le {jour(cr['au'])}, "
                 f"de {cr['surface_min']} à {cr['surface_max']} m²"
                 + (f", à moins de {cr['rayon_m']} m" if cr.get("rayon_m") else ""))
    else:
        l.append(f"Ventes retenues : {c.get('nombre', 0)}")
    if not c.get("nombre"):
        l += ["", "Aucune vente comparable."]
        l += concurrence_md(res.get("concurrence"))
        l += [""] + [f"- {a}" for a in res.get("alertes", [])]
        return "\n".join(l)
    e, x = res["estimation"], res["ecart"]
    l += ["", "## Résultat (ventes signées)",
          f"- Prix au m² signé : {euros(c['prix_m2_median'])} au milieu (de {euros(c['prix_m2_min'])} à {euros(c['prix_m2_max'])})",
          f"- Valeur du bien d'après les ventes : {euros(e['valeur_mediane'])} (fourchette {euros(e['fourchette_basse'])} à {euros(e['fourchette_haute'])}, {e['base_fourchette']})"]
    if x:
        l += [f"- Écart du prix avec la valeur du milieu : {'+' if x['ecart_euros'] >= 0 else ''}{euros(x['ecart_euros'])} ({nombre(x['ecart_pct'], True)} %)",
              f"- Écart avec le haut de la fourchette : {nombre(x['ecart_haut_fourchette_pct'], True)} %",
              f"- Le prix au m² du bien ({euros(x['prix_m2_bien'])}) est au-dessus de {nombre(x['part_des_ventes_moins_cheres_pct'])} % des ventes comparables"]
    l.append(f"- Fiabilité : {res['fiabilite']}")
    if res.get("reference_commune"):
        rc = res["reference_commune"]
        l.append(f"- Toute la commune, {rc['periode']} : {euros(rc['prix_m2_median'])} au m² ({rc['ventes']} ventes)")
    if res.get("tendance_commune"):
        l.append("- Prix au m² du milieu dans la commune : " + " · ".join(
            f"{t['periode']} : {euros(t['prix_m2_median'])} ({t['ventes']} ventes)" for t in res["tendance_commune"]))
    lt = res.get("lecture_tendance")
    if lt:
        l.append(f"- Sur la dernière période ({lt['derniere_periode']} contre {lt['periode_precedente']}) : "
                 f"{nombre(lt['variation_derniere_periode_pct'], True)} %"
                 + (" (peu de ventes : variation fragile)" if lt["fragile"] else "")
                 + f" ; en {lt['periode_de_reference']}, par rapport au plus haut ({lt['plus_haut']}) : "
                 f"{nombre(lt['depuis_plus_haut_pct'], True)} %, et au plus bas ({lt['plus_bas']}) : {nombre(lt['depuis_plus_bas_pct'], True)} %")
    l += ["", "## Ventes les plus proches du bien", "",
          "| Date | Adresse | Surface | Pièces | Prix | Prix/m² | Distance | Remarque |", "|---|---|---|---|---|---|---|---|"]
    for v in res["ventes"]:
        surf = f"{v['surface']:g} m²" + (f" (Carrez {nombre(v['carrez'])})" if v.get("carrez") else "") + (f", terrain {v['terrain']} m²" if v.get("terrain") else "")
        l.append(f"| {jour(v['date'])} | {v['adresse']} | {surf} | {v['pieces'] or '?'} | {euros(v['prix'])} | {euros(v['prix_m2'])} | "
                 + (f"{v['distance_m']} m" if v.get("distance_m") is not None else "?") + f" | {v.get('remarque') or ''} |")
    l += concurrence_md(res.get("concurrence"))
    if not res.get("concurrence"):
        pa = res.get("page_annonces")
        if pa:
            l += ["", f"(Page d'annonces lue : {pa['lues']} annonces, aucune comparable au bien. Écartées : "
                  + ", ".join(f"{n} {k}" for k, n in pa["ecartees"].items()) + ".)"]
        else:
            l += ["", "(Pas encore d'annonces en cours : ouvre la recherche Leboncoin ci-dessous pour ajouter la concurrence.)"]
    if res.get("recherche_annonces"):
        l += ["", f"Recherche Leboncoin réglée sur le bien : {res['recherche_annonces']}"]
    if res.get("recherche_annonces_elargie"):
        l += [f"Recherche Leboncoin élargie (10 km autour, une pièce de plus ou de moins) : {res['recherche_annonces_elargie']}"]
    if res.get("alertes"):
        l += ["", "## À savoir"] + [f"- {a}" for a in res["alertes"]]
    return "\n".join(l)


def concurrence_md(cc):
    if not cc:
        return []
    l = ["", "## La concurrence en ce moment (annonces en cours, prix demandés)",
         f"- {cc['nombre']} annonces ; prix affiché au m² : {euros(cc['prix_m2_median'])} au milieu "
         f"(de {euros(cc['prix_m2_min'])} à {euros(cc['prix_m2_max'])}), soit {euros(cc['valeur_mediane_affichee'])} pour la surface du bien"]
    pa = cc.get("page")
    if pa:
        l.append(f"- Lues sur Leboncoin : {pa['lues']} annonces"
                 + (f" (sur {pa['annonces_sur_le_site']} pour cette recherche)" if pa.get("annonces_sur_le_site") else "")
                 + f", {pa['gardees']} gardées" + (" ; écartées : " + ", ".join(f"{n} {k}" for k, n in pa["ecartees"].items()) if pa["ecartees"] else ""))
    if cc.get("ecart_affiche_signe_pct") is not None:
        l.append(f"- Écart entre prix affichés et prix signés (au milieu) : {nombre(cc['ecart_affiche_signe_pct'], True)} %")
    if cc.get("au_dessus_des_ventes_signees") is not None:
        l.append(f"- Annonces plus chères au m² que le haut de la fourchette des ventes signées : {cc['au_dessus_des_ventes_signees']} sur {cc['nombre']}")
    if cc.get("anciennete_mediane_jours") is not None:
        l.append(f"- Ancienneté des annonces : {cc['anciennete_mediane_jours']} jours au milieu ; en ligne depuis plus de 3 mois : {cc['en_ligne_plus_de_3_mois']}")
    if cc.get("anciennete_mediane_trop_cheres_jours") is not None:
        l.append(f"- Ancienneté au milieu des annonces plus chères que les ventes signées : {cc['anciennete_mediane_trop_cheres_jours']} jours, "
                 f"contre {cc['anciennete_mediane_autres_jours']} jours pour les autres")
    if cc.get("avec_baisse") is not None:
        l.append(f"- Annonces qui ont déjà baissé leur prix : {cc['avec_baisse']}")
    if cc.get("part_annonces_moins_cheres_que_le_bien_pct") is not None:
        l.append(f"- Le prix affiché du bien est au-dessus de {nombre(cc['part_annonces_moins_cheres_que_le_bien_pct'])} % des annonces au m²")
    avec_dates = any(a["jours_en_ligne"] is not None for a in cc["annonces"])
    l += ["", "| Annonce | Surface | Pièces | Prix affiché | Prix/m² | " + ("En ligne depuis | " if avec_dates else "Détails | ") + "Baisse |",
          "|---|---|---|---|---|---|---|"]
    for a in cc["annonces"]:
        details = (f"{a['jours_en_ligne']} j" if a['jours_en_ligne'] is not None else "?") if avec_dates else \
            " · ".join(x for x in ([("étage " + a["etage"]) if a.get("etage") else ""] + [f"DPE {a['dpe']}" if a.get("dpe") else ""]
                                   + (a.get("extras") or []) + (["particulier"] if a.get("pro") is False else [])) if x) or "–"
        l.append(f"| {a['adresse'] or '?'} | {a['surface']:g} m² | {a['pieces'] or '?'} | {euros(a['prix'])} | {euros(a['prix_m2'])} | "
                 + details + " | " + ("oui" if a["baisse"] else ("non" if a["baisse"] is False else "?")) + " |")
    return l


def main():
    p = argparse.ArgumentParser(description="Analyse des comparables à partir des ventes DVF.")
    p.add_argument("--adresse")
    p.add_argument("--lat", type=float)
    p.add_argument("--lon", type=float)
    p.add_argument("--code-commune")
    p.add_argument("--type", required=True, choices=sorted(TYPES))
    p.add_argument("--surface", required=True, type=float, help="surface habitable en m²")
    p.add_argument("--pieces", type=int)
    p.add_argument("--prix", type=float,
                   help="facultatif : prix à comparer aux ventes (net vendeur si les honoraires sont à la charge de l'acquéreur, "
                        "sinon prix affiché). Sans prix : simple estimation.")
    p.add_argument("--prix-affiche", type=float)
    p.add_argument("--fichiers", nargs="+", help="fichiers geo-dvf de commune déjà téléchargés")
    p.add_argument("--ventes", help="CSV des ventes données par l'agent")
    p.add_argument("--annonces", help="CSV des annonces en cours recopiées par l'agent (prix affiché, surface, en ligne depuis, baisse)")
    p.add_argument("--page-annonces", nargs="+",
                   help="texte d'une ou plusieurs pages de résultats Leboncoin (lues dans le navigateur ou copiées par l'agent)")
    p.add_argument("--sans-recents", action="store_true", help="ne pas chercher les fichiers DVF bruts plus récents")
    p.add_argument("--minimum", type=int, default=8, help="nombre de ventes visé avant d'élargir la recherche")
    p.add_argument("--lignes", type=int, default=15, help="nombre de ventes listées")
    p.add_argument("--json", help="enregistre toutes les valeurs dans ce fichier")
    args = p.parse_args()

    try:
        code, res = analyser(args)
    except ReseauIndisponible as e:
        code, res = 3, {"erreur": "pas_internet", "message": f"{MESSAGE_SANS_INTERNET} Détail : {e}"}
    except Exception as e:  # message clair plutôt qu'une pile d'erreurs
        code, res = 1, {"erreur": "autre", "message": f"{type(e).__name__} : {e}"}

    infos = getattr(args, "infos_annonces", None)
    if infos and "erreur" not in res:
        res["recherche_annonces"] = infos["lien"]
        if infos.get("lien_elargi"):
            res["recherche_annonces_elargie"] = infos["lien_elargi"]
        if infos["page"]:
            if res.get("concurrence"):
                res["concurrence"]["page"] = infos["page"]
            else:
                res["page_annonces"] = infos["page"]

    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(res, fh, ensure_ascii=False, indent=2)
    print(res["message"] if "erreur" in res else resume(res))
    sys.exit(code)


if __name__ == "__main__":
    main()
