"""Le dossier à remettre au vendeur (Gamax Academy).

À partir du résultat de comparables.py (--json) et des informations de l'agent,
fabrique un PDF de 4 ou 5 pages A4 que l'agent imprime et pose sur la table :
une couverture « lettre » à son nom, les ventes signées autour du bien, la
concurrence s'il l'a relevée, le marché de la commune et les sources. Il prend
la couleur et le logo de l'agent (ses initiales sinon), jamais de photo du bien.
Il s'arrête aux faits : ni fourchette, ni valeur du bien, ni prix conseillé.
Le prix, c'est l'agent qui l'annonce.

    python3 dossier.py --analyse analyse.json --infos infos.json --sortie dossier.pdf

Codes de sortie : 0 fait, 1 informations manquantes, 2 aucune vente comparable.
"""

import argparse
import json
import math
import os
import re
import sys
import tempfile
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pdf_simple as ps  # noqa: E402

A4_L = 595
NUIT = (0, 0.098, 0.298)          # couleur par défaut, si l'agent n'en donne pas
TEXTE = (0.08, 0.09, 0.11)
GRIS = (0.36, 0.39, 0.44)
FILET = (0.88, 0.89, 0.91)
FILET_FONCE = (0.78, 0.8, 0.84)

NBSP = " "
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
        "novembre", "décembre"]
MOIS_COURTS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]
PETITS_MOTS = {"de", "du", "des", "la", "le", "les", "et", "au", "aux", "en", "sur", "sous", "a"}
ABREVIATIONS = {"AV": "Avenue", "AVE": "Avenue", "BD": "Boulevard", "CRS": "Cours", "PL": "Place", "IMP": "Impasse",
                "ALL": "Allée", "CHE": "Chemin", "CHEM": "Chemin", "RTE": "Route", "SQ": "Square", "PAS": "Passage",
                "RES": "Résidence", "QU": "Quai", "QUA": "Quai", "FG": "Faubourg", "LOT": "Lotissement",
                "HAM": "Hameau", "PROM": "Promenade", "R": "Rue"}


# --------------------------------------------------------------------------- mise en forme des valeurs

def nombre(v):
    return f"{int(round(v)):,}".replace(",", NBSP)


def euros(v):
    return nombre(v) + NBSP + "€"


def euros_m2(v):
    return euros(v) + "/m²"


def pourcent(v):
    s = f"{v:+.1f}".replace(".", ",")
    if s.endswith(",0"):
        s = s[:-2]
    return s + NBSP + "%"


def surface(v):
    return (f"{v:g}".replace(".", ",")) + NBSP + "m²"


def _date(iso):
    return date.fromisoformat(str(iso)[:10])


def date_longue(iso):
    d = _date(iso)
    return f"{'1er' if d.day == 1 else d.day} {MOIS[d.month - 1]} {d.year}"


def mois_annee(iso):
    d = _date(iso)
    return f"{MOIS_COURTS[d.month - 1]} {d.year}"


def _majuscule(mot):
    return "-".join(p[:1].upper() + p[1:].lower() for p in mot.split("-"))


def joli_nom_de_rue(s):
    """« CRS DU CHAPEAU ROUGE » → « Cours du Chapeau Rouge » ; aucun numéro en tête."""
    mots = (s or "").replace("'", " ").replace("’", " ").replace(",", " ").split()
    while mots and (mots[0][:1].isdigit() or mots[0].lower() in ("bis", "ter")):
        mots.pop(0)
    out, i = [], 0
    while i < len(mots):
        m, bas = mots[i], mots[i].lower()
        if i == 0 and m.upper() in ABREVIATIONS:
            out.append(ABREVIATIONS[m.upper()])
        elif bas in ("l", "d") and i + 1 < len(mots):
            out.append(bas + "’" + _majuscule(mots[i + 1]))
            i += 1
        elif bas in PETITS_MOTS and i > 0:
            out.append(bas)
        else:
            out.append(_majuscule(m))
        i += 1
    return " ".join(out)


def depuis(jours):
    if jours is None:
        return "–"
    if jours < 14:
        return f"{jours} jours"
    if jours < 61:
        return f"{round(jours / 7)} semaines"
    return f"{round(jours / 30.4)} mois"


def pluriel(n, mot):
    return f"{nombre(n)} {mot}{'s' if n and n > 1 else ''}"


def pourcent_sans_signe(v):
    s = f"{abs(v):.1f}".replace(".", ",")
    if s.endswith(",0"):
        s = s[:-2]
    return s + NBSP + "%"


def insecables(t):
    """Espaces insécables de la typographie française : « : », « % », « » » ne partent jamais seuls à la ligne."""
    for a, b in ((" :", NBSP + ":"), (" ;", NBSP + ";"), (" !", NBSP + "!"), (" ?", NBSP + "?"),
                 (" %", NBSP + "%"), (" »", NBSP + "»"), ("« ", "«" + NBSP)):
        t = t.replace(a, b)
    return t


def evolution(lt):
    """La tendance de la commune, en mots."""
    v = lt["variation_derniere_periode_pct"]
    sens = (f"a baissé de {pourcent_sans_signe(v)}" if v < 0 else
            f"a augmenté de {pourcent_sans_signe(v)}" if v > 0 else "est resté stable")
    phrase = f"En {lt['derniere_periode']}, le prix du milieu au m² {sens} par rapport à {lt['periode_precedente']}"
    dh = lt.get("depuis_plus_haut_pct")
    if dh and lt["plus_haut"] != lt["periode_de_reference"]:
        if v < 0:
            phrase += f", et de {pourcent_sans_signe(dh)} depuis {lt['plus_haut']}, l'année la plus haute"
        else:
            phrase += f", mais reste {pourcent_sans_signe(dh)} sous son niveau de {lt['plus_haut']}, l'année la plus haute"
    return phrase + (" (peu de ventes, à lire avec prudence)." if lt.get("fragile") else ".")


def tendance_du_quartier(analyse):
    """L'évolution du quartier si au moins deux années ont 5 ventes ou plus ; sinon None (on prend la commune)."""
    q = quartier(analyse)
    if q and sum(1 for t in q.get("tendance") or [] if t["ventes"] >= 5) >= 2:
        return q["tendance"], q.get("lecture_tendance")
    return None


def titres_pages(analyse):
    """Les pages après la couverture, dans l'ordre : (clé, titre)."""
    ville = commune(analyse)
    pages = [("ventes", "Ce qui s'est vendu autour de chez vous")]
    if analyse.get("concurrence"):
        pages.append(("concurrence", "Ce que voient vos acheteurs aujourd'hui"))
    if tendance_du_quartier(analyse):
        pages.append(("marche", "Le marché de votre quartier"))
    else:
        pages.append(("marche", f"Le marché à {ville}" if ville else "Le marché de votre secteur"))
    if quartier(analyse):
        pages.append(("liste", "Toutes les ventes du quartier"))
    return pages


# --------------------------------------------------------------------------- sélection des faits

def lire_montant(v):
    """312796, 312796.0, « 312 796 € » ou « 312 796,00 » → 312796."""
    if isinstance(v, (int, float)):
        return int(round(v))
    chiffres = re.sub(r"[^0-9]", "", str(v).split(",")[0].split(".")[0])
    if not chiffres:
        raise ValueError(v)
    return int(chiffres)


def ventes_choisies(analyse, choix, avertissements):
    """Les ventes que Claude a choisies pour le dossier (date et prix), retrouvées dans l'analyse, 12 au plus."""
    toutes, retenues = analyse.get("ventes") or [], []
    for c in choix:
        try:
            date_c, prix_c = str(c.get("date"))[:10], lire_montant(c.get("prix"))
        except (TypeError, ValueError, AttributeError):
            avertissements.append(f"Vente à montrer illisible ({c}) : laissée de côté.")
            continue
        v = next((v for v in toutes if str(v["date"])[:10] == date_c and int(round(v["prix"])) == prix_c), None)
        if v is None:
            avertissements.append(f"Vente du {date_c} à {prix_c} € introuvable dans l'analyse : laissée de côté.")
        elif v not in retenues:
            retenues.append(v)
    return retenues[:12]


def selection_ventes(analyse, choix=None, avertissements=None):
    """Les ventes du tableau : celles choisies par Claude (`ventes_du_dossier`), sinon les 12 premières sans les
    ventes atypiques ; de la plus récente à la plus ancienne."""
    ventes = ventes_choisies(analyse, choix, avertissements if avertissements is not None else []) if choix else []
    if not ventes:
        ventes = [v for v in analyse.get("ventes") or [] if not v.get("remarque")][:12]
    ventes.sort(key=lambda v: v["date"], reverse=True)
    return [formater_vente(v) for v in ventes]


LISTE_MAX = 60
RESUME = 10


def formater_vente(v):
    rue = v.get("rue") or re.sub(r"^\s*\d+\s*(bis|ter)?\s*,?\s*", "", v.get("adresse") or "", flags=re.I)
    return {
        "date": mois_annee(v["date"]),
        "rue": joli_nom_de_rue(rue) or "–",
        "distance": f"{nombre(v['distance_m'])}{NBSP}m" if v.get("distance_m") is not None else "–",
        "surface": surface(v["surface"]),
        "pieces": str(v["pieces"]) if v.get("pieces") else "–",
        "prix": euros(v["prix"]),
        "prix_m2": euros_m2(v["prix_m2"]),
        "lat": v.get("lat"), "lon": v.get("lon"),
    }


def quartier(analyse):
    q = analyse.get("quartier")
    return q if q and q.get("nombre") else None


def lignes_resume(analyse, choix=None, avertissements=None):
    """Les ventes du résumé (page 2) : les 10 plus proches du quartier, sans les ventes atypiques, de la plus
    proche à la plus éloignée ; sans quartier connu, la sélection des ventes comparables."""
    q = quartier(analyse)
    if choix:
        pool = {"ventes": (q["ventes"] if q else []) + list(analyse.get("ventes") or [])}
        ventes = ventes_choisies(pool, choix, avertissements if avertissements is not None else [])
        if ventes:
            ventes.sort(key=lambda v: (v.get("distance_m") is None, v.get("distance_m") or 0, v["date"]))
            return [formater_vente(v) for v in ventes[:12]]
    if not q:
        return selection_ventes(analyse)
    ventes = sorted((v for v in q["ventes"] if not v.get("remarque")), key=lambda v: (v["distance_m"], v["date"]))
    return [formater_vente(v) for v in ventes[:RESUME]]


def ventes_par_distance(q):
    return sorted(q["ventes"], key=lambda v: (v.get("distance_m") if v.get("distance_m") is not None else 1e9,
                                              [-int(x) for x in str(v["date"])[:10].split("-")]))


def lignes_liste(analyse):
    """La liste complète du quartier : les 60 ventes les plus proches, de la plus proche à la plus éloignée."""
    q = quartier(analyse)
    return [formater_vente(v) for v in ventes_par_distance(q)[:LISTE_MAX]] if q else []


def periode_exacte(q):
    """« entre le 28 juin 2025 et le 30 juin 2026 »."""
    return f"entre le {date_longue(q['du'])} et le {date_longue(q['au'])}"


def ecrire_liste_csv(analyse, chemin):
    """Toutes les ventes du quartier dans un fichier à ouvrir avec Excel (séparateur « ; »). Renvoie le nombre."""
    q = quartier(analyse)
    ventes = ventes_par_distance(q) if q else []
    with open(chemin, "w", encoding="utf-8-sig", newline="") as fh:
        fh.write("Date;Rue;Distance (m);Surface (m²);Pièces;Prix signé (€);Prix au m² (€)\n")
        for v in ventes:
            fh.write(";".join(str(x) for x in (v["date"], joli_nom_de_rue(v.get("rue") or ""), v.get("distance_m", ""),
                                               f"{v['surface']:g}".replace(".", ","), v.get("pieces") or "",
                                               int(round(v["prix"])), v["prix_m2"])) + "\n")
    return len(ventes)


def periode_ventes(analyse):
    """(du, au) en ISO : les critères de l'analyse, sinon les dates extrêmes des ventes ; (None, None) sinon."""
    crit = analyse.get("criteres") or {}
    if crit.get("du") and crit.get("au"):
        return crit["du"], crit["au"]
    dates = sorted(str(v["date"])[:10] for v in analyse.get("ventes") or [] if v.get("date"))
    return (dates[0], dates[-1]) if dates else (None, None)


def ventes_de_l_agent(analyse):
    return "ventes fournies" in ((analyse.get("donnees") or {}).get("source") or "")


def type_au_pluriel(analyse):
    return "maisons" if (analyse.get("bien") or {}).get("type") == "maison" else "appartements"


def commune(analyse):
    nom = (analyse.get("bien") or {}).get("commune")
    if not nom:
        nom = next((v.get("commune") for v in analyse.get("ventes") or [] if v.get("commune")), None)
    return nom


def verifier_infos(infos):
    agent = (infos or {}).get("agent") or {}
    manques = []
    for champ, libelle in (("nom", "le nom de l'agent"), ("agence", "le nom de l'agence"),
                           ("telephone", "le téléphone de l'agent")):
        if not str(agent.get(champ) or "").strip():
            manques.append(f"Il manque {libelle} (agent.{champ}) : il figure sur le dossier.")
    return manques


# --------------------------------------------------------------------------- styles

# Polices intégrées au PDF (dossier polices/, licence OFL). Sans elles, repli sur Helvetica.
_POLICES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "polices")
for _nom, _fichier in (("titre", "EBGaramond-Medium.ttf"), ("titre_fort", "EBGaramond-SemiBold.ttf"),
                       ("texte", "Inter-Regular.ttf"), ("moyen", "Inter-Medium.ttf"), ("fort", "Inter-SemiBold.ttf")):
    ps.charger_police(_nom, os.path.join(_POLICES, _fichier))

STYLES_GRAS = {"titre_fort", "moyen", "fort"}  # pour le repli Helvetica


def _police(style):
    return style if style in ps.POLICES else None


def mesure(texte, taille, style="texte", espacement=0):
    return ps.largeur(insecables(texte), taille, style in STYLES_GRAS, _police(style), espacement)


def ecrire(page, x, y, texte, taille, style="texte", couleur=TEXTE, espacement=0):
    page.texte(x, y, insecables(texte), taille, style in STYLES_GRAS, couleur, _police(style), espacement)


def paragraphe(page, x, y, texte, largeur, taille=10.5, style="texte", couleur=TEXTE, interligne=1.5, espacement=0):
    """Pose un texte coupé à la largeur ; renvoie le y de la ligne suivante."""
    for ligne in ps.couper(insecables(texte), largeur, taille, style in STYLES_GRAS, _police(style), espacement):
        page.texte(x, y, ligne, taille, style in STYLES_GRAS, couleur, _police(style), espacement)
        y += taille * interligne
    return y


def une_ligne(texte, largeur, taille, style="texte", espacement=0):
    """Le texte sur une seule ligne, raccourci avec « … » s'il est trop long."""
    texte = insecables(texte)
    if mesure(texte, taille, style, espacement) <= largeur:
        return texte
    while texte and mesure(texte + "…", taille, style, espacement) > largeur:
        texte = texte[:-1]
    return texte.rstrip() + "…"


def a_droite(page, x_droite, y, texte, taille, style="texte", couleur=TEXTE, espacement=0):
    ecrire(page, x_droite - mesure(texte, taille, style, espacement), y, texte, taille, style, couleur, espacement)


def centre(page, x_centre, y, texte, taille, style="texte", couleur=TEXTE):
    ecrire(page, x_centre - mesure(texte, taille, style) / 2, y, texte, taille, style, couleur)


def etiquette(page, x, y, texte, couleur=GRIS, taille=7.5):
    """Petite étiquette en capitales espacées."""
    ecrire(page, x, y, texte.upper(), taille, "fort", couleur, espacement=taille * 0.16)


# --------------------------------------------------------------------------- couleur et marque de l'agent

def lire_couleur(valeur):
    """« #6B1F2D », « 6b1f2d » ou « #6BF » → (r, g, b) entre 0 et 1 ; None si illisible."""
    v = str(valeur or "").strip().lstrip("#")
    if re.fullmatch(r"[0-9a-fA-F]{3}", v):
        v = "".join(c * 2 for c in v)
    if not re.fullmatch(r"[0-9a-fA-F]{6}", v):
        return None
    return tuple(int(v[i:i + 2], 16) / 255 for i in (0, 2, 4))


def lisible(c):
    """Assombrit une couleur trop claire pour être lue sur du blanc."""
    lum = lambda c: 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
    while lum(c) > 0.45:
        c = tuple(v * 0.85 for v in c)
    return c


def teinte(c, part):
    """La couleur mélangée à du blanc : part = 1 donne la couleur, 0 le blanc."""
    return tuple(v * part + (1 - part) for v in c)


def initiales(agent):
    mots = [m for m in re.split(r"[\s'’\-]+", agent.get("agence") or agent.get("nom") or "") if m]
    mots = [m for m in mots if m.lower() not in PETITS_MOTS | {"l", "d", "&"}] or mots
    return "".join(m[0].upper() for m in mots[:2]) or "•"


class Marque:
    """Ce qui porte l'identité de l'agent sur chaque page : couleur, logo ou initiales."""

    def __init__(self, agent, avertissements):
        brute = agent.get("couleur")
        c = lire_couleur(brute) if brute else None
        if brute and c is None:
            avertissements.append(f"Couleur « {brute} » illisible (attendu : un code comme #1F4D45) : couleur par défaut.")
        self.couleur = lisible(c) if c else NUIT
        self.logo = preparer_image(agent.get("logo"), "Logo", avertissements)
        self.initiales = initiales(agent)
        self.agent = agent
        self.photo = preparer_image(agent.get("photo"), "Photo de l'agent", avertissements)
        self.vendeur = None

    def pastille(self, page, x, y, cote, taille_texte):
        """Le logo (dans un cadre de cote × 3 de large au plus) ou les initiales dans un carré ; renvoie la largeur."""
        if self.logo:
            _, (pw, ph) = self.logo
            h = cote
            w = min(cote * 3, h * pw / ph)
            h = w * ph / pw
            page.image_jpeg(self.logo[0], x, y + (cote - h) / 2, w, h)
            return w
        page.rect(x, y, cote, cote, remplissage=self.couleur)
        centre(page, x + cote / 2, y + cote / 2 + taille_texte * 0.36, self.initiales, taille_texte, "fort", (1, 1, 1))
        return cote


# --------------------------------------------------------------------------- images

def preparer_image(chemin, quoi, avertissements):
    """(chemin JPEG, (largeur, hauteur)) ou None ; convertit en JPEG si Pillow est là."""
    if not chemin:
        return None
    if not os.path.exists(chemin):
        avertissements.append(f"{quoi} : fichier introuvable ({chemin}), image laissée de côté.")
        return None
    dims = ps.dimensions_jpeg(chemin)
    if dims:
        return chemin, dims
    try:
        from PIL import Image
        with Image.open(chemin) as img:
            sortie = tempfile.NamedTemporaryFile(suffix=".jpg", delete=False).name
            fond = Image.new("RGB", img.size, (255, 255, 255))
            rgba = img.convert("RGBA")
            fond.paste(rgba, mask=rgba.split()[3])
            fond.save(sortie, "JPEG", quality=92)
        dims = ps.dimensions_jpeg(sortie)
        if dims:
            return sortie, dims
    except Exception:  # Pillow absent ou format illisible (HEIC sans greffon…)
        pass
    avertissements.append(f"{quoi} : « {os.path.basename(chemin)} » n'est pas une image JPEG et n'a pas pu être "
                          "convertie, image laissée de côté.")
    return None


# --------------------------------------------------------------------------- éléments des pages intérieures

M = 48                 # marges des pages intérieures
D = A4_L - M           # bord droit
L = D - M              # largeur utile


# Le titre du document : « Avis de valeur » (outil 1) ou « Point sur la vente » (outil 2, bien déjà en vente).
TITRES_DOCUMENT = {"avis": ("Avis", "de valeur"), "vente": ("Point sur", "la vente")}


def titre_document(infos):
    return TITRES_DOCUMENT.get((infos or {}).get("document"), TITRES_DOCUMENT["avis"])


def entete(page, marque, numero, rubrique, titre):
    if marque.vendeur:
        nom_doc = " ".join(getattr(marque, "document", TITRES_DOCUMENT["avis"]))
        a_droite(page, D, 46, une_ligne(f"{nom_doc} · {marque.vendeur}", L, 7.5), 7.5, "texte", GRIS)
    etiquette(page, M, 78, f"{numero:02d} · {rubrique}", marque.couleur)
    return paragraphe(page, M, 116, titre, L, 33, "titre", TEXTE, 1.05) + 8


def chiffre(page, x, y, texte, taille, couleur=TEXTE):
    """Les gros chiffres : Inter SemiBold, un peu resserré (le Garamond y faisait « document généré »)."""
    ecrire(page, x, y, texte, taille, "fort", couleur, -taille * 0.03)


def mesure_chiffre(texte, taille):
    return mesure(texte, taille, "fort", -taille * 0.03)


def chiffre_centre(page, xc, y, texte, taille, couleur=TEXTE):
    chiffre(page, xc - mesure_chiffre(texte, taille) / 2, y, texte, taille, couleur)


def chiffre_cle(page, y, marque, valeur, legende, complement=None):
    """Le grand chiffre entre deux filets, avec sa légende à droite."""
    page.ligne(M, y, D, y, FILET, 0.8)
    chiffre(page, M, y + 44, valeur, 34, marque.couleur)
    x = M + mesure_chiffre(valeur, 34) + 16
    y2 = paragraphe(page, x, y + 28, legende, D - x, 9, "texte", GRIS, 1.45)
    if complement:
        paragraphe(page, x, y2 + 2, complement, D - x, 9.5, "moyen", TEXTE, 1.45)
    page.ligne(M, y + 64, D, y + 64, FILET, 0.8)
    return y + 64


def nuage(page, y, marque, valeurs, milieu, repere=None):
    """Chaque vente est un point placé selon son prix au m² ; trait pointillé au prix du milieu."""
    if not valeurs:
        return y
    bas_v, haut_v = min(valeurs + [milieu]), max(valeurs + [milieu])
    pas = 2000 if haut_v - bas_v > 6000 else 1000
    lo, hi = (bas_v // pas) * pas, -(-haut_v // pas) * pas
    if hi == lo:
        hi = lo + pas
    gauche, droite = M + 12, D - 12
    x = lambda v: gauche + (v - lo) / (hi - lo) * (droite - gauche)
    axe = y + 70
    page.ligne(M, axe, D, axe, FILET_FONCE, 0.8)
    t = lo
    while t <= hi:
        centre(page, x(t), axe + 13, euros(t), 7.5, "texte", GRIS)
        t += pas
    for i, v in enumerate(sorted(valeurs)):
        page.cercle(x(v), axe - 9 - (i % 4) * 9.5, 3.6, marque.couleur)
    xm = x(milieu)
    page.ligne(xm, y + 4, xm, axe + 3, TEXTE, 0.9, tirets=(2.5, 2.5))
    libelle = f"Milieu : {euros_m2(milieu)}"
    lx = xm + 5 if xm + 5 + mesure(libelle, 8, "fort") <= D else xm - 5 - mesure(libelle, 8, "fort")
    ecrire(page, lx, y + 11, libelle, 8, "fort", TEXTE)
    if repere is not None:
        xr = x(min(max(repere, lo), hi))
        page.ligne(xr, y + 22, xr, axe + 3, marque.couleur, 1.2)
        lib = f"Votre prix : {euros_m2(repere)}"
        lx = xr + 5 if xr + 5 + mesure(lib, 8, "fort") <= D else xr - 5 - mesure(lib, 8, "fort")
        ecrire(page, lx, y + 29, lib, 8, "fort", marque.couleur)
    ecrire(page, M, axe + 30, "Chaque point est une vente signée, placée selon son prix au m².", 7.5, "texte", GRIS)
    return axe + 44


def tableau(page, y, colonnes, lignes, marque, surlignees=(), h=19, taille=9):
    """colonnes : (titre, largeur, 'g' ou 'd') ; lignes : listes de textes."""
    x = M
    for titre, l, align in colonnes:
        t = une_ligne(titre.upper(), l - 10, 6.8, "fort", 0.9)
        if align == "d":
            a_droite(page, x + l - 4, y + 11, t, 6.8, "fort", GRIS, 0.9)
        else:
            ecrire(page, x + 4, y + 11, t, 6.8, "fort", GRIS, 0.9)
        x += l
    y += 17
    page.ligne(M, y, D, y, TEXTE, 0.9)
    for n, ligne in enumerate(lignes):
        if n in surlignees:
            page.rect(M, y, L, h, remplissage=teinte(marque.couleur, 0.09))
        x = M
        for (titre, l, align), valeur in zip(colonnes, ligne):
            t = une_ligne(valeur, l - 10, taille)
            base = y + h / 2 + taille * 0.36
            if align == "d":
                a_droite(page, x + l - 4, base, t, taille)
            else:
                ecrire(page, x + 4, base, t, taille)
            x += l
        y += h
        page.ligne(M, y, D, y, FILET, 0.5)
    return y + 12


def liste(page, x, y, titre, elements, largeur, marque):
    etiquette(page, x, y, titre, marque.couleur, 7)
    y += 18
    for e in elements:
        ecrire(page, x, y, "•", 10, "texte", marque.couleur)
        for l in ps.couper(insecables(str(e)), largeur - 12, 10, False, _police("texte")):
            ecrire(page, x + 12, y, l, 10)
            y += 15
        y += 3
    return y


# --------------------------------------------------------------------------- les pages

def puces(page, x, y, textes, fond, couleur_texte, taille=8.5, largeur_max=None):
    """Petites étiquettes arrondies côte à côte (type, surface, pièces…) ; renvoie le y du bas."""
    x0, h = x, taille * 2.3
    for t in textes:
        l = mesure(t, taille, "moyen") + 16
        if largeur_max and x + l > x0 + largeur_max:
            x, y = x0, y + h + 6
        page.rect(x, y, l, h, remplissage=fond)
        ecrire(page, x + 8, y + h / 2 + taille * 0.36, t, taille, "moyen", couleur_texte)
        x += l + 6
    return y + h


def infos_cles(analyse, infos):
    """Les étiquettes du bien : type, surface, pièces, puis ce que l'agent a donné (chambres, étage, DPE)."""
    a, b = analyse.get("bien") or {}, infos.get("bien") or {}
    out = [(a.get("type") or "bien").capitalize()]
    if a.get("surface"):
        out.append(surface(a["surface"]))
    if a.get("pieces"):
        out.append(f"{a['pieces']} pièces")
    for cle, format_ in (("chambres", "{} ch."), ("etage", "{}"), ("dpe", "DPE {}")):
        if b.get(cle) not in (None, ""):
            out.append(format_.format(b[cle]))
    return out


def page_couverture(page, analyse, infos, jour, marque, ctx=None):
    """Couverture « Avis de valeur » : date et vendeur, carte de l'agent, plan du quartier et le bien."""
    agent, bien_i, bien_a = infos["agent"], infos.get("bien") or {}, analyse.get("bien") or {}
    m, largeur = 54, A4_L - 108
    w = marque.pastille(page, m, 48, 36, 12)
    ecrire(page, m + w + 12, 70, une_ligne(agent["agence"], largeur - w - 12, 11.5, "fort"), 11.5, "fort")

    bandeau = _date(jour).strftime("%d/%m/%Y") + (f"  |  {infos['vendeur']}" if infos.get("vendeur") else "")
    lb = mesure(bandeau, 9.5, "moyen") + 24
    page.rect(m, 122, lb, 24, remplissage=TEXTE)
    ecrire(page, m + 12, 138, bandeau, 9.5, "moyen", (1, 1, 1))
    ligne1, ligne2 = titre_document(infos)
    ecrire(page, m, 222, ligne1, 64, "titre_fort", TEXTE)
    ecrire(page, m, 286, ligne2, 64, "titre_fort", TEXTE)

    # carte de l'agent
    cx, cy, cl, ch = 318, 168, A4_L - m - 318, 124
    page.rect(cx, cy, cl, ch, remplissage=teinte(marque.couleur, 0.08))
    tx = cx + 16
    if marque.photo:
        page.image_ronde(marque.photo[0], cx + 44, cy + 44, 28)
        tx = cx + 84
    ecrire(page, tx, cy + 36, une_ligne(agent["nom"], cx + cl - tx - 12, 12.5, "fort"), 12.5, "fort")
    ecrire(page, tx, cy + 52, une_ligne(agent.get("titre") or "Conseiller immobilier", cx + cl - tx - 12, 9),
           9, "texte", GRIS)
    yl = cy + 86
    for ligne_ in (agent["telephone"], agent.get("email")):
        if ligne_:
            ecrire(page, cx + 16, yl, une_ligne(ligne_, cl - 32, 9.5), 9.5, "texte", TEXTE)
            yl += 16

    # plan à gauche, bandeau du bien à droite, pleine largeur
    haut, bas = 352, 742
    pl = (ctx or {}).get("plan_couverture")
    if pl:
        dessiner_plan(page, 0, haut, A4_L / 2, bas - haut, pl, marque, bien=(bien_a.get("lat"), bien_a.get("lon")))
    else:
        page.rect(0, haut, A4_L / 2, bas - haut, remplissage=teinte(marque.couleur, 0.12))
    page.rect(A4_L / 2, haut, A4_L / 2, bas - haut, remplissage=marque.couleur)
    blanc = (1, 1, 1)
    x2 = A4_L / 2 + 30
    lp = A4_L - m - x2  # le texte s'arrête à la marge de droite
    clair = teinte(marque.couleur, 0.32)  # sur le fond de couleur : un blanc légèrement teinté
    y = paragraphe(page, x2, haut + 52, "Informations clés du bien", lp, 16, "fort", blanc, 1.25) + 4
    adresse = bien_i.get("adresse") or bien_a.get("adresse_trouvee") or ""
    y = paragraphe(page, x2, y, adresse, lp, 10, "texte", clair, 1.45) + 22
    faits = faits_du_bien(analyse, infos)
    col = lp / 2
    commune_t = min([taille_qui_tient(v, col - 18, 17) for l_, v in faits if l_ != "DPE"] or [17])
    for i, (lib, val) in enumerate(faits):
        cx, cy = x2 + (i % 2) * col, y + (i // 2) * 62
        page.ligne(cx, cy, cx + col - 14, cy, clair, 0.6)
        etiquette(page, cx, cy + 16, lib, clair, 7)
        valeur_fait(page, cx, cy + 42, lib, val, commune_t, blanc, col - 18)

    ecrire(page, m, 772, une_ligne(agent["agence"], largeur, 9.5, "fort"), 9.5, "fort")
    y = 787
    for ligne_ in (agent.get("adresse_agence"), agent.get("site")):
        if ligne_:
            ecrire(page, m, y, une_ligne(ligne_, largeur, 9), 9, "texte", GRIS)
            y += 14


COLONNES_VENTES = [("Date", 58, "g"), ("Rue", 160, "g"), ("Distance", 52, "d"), ("Surface", 50, "d"),
                   ("Pièces", 40, "d"), ("Prix signé", 72, "d"), ("Prix au m²", 67, "d")]


def cellules(l):
    return [l["date"], l["rue"], l["distance"], l["surface"], l["pieces"], l["prix"], l["prix_m2"]]


def page_ventes(page, analyse, infos, lignes, marque, numero, ctx=None):
    q = quartier(analyse)
    c, crit = (q, q) if q else (analyse["comparables"], analyse.get("criteres") or {})
    n = c["nombre"]
    y = entete(page, marque, numero, "Les ventes signées", dict(titres_pages(analyse))["ventes"])
    if q:
        zone = f"à moins de {nombre(q['rayon_m'])}{NBSP}m de votre bien"
    elif crit.get("rayon_m"):
        zone = f"à moins de {nombre(crit['rayon_m'])}{NBSP}m de votre bien"
    else:
        zone = "dans votre secteur" if ventes_de_l_agent(analyse) else "dans la commune"
    phrase = f"{nombre(n)} {type_au_pluriel(analyse) if n > 1 else type_au_pluriel(analyse)[:-1]}"
    if crit.get("surface_min") and crit.get("surface_max"):
        phrase += f" de {crit['surface_min']} à {crit['surface_max']}{NBSP}m²"
    phrase += f", vendu{'s' if n > 1 else ''} {zone}"
    du, au = (q["du"], q["au"]) if q else periode_ventes(analyse)
    if du:
        d1, d2 = _date(du), _date(au)
        phrase += (f" {periode_exacte(q)}" if q else
                   f" entre {MOIS[d1.month - 1]} {d1.year} et {MOIS[d2.month - 1]} {d2.year}")
    if ventes_de_l_agent(analyse):
        phrase += " (ventes fournies par votre conseiller)"
    y = paragraphe(page, M, y, phrase + ".", L, 10.5, "texte", GRIS, 1.55)
    if n < 5:
        y = paragraphe(page, M, y, "Peu de ventes comparables : ces chiffres donnent un ordre de grandeur.", L, 10,
                       "moyen", TEXTE, 1.5)

    en_vente, surface_bien = infos.get("en_vente") or {}, (analyse.get("bien") or {}).get("surface")
    repere = round(en_vente["prix_affiche"] / surface_bien / 10) * 10 if en_vente.get("prix_affiche") and surface_bien else None
    y = chiffre_cle(page, y + 8, marque, euros_m2(c["prix_m2_median"]),
                    "prix du milieu au m² : la moitié des ventes au-dessus, l'autre en dessous",
                    f"Votre prix affiché : {euros_m2(repere)}" if repere else None)
    pl = (ctx or {}).get("plan_ventes")
    bien_a = analyse.get("bien") or {}
    if pl and any(l.get("lat") is not None for l in lignes):
        y += 14
        points = [(l["lat"], l["lon"], str(i + 1), marque.couleur) for i, l in enumerate(lignes) if l.get("lat") is not None]
        dessiner_plan(page, M, y, L, 205, pl, marque, bien=(bien_a.get("lat"), bien_a.get("lon")), points=points)
        y += 205 + 4
        colonnes = [("", 20, "g")] + [(t, (140 if t == "Rue" else l_), a) for t, l_, a in COLONNES_VENTES]
        y0 = y + 4
        y = tableau(page, y0, colonnes, [[""] + cellules(l) for l in lignes], marque, h=18, taille=8.5)
        for i in range(len(lignes)):
            pastille_numero(page, M + 9, y0 + 17 + i * 18 + 9, str(i + 1), marque.couleur, 6.4)
    else:
        valeurs = c.get("prix_m2_tous") or [v["prix_m2"] for v in (c.get("ventes") or analyse.get("ventes") or [])]
        y = nuage(page, y + 16, marque, list(valeurs), c["prix_m2_median"], repere)
        if q:
            etiquette(page, M, y + 6, f"Les {len(lignes)} ventes les plus proches de votre bien", marque.couleur)
            y += 12
        y = tableau(page, y + 4, COLONNES_VENTES, [cellules(l) for l in lignes], marque)
    if ventes_de_l_agent(analyse):
        source = "Source : ventes signées fournies par votre conseiller. Rues indiquées sans numéro."
    else:
        source = ("Source : ventes signées chez le notaire, publiées par l'État (« Demandes de valeurs foncières », "
                  "data.gouv.fr), avec quelques mois de retard. Prix de l'acte, hors frais de notaire. "
                  "Rues indiquées sans numéro." + (" La liste de toutes les ventes du quartier est en fin de dossier."
                                                   if q else ""))
    paragraphe(page, M, y, source, L, 7.5, "texte", GRIS, 1.5)


def pages_liste(pdf, analyse, marque, numero):
    """La liste complète des ventes du quartier (60 au plus), sur autant de pages que nécessaire."""
    q = quartier(analyse)
    lignes = lignes_liste(analyse)
    page = pdf.nouvelle_page()
    y = entete(page, marque, numero, "La liste complète", dict(titres_pages(analyse))["liste"])
    texte = (f"{q['nombre']} ventes d'{type_au_pluriel(analyse)} de {q['surface_min']} à {q['surface_max']}{NBSP}m² "
             f"signées à moins de {nombre(q['rayon_m'])}{NBSP}m de votre bien {periode_exacte(q)}, "
             "de la plus proche à la plus éloignée.")
    if q["nombre"] > LISTE_MAX:
        texte += (f" Voici les {LISTE_MAX} plus proches ; la liste complète des {q['nombre']} ventes est disponible "
                  "sur demande auprès de votre conseiller.")
    y = paragraphe(page, M, y, texte, L, 10.5, "texte", GRIS, 1.55) + 6
    h, i = 15, 0
    while i < len(lignes):
        place = max(1, int((780 - y - 17 - 12) // h))
        y = tableau(page, y, COLONNES_VENTES, [cellules(l) for l in lignes[i:i + place]], marque, h=h, taille=8.5)
        i += place
        if i < len(lignes):
            page = pdf.nouvelle_page()
            etiquette(page, M, 78, f"{numero:02d} · La liste complète (suite)", marque.couleur)
            y = 96
    ecrire(page, M, y, "Rues indiquées sans numéro. Prix de l'acte, hors frais de notaire.", 7.5, "texte", GRIS)


def page_concurrence(page, analyse, infos, jour, marque, numero):
    cc, c = analyse["concurrence"], analyse["comparables"]
    y = entete(page, marque, numero, "La concurrence", dict(titres_pages(analyse))["concurrence"])
    y = paragraphe(page, M, y, f"{pluriel(cc['nombre'], 'bien')} comparable{'s' if cc['nombre'] > 1 else ''} au vôtre "
                   "en vente en ce moment dans le secteur. Ce sont des prix demandés : les prix signés sont en général "
                   "plus bas.", L, 10.5, "texte", GRIS, 1.55) + 8
    cases = [(euros_m2(cc["prix_m2_median"]), "prix du milieu demandé"),
             (euros_m2(c["prix_m2_median"]), "prix du milieu signé")]
    if cc.get("ecart_affiche_signe_pct") is not None:
        cases.append((pourcent(cc["ecart_affiche_signe_pct"]), "écart habituel entre les deux"))
    page.ligne(M, y, D, y, FILET, 0.8)
    l = L / len(cases)
    for i, (valeur, legende) in enumerate(cases):
        x = M + i * l + (0 if i == 0 else 16)
        if i:
            page.ligne(M + i * l, y + 12, M + i * l, y + 58, FILET, 0.8)
        chiffre(page, x, y + 38, valeur, 24, marque.couleur if i < 2 else TEXTE)
        ecrire(page, x, y + 54, une_ligne(legende, l - 20, 8.5), 8.5, "texte", GRIS)
    page.ligne(M, y + 68, D, y + 68, FILET, 0.8)
    y += 86
    en_vente, surface_bien = infos.get("en_vente") or {}, (analyse.get("bien") or {}).get("surface")
    if en_vente.get("prix_affiche") and surface_bien:
        y = paragraphe(page, M, y, "Votre prix affiché : " + euros_m2(round(en_vente["prix_affiche"] / surface_bien / 10) * 10),
                       L, 10, "moyen", TEXTE) + 6

    annonces = cc.get("annonces") or []
    tableau_max = 16
    if len(annonces) > tableau_max and surface_bien:
        # les plus ressemblantes en surface, puis rangées par prix au m² (sinon on ne verrait que les moins chères)
        annonces = sorted(sorted(annonces, key=lambda a: abs(a["surface"] - surface_bien))[:tableau_max],
                          key=lambda a: a["prix_m2"])
    surlignees = {i for i, a in enumerate(annonces) if a.get("baisse") or (a.get("jours_en_ligne") or 0) > 91}
    # Leboncoin n'affiche pas la date de mise en ligne dans ses résultats : on montre alors l'étage.
    avec_dates = any(a.get("jours_en_ligne") is not None for a in annonces)
    colonnes = [("Secteur", 175, "g"), ("Surface", 52, "d"), ("Prix demandé", 84, "d"), ("Prix au m²", 70, "d"),
                ("En ligne" if avec_dates else "Étage", 64, "d"), ("Baisse", L - 445, "d")]
    secteur = (lambda a: a.get("adresse") or "–") if cc.get("page") else (lambda a: joli_nom_de_rue(a.get("adresse") or "") or "–")
    lignes = [[secteur(a), surface(a["surface"]), euros(a["prix"]),
               euros_m2(a["prix_m2"]),
               depuis(a.get("jours_en_ligne")) if avec_dates else (a.get("etage") or "–").replace("RDC", "rdc"),
               "oui" if a.get("baisse") else "–"]
              for a in annonces[:tableau_max]]
    y = tableau(page, y, colonnes, lignes, marque, surlignees)
    faits = []
    if cc.get("en_ligne_plus_de_3_mois"):
        faits.append(f"{cc['en_ligne_plus_de_3_mois']} en ligne depuis plus de 3 mois")
    if cc.get("avec_baisse"):
        faits.append(f"{cc['avec_baisse']} avec une baisse de prix")
    if faits:
        y = paragraphe(page, M, y + 2, "En couleur : " + " et ".join(faits) + ".", L, 9.5, "moyen", TEXTE)
    pa = cc.get("page") or {}
    source = "sur Leboncoin" if pa else "sur les portails immobiliers"
    note = f"Relevé {source} le {date_longue(jour)}"
    if pa.get("lues"):
        note += f" : {pa['lues']} annonces lues" + (f" sur {nombre(pa['annonces_sur_le_site'])} pour cette recherche"
                                                    if pa.get("annonces_sur_le_site") else "")
    if len(cc.get("annonces") or []) > tableau_max:
        note += f". Le tableau montre les {tableau_max} plus proches en surface ; les chiffres portent sur toutes"
    y = paragraphe(page, M, y + 4, note + ".", L, 7.5, "texte", GRIS, 1.5)
    if infos.get("concurrence_elargie"):
        paragraphe(page, M, y + 2, infos["concurrence_elargie"].strip().rstrip(".") + ".", L, 7.5, "moyen", TEXTE, 1.5)


def page_marche(page, analyse, infos, marque, numero, ctx=None):
    ville = commune(analyse)
    y = entete(page, marque, numero, "Le marché", dict(titres_pages(analyse))["marche"])
    tq = tendance_du_quartier(analyse)
    tendance = tq[0] if tq else (analyse.get("tendance_commune") or [])
    lt = tq[1] if tq else analyse.get("lecture_tendance")
    if tendance:
        if tq:
            q = quartier(analyse)
            intro = (f"Prix du milieu au m² des {type_au_pluriel(analyse)} de {q['surface_min']} à {q['surface_max']}{NBSP}m² "
                     f"vendus à moins de {nombre(q['rayon_m'])}{NBSP}m de votre bien, année par année.")
        else:
            intro = (f"Prix du milieu au m² des {type_au_pluriel(analyse)} vendus" + (f" à {ville}" if ville else "")
                     + ", année par année.")
        y = paragraphe(page, M, y, intro, L, 10.5, "texte", GRIS, 1.55) + 30
        haut, base = 165, y + 165
        vmax = max(t["prix_m2_median"] for t in tendance)
        case = L / len(tendance)
        lb = min(54, case * 0.55)
        for i, t in enumerate(tendance):
            xc = M + i * case + case / 2
            h = haut * t["prix_m2_median"] / vmax
            page.rect(xc - lb / 2, base - h, lb, h,
                      remplissage=marque.couleur if i == len(tendance) - 1 else teinte(marque.couleur, 0.28))
            centre(page, xc, base - h - 7, euros(t["prix_m2_median"]), 9.5, "fort")
            centre(page, xc, base + 16, une_ligne(t["periode"], case - 4, 9.5), 9.5)
            centre(page, xc, base + 29, une_ligne(pluriel(t["ventes"], "vente").replace(" ", NBSP), case - 4, 7.5),
                   7.5, "texte", GRIS)
        page.ligne(M, base, D, base, FILET_FONCE, 0.8)
        y = base + 52
        if lt:
            y = paragraphe(page, M, y, evolution(lt), L, 10.5, "texte", TEXTE, 1.55)
    else:
        texte = ("Pas de courbe des prix de la commune ici : l'étude s'appuie sur les ventes fournies par votre "
                 "conseiller." if ventes_de_l_agent(analyse) else
                 "Pas assez de ventes publiées dans la commune pour suivre l'évolution des prix.")
        y = paragraphe(page, M, y, texte, L, 10.5, "texte", GRIS, 1.55)

    q = quartier(analyse)
    c_ = q or analyse.get("comparables") or {}
    valeurs = list(c_.get("prix_m2_tous") or [])
    if valeurs and y < 560 and (ctx or {}).get("plan_ventes"):  # sans plan, le nuage est sur la page des ventes
        y += 30
        page.ligne(M, y, D, y, FILET, 0.8)
        etiquette(page, M, y + 24, "Combien de ventes à chaque prix", marque.couleur)
        if q:
            qui = (f"Les {len(valeurs)} ventes d'{type_au_pluriel(analyse)} de {q['surface_min']} à {q['surface_max']}{NBSP}m² "
                   f"signées à moins de {nombre(q['rayon_m'])}{NBSP}m de votre bien {periode_exacte(q)}")
        else:
            du, au = periode_ventes(analyse)
            qui = f"Les {len(valeurs)} ventes retenues" + (f", signées entre le {date_longue(du)} et le {date_longue(au)}" if du else "")
        paragraphe(page, M, y + 42, f"{qui}, rangées par tranche de prix au m². La colonne foncée contient le prix du milieu "
                   f"({euros_m2(c_['prix_m2_median'])}).", L, 9, "texte", GRIS, 1.45)
        histogramme(page, M, y + 72, L, 150, valeurs, c_["prix_m2_median"], marque)


def page_sources(page, analyse, infos, jour, marque, numero):
    crit, c = analyse.get("criteres") or {}, analyse["comparables"]
    y = entete(page, marque, numero, "Nos sources", dict(titres_pages(analyse))["sources"])
    zone = f"dans un rayon de {nombre(crit['rayon_m'])}{NBSP}m" if crit.get("rayon_m") else "dans le même secteur"
    taille = (f"de {crit['surface_min']} à {crit['surface_max']}{NBSP}m²" if crit.get("surface_min")
              else "de surface proche")
    du, au = periode_ventes(analyse)
    periode = f", du {date_longue(du)} au {date_longue(au)}" if du else ""
    if ventes_de_l_agent(analyse):
        textes = [f"Ces chiffres viennent des ventes fournies par votre conseiller, signées chez le notaire. Ont été "
                  f"retenues les ventes de biens du même type, {taille}, {zone}{periode}.",
                  "Les numéros de rue ne sont pas indiqués."]
    else:
        textes = ["Ces chiffres viennent des ventes réellement signées chez le notaire, publiées par l'État (base "
                  "« Demandes de valeurs foncières », data.gouv.fr). Ont été retenues les ventes de biens du même "
                  f"type, {taille}, {zone}{periode}. Ces ventes sont publiées avec plusieurs mois de retard : les plus "
                  "récentes n'y figurent pas encore. Les numéros de rue ne sont pas indiqués, conformément aux règles "
                  "d'usage de ces données."]
    if analyse.get("concurrence"):
        textes.append(f"Les biens en vente ont été relevés sur les portails immobiliers le {date_longue(jour)} : ce sont "
                      "des prix demandés, pas des prix signés.")
    if c["nombre"] < 5:
        textes.append("Peu de ventes comparables : ces chiffres donnent un ordre de grandeur.")
    for t in textes:
        y = paragraphe(page, M, y, t, L, 10.5, "texte", TEXTE, 1.6) + 8

    agent = infos["agent"]
    y = max(y + 40, 640)
    page.ligne(M, y, D, y, FILET, 0.8)
    etiquette(page, M, y + 24, "Votre conseiller", marque.couleur)
    ecrire(page, M, y + 52, une_ligne(agent["nom"], L, 20, "titre_fort"), 20, "titre_fort")
    contact = f"{agent['agence']} · {agent['telephone']}" + (f" · {agent['email']}" if agent.get("email") else "")
    paragraphe(page, M, y + 72, contact, L, 10, "texte", GRIS, 1.5)


def pieds_de_page(pdf, marque):
    """Pied des pages intérieures : la marque de l'agent à gauche, le numéro à droite (pas sur la couverture)."""
    total, agent = len(pdf.pages), marque.agent
    for i, page in enumerate(pdf.pages[1:-1], start=2):  # ni la couverture, ni la page contact
        page.ligne(M, 797, D, 797, FILET, 0.6)
        numero = f"{i} / {total}"
        if marque.logo:
            w = marque.pastille(page, M, 806, 14, 6)
        else:
            page.rect(M, 806, 14, 14, remplissage=marque.couleur)
            centre(page, M + 7, 815.6, marque.initiales, 6, "fort", (1, 1, 1))
            w = 14
        texte = une_ligne(f"{agent['nom']} · {agent['telephone']} · {agent['agence']}",
                          L - w - 10 - mesure(numero, 7.5) - 16, 7.5)
        ecrire(page, M + w + 8, 816, texte, 7.5, "texte", GRIS)
        a_droite(page, D, 816, numero, 7.5, "texte", GRIS)


# --------------------------------------------------------------------------- plans, repères et barres

COULEURS_POI = {"Transports": (0.16, 0.38, 0.74), "Commerces": (0.18, 0.55, 0.33), "Écoles": (0.55, 0.3, 0.66),
                "Santé et loisirs": (0.85, 0.42, 0.13)}
CATEGORIES_POI = ("Transports", "Commerces", "Écoles", "Santé et loisirs")


def repere_bien(page, x, y, couleur):
    """Épingle du bien : la pointe est sur le point (x, y)."""
    page.polygone([(x - 6.2, y - 13), (x + 6.2, y - 13), (x, y)], (1, 1, 1))
    page.cercle(x, y - 17, 9.2, (1, 1, 1))
    page.polygone([(x - 5, y - 13.5), (x + 5, y - 13.5), (x, y - 1.5)], couleur)
    page.cercle(x, y - 17, 7.8, couleur)
    page.cercle(x, y - 17, 2.8, (1, 1, 1))


def pastille_numero(page, x, y, texte, couleur, r=7.2):
    page.cercle(x, y, r + 1.3, (1, 1, 1))
    page.cercle(x, y, r, couleur)
    centre(page, x, y + 2.6, texte, 7 if len(texte) < 2 else 6.2, "fort", (1, 1, 1))


def dessiner_plan(page, x, y, l, h, pl, marque, bien=None, points=()):
    """Le plan dans le cadre, le bien en épingle, les points numérotés : [(lat, lon, texte, couleur)]."""
    page.image_jpeg(pl["chemin"], x, y, l, h)
    poses = []
    for la, lo, texte, couleur in points:
        pos = ctx_position(pl, x, y, l, h, la, lo)
        if not pos:
            continue
        px, py, tour = pos[0], pos[1], 0
        # deux repères au même endroit (même immeuble) : on décale le suivant en couronne autour du point
        while any((px - qx) ** 2 + (py - qy) ** 2 < 15 ** 2 for qx, qy in poses) and tour < 12:
            angle = math.radians(tour * 60 - 30)
            rayon = 17 if tour < 6 else 33
            px, py = pos[0] + rayon * math.cos(angle), pos[1] + rayon * math.sin(angle)
            tour += 1
        if (px, py) != pos:
            page.ligne(pos[0], pos[1], px, py, couleur, 0.8)
        poses.append((px, py))
        pastille_numero(page, px, py, texte, couleur)
    if bien and bien[0] is not None:
        pos = ctx_position(pl, x, y, l, h, bien[0], bien[1])
        if pos:
            repere_bien(page, pos[0], pos[1], marque.couleur)
    lib = pl.get("source") or "Plan IGN"
    lw = mesure(lib, 6.5) + 8
    page.rect(x + l - lw, y + h - 12, lw, 12, remplissage=(1, 1, 1))
    ecrire(page, x + l - lw + 4, y + h - 3.5, lib, 6.5, "texte", GRIS)


def ctx_position(pl, x, y, l, h, lat, lon):
    s_, o, n, e = pl["emprise"]
    if lat is None or lon is None or not (s_ <= lat <= n and o <= lon <= e):
        return None
    return x + (lon - o) / (e - o) * l, y + (n - lat) / (n - s_) * h


def barres(page, x, y, largeur, titre, parts, marque, france=None, mise_en_avant=None, h=15):
    """Barres horizontales : libellé, barre, part en %. `france` : repère gris des parts nationales."""
    ecrire(page, x, y, titre, 10, "moyen", TEXTE)
    y += 14
    if not parts:
        return y
    col_lib, col_val = min(largeur * 0.42, max(mesure(lib, 8) for lib, _, _ in parts) + 12), 34
    lmax = largeur - col_lib - col_val
    pmax = max([p for _, p, _ in parts] + [p for _, p, _ in (france or [])] + [1])
    fr = {lib: p for lib, p, _ in (france or [])}
    for lib, part, _n in parts:
        a_droite(page, x + col_lib - 8, y + h / 2 + 3, une_ligne(lib, col_lib - 8, 8), 8, "texte", GRIS)
        lb = max(1.5, lmax * part / pmax)
        couleur = marque.couleur if lib == mise_en_avant else teinte(marque.couleur, 0.45)
        page.rect(x + col_lib, y + 3, lb, h - 6, remplissage=couleur)
        if lib in fr:
            xf = x + col_lib + lmax * fr[lib] / pmax
            page.ligne(xf, y + 1, xf, y + h - 1, TEXTE, 1.1)
        ecrire(page, x + col_lib + lb + 5, y + h / 2 + 3, f"{part}{NBSP}%", 8, "moyen" if lib == mise_en_avant else "texte",
               TEXTE)
        y += h
    return y + 4


def tranche_pieces(pieces):
    if not pieces:
        return None
    return "6 p. et +" if pieces >= 6 else f"{pieces} p."


def tranche_surface(surf):
    if not surf:
        return None
    for borne, lib in ((30, "< 30 m²"), (40, "30-39"), (60, "40-59"), (80, "60-79"), (100, "80-99"), (120, "100-119")):
        if surf < borne:
            return lib
    return "120 m² et +"


def degrade(couleur, n):
    """n teintes de la couleur de l'agent, de la plus foncée à la plus claire."""
    if n <= 1:
        return [couleur]
    return [teinte(couleur, 1 - 0.78 * i / (n - 1)) for i in range(n)]


def colonnes(page, x, y, largeur, hauteur, parts, marque, mise_en_avant=None):
    """Histogramme en colonnes : part au-dessus, libellé dessous ; la colonne du bien en couleur pleine."""
    if not parts:
        return y
    case = largeur / len(parts)
    lb = min(34, case * 0.62)
    pmax = max(p_ for _, p_, _ in parts) or 1
    base = y + hauteur
    for i, (lib, part, _n) in enumerate(parts):
        xc = x + i * case + case / 2
        h = max(1.5, (hauteur - 18) * part / pmax)
        fort = lib == mise_en_avant
        page.rect(xc - lb / 2, base - h, lb, h, remplissage=marque.couleur if fort else teinte(marque.couleur, 0.25))
        centre(page, xc, base - h - 5, f"{part}{NBSP}%", 8.5, "fort" if fort else "texte", TEXTE)
        centre(page, xc, base + 13, une_ligne(lib, case - 2, 7.5), 7.5, "fort" if fort else "texte",
               TEXTE if fort else GRIS)
    page.ligne(x, base, x + largeur, base, FILET_FONCE, 0.8)
    return base + 22


def barre_empilee(page, x, y, largeur, parts, marque, h=16):
    """Une seule barre découpée en parts (100 %), puis la légende sur deux colonnes ; renvoie le y du bas."""
    parts = [p_ for p_ in parts if p_[1] > 0]
    if not parts:
        return y
    total = sum(p_ for _, p_, _ in parts) or 1
    couleurs = degrade(marque.couleur, len(parts))
    xx = x
    for (lib, part, _n), c_ in zip(parts, couleurs):
        l_ = largeur * part / total
        page.rect(xx, y, l_, h, remplissage=c_)
        if l_ > 30:
            centre(page, xx + l_ / 2, y + h / 2 + 3, f"{part}{NBSP}%", 7.5, "fort",
                   (1, 1, 1) if sum(c_) < 1.9 else TEXTE)
        xx += l_
    y += h + 13
    col = largeur / 3
    for i, ((lib, part, _n), c_) in enumerate(zip(parts, couleurs)):
        cx, cy = x + (i % 3) * col, y + (i // 3) * 13
        page.rect(cx, cy - 7, 7, 7, remplissage=c_)
        ecrire(page, cx + 11, cy, une_ligne(f"{lib} {part}{NBSP}%", col - 14, 7.8), 7.8, "texte", GRIS)
    return y + ((len(parts) - 1) // 3 + 1) * 13


def histogramme(page, x, y, largeur, hauteur, valeurs, milieu, marque):
    """Combien de ventes par tranche de prix au m² ; trait pointillé au prix du milieu."""
    if not valeurs:
        return y
    etendue = max(valeurs) - min(valeurs)
    pas = 250 if etendue <= 2500 else (500 if etendue <= 6000 else 1000)
    lo = int(min(valeurs) // pas * pas)
    hi = int(max(valeurs) // pas * pas)
    tranches = list(range(lo, hi + pas, pas))
    comptes = [sum(1 for v in valeurs if t <= v < t + pas) for t in tranches]
    case = largeur / len(tranches)
    lb = case * 0.78
    cmax = max(comptes) or 1
    base = y + hauteur
    for i, (t, n) in enumerate(zip(tranches, comptes)):
        xc = x + i * case + case / 2
        h = (hauteur - 16) * n / cmax
        dedans = t <= milieu < t + pas
        if n:
            page.rect(xc - lb / 2, base - h, lb, h, remplissage=marque.couleur if dedans else teinte(marque.couleur, 0.3))
            centre(page, xc, base - h - 4, str(n), 7.5, "fort" if dedans else "texte", TEXTE)
    page.ligne(x, base, x + largeur, base, FILET_FONCE, 0.8)
    etiq = max(1, round(len(tranches) / 7))
    for i, t in enumerate(tranches):
        if i % etiq == 0:
            centre(page, x + i * case, base + 12, nombre(t) + NBSP + "€", 7, "texte", GRIS)
    return base + 26


DPE_COULEURS_PUCE = {"A": (0.0, 0.61, 0.43), "B": (0.32, 0.69, 0.33), "C": (0.47, 0.74, 0.46), "D": (0.96, 0.91, 0.06),
                     "E": (0.94, 0.71, 0.06), "F": (0.92, 0.51, 0.21), "G": (0.84, 0.13, 0.12)}


def faits_du_bien(analyse, infos):
    """[(libellé, valeur)] : type, surface, pièces, chambres, étage, DPE (seulement ce qui est connu)."""
    a, b = analyse.get("bien") or {}, infos.get("bien") or {}
    out = [("Type", (a.get("type") or "bien").capitalize())]
    if a.get("surface"):
        out.append(("Surface", surface(a["surface"])))
    if a.get("pieces"):
        out.append(("Pièces", str(a["pieces"])))
    if b.get("chambres") not in (None, ""):
        out.append(("Chambres", str(b["chambres"])))
    if b.get("etage") not in (None, ""):
        out.append(("Étage", str(b["etage"])))
    if b.get("dpe") not in (None, ""):
        out.append(("DPE", str(b["dpe"]).strip().upper()[:1]))
    return out


def taille_qui_tient(texte, largeur, taille_max, taille_min=9):
    t = taille_max
    while t > taille_min and mesure(texte, t, "fort") > largeur:  # sans le resserrement : la même mesure que une_ligne
        t -= 0.5
    return t


def valeur_fait(page, x, y, lib, val, taille, couleur, largeur=None):
    """Écrit la valeur d'un fait ; le DPE devient une pastille à sa couleur. La taille baisse si la place manque."""
    if largeur and not (lib == "DPE" and val in DPE_COULEURS_PUCE):
        taille = taille_qui_tient(val, largeur, taille)
        val = une_ligne(val, largeur, taille, "fort")
    if lib == "DPE" and val in DPE_COULEURS_PUCE:
        c_ = DPE_COULEURS_PUCE[val]
        page.rect(x, y - taille * 0.95, taille * 1.35, taille * 1.25, remplissage=c_)
        centre(page, x + taille * 0.675, y - taille * 0.05, val, taille * 0.8, "fort",
               (1, 1, 1) if val in "ABFG" else TEXTE)
    else:
        chiffre(page, x, y, val, taille, couleur)


# --------------------------------------------------------------------------- pages de l'avis de valeur

def page_bien(page, analyse, infos, marque, numero, ctx):
    bien_i, bien_a = infos.get("bien") or {}, analyse.get("bien") or {}
    y = entete(page, marque, numero, "Votre bien", "Votre bien")
    adresse = bien_i.get("adresse") or bien_a.get("adresse_trouvee") or ""
    y = paragraphe(page, M, y, adresse, L, 12.5, "moyen", TEXTE, 1.4) + 6

    # bandeau des caractéristiques
    faits = faits_du_bien(analyse, infos)
    page.rect(M, y, L, 62, remplissage=teinte(marque.couleur, 0.07))
    # chaque case prend la largeur de son contenu, la place qui reste est partagée ; tout reste à la même taille
    t = 15
    while True:
        besoins = [max(mesure(v, t, "fort") if l_ != "DPE" else t * 1.4, mesure(l_.upper(), 6.8, "fort", 0.9)) + 28
                   for l_, v in faits]
        if sum(besoins) <= L or t <= 10:
            break
        t -= 0.5
    surplus = max(0, L - sum(besoins)) / len(faits)
    x0 = M
    for i, ((lib, val), b_) in enumerate(zip(faits, besoins)):
        largeur_case = b_ + surplus
        if i:
            page.ligne(x0, y + 12, x0, y + 50, FILET_FONCE, 0.6)
        etiquette(page, x0 + 14, y + 22, lib, GRIS, 6.8)
        valeur_fait(page, x0 + 14, y + 46, lib, val, t, TEXTE, largeur_case - 22)
        x0 += largeur_case
    y += 62 + 12

    en_vente = infos.get("en_vente") or {}
    faits_vente = [f for f in (f"En vente depuis {en_vente['en_ligne_depuis']}" if en_vente.get("en_ligne_depuis") else None,
                               pluriel(en_vente["visites"], "visite") if en_vente.get("visites") is not None else None,
                               pluriel(en_vente["offres"], "offre") if en_vente.get("offres") is not None else None) if f]
    prix = en_vente.get("prix_affiche")
    if prix and bien_a.get("surface"):
        faits_vente.append(f"prix affiché {euros(prix)} ({euros_m2(round(prix / bien_a['surface'] / 10) * 10)})"
                           + (f", honoraires {en_vente['honoraires']}" if en_vente.get("honoraires") else ""))
    if faits_vente:
        y = paragraphe(page, M, y + 4, " · ".join(faits_vente), L, 10.5, "moyen", TEXTE, 1.45) + 8

    pl = (ctx or {}).get("plan_bien")
    if pl:
        dessiner_plan(page, M, y, L, 310, pl, marque, bien=(bien_a.get("lat"), bien_a.get("lon")))
        y += 310 + 20
    if bien_i.get("description_longue"):
        y = paragraphe(page, M, y, bien_i["description_longue"], L, 10.5, "texte", TEXTE, 1.55) + 14

    atouts, points = bien_i.get("atouts") or [], bien_i.get("points") or []
    if (atouts or points) and infos.get("document") != "vente":  # outil 2 : page « Ce qu'en disent les acheteurs »
        demi = (L - 16) / 2
        hauteur = 0
        for elements in (atouts, points):
            h_ = 44
            for e in elements:
                h_ += 15 * len(ps.couper(insecables(str(e)), demi - 46, 10, False, _police("texte"))) + 4
            hauteur = max(hauteur, h_ + 8)
        hauteur = min(hauteur, 780 - y)
        for j, (titre, elements, signe, couleur) in enumerate((
                ("Points forts", atouts, "+", (0.18, 0.55, 0.33)),
                ("Ce que regardent les acheteurs", points, "–", (0.85, 0.45, 0.15)))):
            x = M + j * (demi + 16)
            page.rect(x, y, demi, hauteur, remplissage=teinte(couleur, 0.08))
            page.cercle(x + 22, y + 22, 9, couleur)
            centre(page, x + 22, y + 26.5, signe, 13, "fort", (1, 1, 1))
            ecrire(page, x + 38, y + 26, titre, 11, "fort", TEXTE)
            yy = y + 50
            for e in elements:
                for k, l_ in enumerate(ps.couper(insecables(str(e)), demi - 46, 10, False, _police("texte"))):
                    if k == 0:
                        page.cercle(x + 22, yy - 3.5, 2, couleur)
                    ecrire(page, x + 32, yy, l_, 10)
                    yy += 15
                yy += 4


def page_quartier(page, analyse, marque, numero, ctx):
    bien_a = analyse.get("bien") or {}
    poi, pl = ctx["poi"], ctx.get("plan_quartier")
    y = entete(page, marque, numero, "Le quartier", "Autour de votre bien")
    points, numeros = [], {}
    n = 0
    cats = [c_ for c_ in CATEGORIES_POI if c_ in poi]
    for cat in cats:
        for p_ in poi.get(cat, []):
            n += 1
            numeros[id(p_)] = n
            points.append((p_["lat"], p_["lon"], str(n), COULEURS_POI[cat]))
    if pl:
        dessiner_plan(page, M, y, L, 270, pl, marque, bien=(bien_a.get("lat"), bien_a.get("lon")), points=points)
        y += 270 + 24
    col = (L - 24) / 2
    for i, cat in enumerate(cats):
        x, y0 = M + (i % 2) * (col + 24), y + (i // 2) * 120
        couleur = COULEURS_POI[cat]
        page.rect(x, y0 - 9, 3, 12, remplissage=couleur)
        ecrire(page, x + 9, y0 + 1, cat, 10.5, "fort", TEXTE)
        yy = y0 + 20
        elements = poi.get(cat, [])
        if not elements:
            ecrire(page, x, yy, "Aucun à moins de 800 m", 8.5, "texte", GRIS)
        for p_ in elements:
            pastille_numero(page, x + 7, yy - 3, str(numeros[id(p_)]), couleur, 6.2)
            dist = f"{nombre(p_['distance_m'])}{NBSP}m"
            a_droite(page, x + col, yy, dist, 8.5, "texte", GRIS)
            ecrire(page, x + 18, yy, une_ligne(p_["nom"], col - 24 - mesure(dist, 8.5), 8.5), 8.5, "texte", TEXTE)
            yy += 17
    ecrire(page, M, 786, "Distances à vol d'oiseau. Lieux : © les contributeurs d'OpenStreetMap. Plan : IGN.",
           7, "texte", GRIS)


def surface_en_mots(tranche):
    """« 60-79 » → « font entre 60 et 79 m² » ; « < 30 m² » → « font moins de 30 m² »."""
    if not tranche:
        return ""
    if tranche.startswith("<"):
        return f"font moins de {tranche[1:].strip()}"
    if "et +" in tranche:
        return f"font {tranche.replace(' et +', '')} ou plus"
    a, b = tranche.split("-")
    return f"font entre {a} et {b}{NBSP}m²"


def phrase_part(parts, categorie, type_pl, ville, quoi):
    """« 32 % des appartements de Villeurbanne ont 3 pièces, comme le vôtre : c'est la taille la plus courante. »"""
    d = {lib: p_ for lib, p_, _ in parts}
    if categorie not in d:
        return None
    plus = max(parts, key=lambda t: t[1])[0] == categorie
    return (f"{d[categorie]}{NBSP}% des {type_pl} de {ville} {quoi}, comme le vôtre"
            + (" : c'est le cas le plus courant." if plus else "."))


def page_logement(page, analyse, marque, numero, ctx):
    ins, ville = ctx["insee"], commune(analyse) or "la commune"
    bien_a = analyse.get("bien") or {}
    type_pl = "appartements" if ins["type"] == "appartement" else "maisons"
    y = entete(page, marque, numero, "Statistiques", f"Le logement à {ville}")
    cases = []
    if ins.get("habitants"):
        cases.append((nombre(ins["habitants"]), "habitants"))
    if ins.get("logements"):
        cases.append((nombre(ins["logements"]), "logements"))
    if ins.get("appartements") and ins.get("logements"):
        cases.append((f"{round(100 * ins['appartements'] / ins['logements'])}{NBSP}%", "sont des appartements"))
    if ins.get("hlm") and ins.get("residences_principales"):
        cases.append((f"{round(100 * ins['hlm'] / ins['residences_principales'])}{NBSP}%", "de logements HLM"))
    if cases:
        lc = (L - 8 * (len(cases) - 1)) / len(cases)
        for i, (v, lib) in enumerate(cases):
            xx = M + i * (lc + 8)
            page.rect(xx, y, lc, 66, remplissage=teinte(marque.couleur, 0.07))
            chiffre(page, xx + 14, y + 34, une_ligne(v, lc - 20, 21, "fort"), 21, marque.couleur)
            ecrire(page, xx + 14, y + 52, une_ligne(lib, lc - 20, 8.5), 8.5, "texte", GRIS)
        y += 66 + 34

    demi = (L - 36) / 2
    tp, ts = tranche_pieces(bien_a.get("pieces")), tranche_surface(bien_a.get("surface"))
    blocs = [(f"Les {type_pl} par nombre de pièces", ins.get("pieces"), tp,
              phrase_part(ins.get("pieces") or [], tp, type_pl, ville, f"ont {bien_a.get('pieces')} pièces")),
             (f"Les {type_pl} par surface", [(lib.replace(" m²", ""), p_, n_) for lib, p_, n_ in ins.get("surfaces") or []],
              (ts or "").replace(" m²", ""),
              phrase_part(ins.get("surfaces") or [], ts, type_pl, ville, surface_en_mots(ts)))]
    for j, (titre, parts, avant, phrase) in enumerate(blocs):
        x = M + j * (demi + 36)
        ecrire(page, x, y, titre, 10.5, "fort", TEXTE)
        yy = paragraphe(page, x, y + 17, phrase, demi, 9, "texte", GRIS, 1.45) if phrase else y + 17
        colonnes(page, x, max(yy, y + 46) + 6, demi, 140, parts, marque, avant)
    y += 46 + 6 + 140 + 22 + 30

    ep = ins.get("epoques") or []
    if ep:
        ecrire(page, M, y, f"Quand ont été construits les {type_pl}", 10.5, "fort", TEXTE)
        grand = max(ep, key=lambda t: t[1])
        y = paragraphe(page, M, y + 17, f"La période la plus représentée : {grand[0]} ({grand[1]}{NBSP}%).", L, 9,
                       "texte", GRIS, 1.45) + 4
        barre_empilee(page, M, y, L, ep, marque, 20)
    ecrire(page, M, 786, f"Source : Insee, recensement de la population {ins['annee']}, résidences principales.",
           7, "texte", GRIS)


COULEURS_DPE = {"A": (0.0, 0.61, 0.43), "B": (0.32, 0.69, 0.33), "C": (0.47, 0.74, 0.46), "D": (0.96, 0.91, 0.06),
                "E": (0.94, 0.71, 0.06), "F": (0.92, 0.51, 0.21), "G": (0.84, 0.13, 0.12)}
CALENDRIER_DPE = [("G", "Interdit à la location depuis le 1er janvier 2025"),
                  ("F", "Interdit à la location à partir du 1er janvier 2028"),
                  ("E", "Interdit à la location à partir du 1er janvier 2034")]


def page_dpe(page, analyse, infos, jour, marque, numero, ctx):
    dp, ville = ctx["dpe"], commune(analyse) or "la commune"
    bien_a, bien_i = analyse.get("bien") or {}, infos.get("bien") or {}
    classe_bien = str(bien_i.get("dpe") or "").strip().upper()[:1]
    classe_bien = classe_bien if classe_bien in COULEURS_DPE else None
    type_pl = "appartements" if dp["type"] == "appartement" else "maisons"
    y = entete(page, marque, numero, "Énergie", f"Le DPE à {ville}")
    y = paragraphe(page, M, y, f"Étiquettes des {nombre(dp['total'])} diagnostics de performance énergétique "
                   f"d'{type_pl} réalisés à {ville} depuis juillet 2021.", L, 10.5, "texte", GRIS, 1.55) + 10
    y = chiffre_cle(page, y, marque, f"{dp['part_f_g']}{NBSP}%", f"des {type_pl} diagnostiqués sont classés F ou G") + 26
    fr = {}  # la moyenne de la France n'est plus montrée (décision de Maxime : elle encombre sans rien apprendre)
    pmax = max([p_ for _, p_, _ in dp["classes"]] + list(fr.values()) + [1])
    lmax, h = L - 150, 26
    for k, part, _n in dp["classes"]:
        couleur = COULEURS_DPE[k]
        page.rect(M, y, 26, h - 4, remplissage=couleur)
        centre(page, M + 13, y + (h - 4) / 2 + 4.5, k, 12.5, "fort", (1, 1, 1) if k in "ABFG" else TEXTE)
        lb = max(2, lmax * part / pmax)
        page.rect(M + 34, y + 3, lb, h - 10, remplissage=teinte(couleur, 0.55) if classe_bien and k != classe_bien else couleur)
        fin_barre = M + 34 + lb
        if k in fr:
            xf = M + 34 + lmax * fr[k] / pmax
            page.ligne(xf, y + 1, xf, y + h - 5, TEXTE, 1.1)
            if xf > fin_barre - 2:
                fin_barre = xf  # le chiffre après le trait de la France, pour ne pas le chevaucher
        ecrire(page, fin_barre + 6, y + (h - 4) / 2 + 3.5, f"{part}{NBSP}%", 9.5, "fort" if k == classe_bien else "texte")
        if k == classe_bien:
            lib = "Votre bien"
            lw = mesure(lib, 8.5, "fort") + 14
            page.rect(D - lw, y + 2, lw, h - 8, remplissage=TEXTE)
            ecrire(page, D - lw + 7, y + (h - 4) / 2 + 3.2, lib, 8.5, "fort", (1, 1, 1))
        y += h
    y += 22
    code = bien_a.get("code_commune") or ""
    if not code.startswith("97"):
        page.ligne(M, y, D, y, FILET, 0.8)
        etiquette(page, M, y + 24, "Le calendrier pour les logements mis en location", marque.couleur)
        y += 40
        col = (L - 24) / 3
        for i, (k, texte) in enumerate(CALENDRIER_DPE):
            x = M + i * (col + 12)
            page.rect(x, y, col, 70, remplissage=teinte(COULEURS_DPE[k], 0.12))
            page.rect(x, y, 26, 26, remplissage=COULEURS_DPE[k])
            centre(page, x + 13, y + 17.5, k, 12.5, "fort", (1, 1, 1))
            paragraphe(page, x + 34, y + 16, texte, col - 42, 9, "moyen", TEXTE, 1.4)
        y += 86
        y = paragraphe(page, M, y, "En métropole, calendrier de la loi Climat et résilience en vigueur au "
                       f"{date_longue(jour)}. Un acheteur qui veut louer en tient compte.", L, 8.5, "texte", GRIS, 1.5) + 4
    y = paragraphe(page, M, y, "Depuis le 1er janvier 2026, le calcul du DPE est plus favorable au chauffage électrique : "
                   "un logement chauffé à l'électricité peut gagner une classe par rapport à un diagnostic plus ancien.",
                   L, 8.5, "texte", GRIS, 1.5)
    ecrire(page, M, 786, "Source : ADEME, DPE des logements existants (diagnostics réalisés depuis juillet 2021).",
           7, "texte", GRIS)



def page_acquereurs(page, analyse, marque, numero, ctx):
    ins, ville = ctx["insee"], commune(analyse) or "la commune"
    type_pl = "appartements" if ins["type"] == "appartement" else "maisons"
    y = entete(page, marque, numero, "Acquéreurs", f"Qui vit dans les {type_pl} à {ville}")

    if ins.get("revenu_median"):
        page.rect(M, y, L, 64, remplissage=teinte(marque.couleur, 0.07))
        v = euros(ins["revenu_median"])
        chiffre(page, M + 18, y + 40, v, 24, marque.couleur)
        x = M + 18 + mesure_chiffre(v, 24) + 16
        paragraphe(page, x, y + 27, f"niveau de vie médian à {ville}, par an et par personne : la moitié des habitants "
                   "vit avec plus, l'autre moitié avec moins.", D - x - 14, 9, "texte", GRIS, 1.45)
        y += 64 + 26

    def part(parts, *libs):
        return sum(p_ for lib, p_, _ in parts if lib in libs)

    blocs = []
    ages, tailles, csp, statuts = (ins.get(k) or [] for k in ("ages", "tailles", "csp", "statuts"))
    if ages:
        g = max(ages, key=lambda t: t[1])
        tranche = g[0].replace(" ans", "")
        age = (f"ont {tranche.replace(' et +', '')} ans ou plus" if "et +" in tranche
               else "ont entre {} et {} ans".format(*tranche.split("-")))
        blocs.append((f"{g[1]}{NBSP}%", f"{age} : la tranche d'âge la plus représentée",
                      "Âge de la personne de référence", ages))
    if tailles:
        seuls = part(tailles, "1 personne")
        texte = ("vivent seuls : un logement sur deux" if 45 <= seuls <= 55 else "vivent seuls")
        blocs.append((f"{seuls}{NBSP}%", texte, "Taille du ménage", tailles))
    if csp:
        g = max(csp, key=lambda t: t[1])
        blocs.append((f"{g[1]}{NBSP}%", f"sont {g[0].lower()} : la catégorie la plus représentée",
                      "Catégorie socioprofessionnelle", csp))
    if statuts:
        prop = part(statuts, "Propriétaires")
        blocs.append((f"{prop}{NBSP}%", f"sont propriétaires, {100 - prop}{NBSP}% sont locataires ou logés gratuitement",
                      "Statut d'occupation", statuts))
    for valeur, phrase, titre, parts in blocs:
        etiquette(page, M, y, titre, marque.couleur, 7)
        chiffre(page, M, y + 30, valeur, 22, TEXTE)
        paragraphe(page, M + mesure_chiffre(valeur, 22) + 12, y + 26, phrase, L - mesure_chiffre(valeur, 22) - 12, 10,
                   "texte", TEXTE, 1.4)
        y = barre_empilee(page, M, y + 42, L, parts, marque, 14) + 20
    src = f"Source : Insee, recensement de la population {ins['annee']} (ménages occupant un {type_pl[:-1]} en résidence principale)"
    if ins.get("revenu_median"):
        src += f" ; Insee-DGFiP-Cnaf-Cnav-CCMSA, Filosofi {ins.get('annee_revenus') or ''}".rstrip()
    paragraphe(page, M, 778, src + ".", L, 7, "texte", GRIS, 1.4)


def page_estimation(page, analyse, infos, marque, numero):
    est, bien_a = infos.get("estimation") or {}, analyse.get("bien") or {}
    e = analyse.get("estimation") or {}
    basse = lire_montant(est["basse"]) if est.get("basse") else e.get("fourchette_basse")
    haute = lire_montant(est["haute"]) if est.get("haute") else e.get("fourchette_haute")
    y = entete(page, marque, numero, "Votre estimation", "Fourchette")
    surf = bien_a.get("surface")
    y += 40
    for i, (lib, v) in enumerate((("Estimation basse", basse), ("Estimation haute", haute))):
        xc = M + L / 4 + i * L / 2
        centre(page, xc, y, lib.upper(), 8.5, "moyen", GRIS)
        chiffre_centre(page, xc, y + 38, euros(v), 30, marque.couleur)
        if surf:
            centre(page, xc, y + 58, f"soit {euros_m2(round(v / surf / 10) * 10)}", 11, "moyen", TEXTE)
    yl = y + 82
    page.ligne(M, yl, D, yl, FILET_FONCE, 0.8)
    page.ligne(M + L / 4, yl, M + 3 * L / 4, yl, marque.couleur, 2.4)
    for xc in (M + L / 4, M + 3 * L / 4):
        page.cercle(xc, yl, 6, marque.couleur)
    y = yl + 50
    etiquette(page, M, y, "Sur quoi elle repose", marque.couleur)
    y += 20
    q, ref = quartier(analyse), analyse.get("reference_commune") or {}
    faits = []
    if q:
        faits.append(f"{q['nombre']} ventes de {type_au_pluriel(analyse)} comparables à moins de "
                     f"{nombre(q['rayon_m'])}{NBSP}m, {periode_exacte(q)} : {euros_m2(q['prix_m2_median'])} au milieu.")
    if ref.get("prix_m2_median"):
        faits.append(f"Dans toute la commune, sur les 12 derniers mois connus : {euros_m2(ref['prix_m2_median'])} au milieu "
                     f"({nombre(ref['ventes'])} ventes).")
    faits += [f"Point fort : {a}" for a in (infos.get("bien") or {}).get("atouts") or []]
    faits += [f"À prendre en compte : {p_}" for p_ in (infos.get("bien") or {}).get("points") or []]
    y = liste(page, M, y - 18, "", faits, L, marque)
    paragraphe(page, M, 760, "Cet avis de valeur ne constitue pas une expertise immobilière. Il repose sur les ventes "
               "signées publiées par l'État et sur les informations connues à ce jour ; il est donné sous réserve des "
               "diagnostics (surface Carrez, DPE).", L, 7.5, "texte", GRIS, 1.5)


def page_contact(page, analyse, infos, marque):
    agent = infos["agent"]
    blanc = (1, 1, 1)
    page.rect(0, 0, A4_L, 430, remplissage=marque.couleur)
    cy = 205
    if marque.photo:
        page.cercle(A4_L / 2, cy, 62, blanc)
        page.image_ronde(marque.photo[0], A4_L / 2, cy, 58)
    else:
        page.cercle(A4_L / 2, cy, 58, blanc)
        centre(page, A4_L / 2, cy + 13, marque.initiales, 36, "fort", marque.couleur)
    centre(page, A4_L / 2, cy + 108, une_ligne(agent["nom"], L, 24, "titre"), 24, "titre", blanc)
    centre(page, A4_L / 2, cy + 130, une_ligne(f"{agent.get('titre') or 'Conseiller immobilier'} · {agent['agence']}",
                                              L, 10.5), 10.5, "texte", teinte(marque.couleur, 0.3))

    y = 486
    centre(page, A4_L / 2, y, "Votre interlocuteur pour la suite", 8, "fort", marque.couleur)
    y += 34
    lignes = [(lib, v) for lib, v in (("Téléphone", agent["telephone"]), ("E-mail", agent.get("email")),
                                      ("Agence", agent.get("adresse_agence") or agent["agence"]),
                                      ("Site", agent.get("site"))) if v]
    col = (L - 20) / 2
    for i, (lib, v) in enumerate(lignes):
        x, yy = M + (i % 2) * (col + 20), y + (i // 2) * 62
        page.rect(x, yy, col, 50, remplissage=teinte(marque.couleur, 0.07))
        etiquette(page, x + 14, yy + 18, lib, GRIS, 6.8)
        ecrire(page, x + 14, yy + 37, une_ligne(v, col - 24, 11.5, "moyen"), 11.5, "moyen", TEXTE)
    y += ((len(lignes) - 1) // 2 + 1) * 62 + 30
    quoi = "ce point sur la vente" if infos.get("document") == "vente" else "cet avis de valeur"
    paragraphe(page, M + 40, y, f"Une question sur {quoi}, une vente qui vous intrigue, un projet à affiner : "
               "appelez-moi, je prends le temps de vous répondre.", L - 80, 10.5, "texte", GRIS, 1.6)
    if marque.logo:
        _, (pw, ph) = marque.logo
        h_ = 34
        w_ = min(150, h_ * pw / ph)
        h_ = w_ * ph / pw
        page.image_jpeg(marque.logo[0], A4_L / 2 - w_ / 2, 760 - h_, w_, h_)


# --------------------------------------------------------------------------- pages du « Point sur la vente » (outil 2)

def mensualite(capital, taux_pct, annees):
    """Mensualité d'un prêt à taux fixe, hors assurance."""
    n, t = annees * 12, taux_pct / 100 / 12
    return capital / n if t == 0 else capital * t / (1 - (1 + t) ** -n)


def prix_m2_du_bien(analyse, infos):
    """Le prix du bien au m², sur la même base que les ventes signées (hors honoraires de l'acquéreur)."""
    b = analyse.get("bien") or {}
    prix = b.get("prix_compare") or (infos.get("en_vente") or {}).get("prix_affiche")
    return round(prix / b["surface"] / 10) * 10 if prix and b.get("surface") else None


def page_face_au_marche(page, analyse, infos, marque, numero):
    q = quartier(analyse)
    c = q or analyse["comparables"]
    cc = analyse.get("concurrence")
    bien = analyse.get("bien") or {}
    y = entete(page, marque, numero, "Face au marché", "Votre prix face au marché")
    y = paragraphe(page, M, y, "Les acheteurs comparent votre bien à ce qui s'est vendu autour et à ce qui est en "
                   "vente en ce moment. Voici où se place votre prix.", L, 10.5, "texte", GRIS, 1.55) + 8
    pm2 = prix_m2_du_bien(analyse, infos)
    cases = [(euros_m2(pm2), "votre prix")] if pm2 else []
    cases.append((euros_m2(c["prix_m2_median"]), "prix du milieu des ventes signées"))
    if cc:
        cases.append((euros_m2(cc["prix_m2_median"]), "prix du milieu des biens en vente"))
    page.ligne(M, y, D, y, FILET, 0.8)
    l = L / len(cases)
    for i, (valeur, legende) in enumerate(cases):
        x = M + i * l + (0 if i == 0 else 16)
        if i:
            page.ligne(M + i * l, y + 12, M + i * l, y + 58, FILET, 0.8)
        chiffre(page, x, y + 38, valeur, 24, marque.couleur if i == 0 else TEXTE)
        ecrire(page, x, y + 54, une_ligne(legende, l - 20, 8.5), 8.5, "texte", GRIS)
    page.ligne(M, y + 68, D, y + 68, FILET, 0.8)
    y += 80
    valeurs = list(c.get("prix_m2_tous") or [])
    if valeurs:
        y = nuage(page, y + 8, marque, valeurs, c["prix_m2_median"], pm2) + 10

    faits = []
    if pm2 and valeurs:
        moins = sum(1 for v in valeurs if v < pm2)
        faits.append(f"{moins} des {len(valeurs)} ventes signées comparables se sont faites à un prix au m² plus bas "
                     "que le vôtre.")
        ecart = (pm2 - c["prix_m2_median"]) / c["prix_m2_median"] * 100
        if abs(ecart) >= 1:
            faits.append(f"Votre prix est {pourcent_sans_signe(round(ecart))} {'au-dessus' if ecart > 0 else 'en dessous'} "
                         "du prix du milieu des ventes signées.")
    if cc:
        t = f"{pluriel(cc['nombre'], 'bien')} comparable{'s' if cc['nombre'] > 1 else ''} en vente en ce moment"
        if cc.get("avec_baisse"):
            t += f" : {cc['avec_baisse']} {'ont' if cc['avec_baisse'] > 1 else 'a'} déjà baissé leur prix"
        if cc.get("part_annonces_moins_cheres_que_le_bien_pct") is not None:
            n_moins = round(cc["part_annonces_moins_cheres_que_le_bien_pct"] / 100 * cc["nombre"])
            t += f"{',' if cc.get('avec_baisse') else ' :'} {n_moins} {'sont moins chers' if n_moins > 1 else 'est moins cher'} au m² que le vôtre"
        faits.append(t + ".")
        if infos.get("concurrence_elargie"):
            faits.append(infos["concurrence_elargie"].strip().rstrip(".") + ".")
    ev = infos.get("en_vente") or {}
    morceaux = [m for m in (f"en vente depuis {ev['en_ligne_depuis']}" if ev.get("en_ligne_depuis") else None,
                            pluriel(ev["visites"], "visite") if ev.get("visites") is not None else None,
                            pluriel(ev["offres"], "offre") if ev.get("offres") is not None else None) if m]
    if morceaux:
        faits.append("Votre bien : " + ", ".join(morceaux) + ".")
    if faits:
        page.ligne(M, y, D, y, FILET, 0.8)
        y = liste(page, M, y + 24, "Ce que disent les chiffres", faits, L, marque)
    if bien.get("prix_compare") and bien.get("prix_affiche") and bien["prix_compare"] != bien["prix_affiche"]:
        paragraphe(page, M, y + 4, "Votre prix est compté hors honoraires à la charge de l'acquéreur, comme les "
                   "ventes signées.", L, 7.5, "texte", GRIS, 1.5)


def page_retours(page, infos, marque, numero):
    bien_i, ev = infos.get("bien") or {}, infos.get("en_vente") or {}
    y = entete(page, marque, numero, "Ce qu'en disent les acheteurs", "Ce qui plaît, ce qui freine")
    y = paragraphe(page, M, y, "Ce que les visites et l'annonce nous apprennent sur votre bien, vu par les acheteurs.",
                   L, 10.5, "texte", GRIS, 1.55) + 10
    demi = (L - 16) / 2
    blocs = (("Ce qui plaît", bien_i.get("atouts") or [], "+", (0.18, 0.55, 0.33)),
             ("Ce qui freine", bien_i.get("points") or [], "–", (0.85, 0.45, 0.15)))
    hauteur = 0
    for _, elements, _, _ in blocs:
        h_ = 52
        for e in elements:
            h_ += 16 * len(ps.couper(insecables(str(e)), demi - 46, 10.5, False, _police("texte"))) + 6
        hauteur = max(hauteur, h_ + 8)
    hauteur = min(hauteur, 420)
    for j, (titre, elements, signe, couleur) in enumerate(blocs):
        x = M + j * (demi + 16)
        page.rect(x, y, demi, hauteur, remplissage=teinte(couleur, 0.08))
        page.cercle(x + 22, y + 24, 10, couleur)
        centre(page, x + 22, y + 29, signe, 14, "fort", (1, 1, 1))
        ecrire(page, x + 40, y + 29, titre, 12.5, "fort", TEXTE)
        yy = y + 56
        for e in elements:
            for k, l_ in enumerate(ps.couper(insecables(str(e)), demi - 46, 10.5, False, _police("texte"))):
                if yy > y + hauteur - 10:
                    break
                if k == 0:
                    page.cercle(x + 22, yy - 3.6, 2.2, couleur)
                ecrire(page, x + 32, yy, l_, 10.5)
                yy += 16
            yy += 6
    y += hauteur + 30
    retours = ev.get("retours") or []
    if retours:
        page.ligne(M, y, D, y, FILET, 0.8)
        etiquette(page, M, y + 24, "Ce qu'ont dit les visiteurs", marque.couleur)
        y += 46
        for r_ in retours:
            if y > 760:
                break
            page.rect(M, y - 12, 2.5, 18, remplissage=marque.couleur)
            y = paragraphe(page, M + 14, y, f"« {str(r_).strip().strip('«»“” ')} »", L - 14, 11, "titre", TEXTE, 1.45) + 8


MOIS_CREDIT = 25  # durée de crédit retenue (années) pour les exemples
EMPRUNT_EXEMPLE = 200000  # avis de valeur sans fourchette : un exemple qui ne dit rien du prix du bien


def base_du_credit(analyse, infos):
    """(titre, montant emprunté, phrase) : sur le prix affiché, le milieu de la fourchette imprimée, ou un exemple."""
    prix = (infos.get("en_vente") or {}).get("prix_affiche")
    if prix:
        return "Pour acheter votre bien au prix affiché", prix * 0.9, f"90 % du prix affiché ({euros(prix)})"
    est, e = infos.get("estimation") or {}, analyse.get("estimation") or {}
    if est.get("afficher"):
        basse = lire_montant(est["basse"]) if est.get("basse") else e.get("fourchette_basse")
        haute = lire_montant(est["haute"]) if est.get("haute") else e.get("fourchette_haute")
        if basse and haute:
            milieu = round((basse + haute) / 2 / 1000) * 1000
            return ("Pour acheter votre bien au milieu de l'estimation", milieu * 0.9,
                    f"90 % du milieu de l'estimation ({euros(milieu)})")
    return f"Pour {euros(EMPRUNT_EXEMPLE)} empruntés", EMPRUNT_EXEMPLE, euros(EMPRUNT_EXEMPLE)


def page_credit(page, analyse, infos, marque, numero, taux):
    serie = taux["serie"]
    (p_fin, t_fin), (p_deb, t_deb) = serie[-1], serie[0]
    mois = lambda p: f"{MOIS[int(p[5:7]) - 1]} {p[:4]}"
    taux_txt = lambda v: f"{v:.2f}".replace(".", ",") + NBSP + "%"
    y = entete(page, marque, numero, "Le crédit des acheteurs", "Ce que paient vos acheteurs")
    sens = "monté" if t_fin > t_deb + 0.04 else ("baissé" if t_fin < t_deb - 0.04 else "peu bougé")
    intro = (f"La plupart des acheteurs empruntent. En un an, le taux moyen des crédits immobiliers a {sens} : "
             f"{taux_txt(t_fin)} en {mois(p_fin)}, contre {taux_txt(t_deb)} en {mois(p_deb)}.")
    y = paragraphe(page, M, y, intro, L, 10.5, "texte", GRIS, 1.55) + 8
    y = chiffre_cle(page, y, marque, taux_txt(t_fin), f"taux moyen des nouveaux crédits immobiliers en France, "
                    f"{mois(p_fin)}, hors assurance", f"Il y a un an : {taux_txt(t_deb)}")
    # les barres mois par mois
    y += 34
    haut, base = 120, y + 120
    vmin = min(v for _, v in serie) - 0.3
    vmax = max(v for _, v in serie)
    case = L / len(serie)
    lb = min(26, case * 0.6)
    for i, (p, v) in enumerate(serie):
        xc = M + i * case + case / 2
        h = 18 + (haut - 18) * (v - vmin) / max(vmax - vmin, 0.01)
        page.rect(xc - lb / 2, base - h, lb, h,
                  remplissage=marque.couleur if i == len(serie) - 1 else teinte(marque.couleur, 0.28))
        if i in (0, len(serie) - 1) or i % 3 == 0:
            centre(page, xc, base - h - 6, f"{v:.2f}".replace(".", ","), 7.5, "fort")
            centre(page, xc, base + 14, f"{MOIS_COURTS[int(p[5:7]) - 1]} {p[2:4]}", 7.5, "texte", GRIS)
    page.ligne(M, base, D, base, FILET_FONCE, 0.8)
    y = base + 40

    titre_calcul, emprunt, base = base_du_credit(analyse, infos)
    if emprunt:
        prix = emprunt
        m_fin, m_deb = mensualite(emprunt, t_fin, MOIS_CREDIT), mensualite(emprunt, t_deb, MOIS_CREDIT)
        revenus = m_fin / 0.35
        page.ligne(M, y, D, y, FILET, 0.8)
        etiquette(page, M, y + 24, titre_calcul, marque.couleur)
        y += 44
        cases = [(euros(round(m_fin / 10) * 10), f"par mois aujourd'hui, sur {MOIS_CREDIT} ans"),
                 (euros(round(revenus / 100) * 100), "de revenus par mois au moins pour le foyer")]
        if abs(m_fin - m_deb) >= 10:
            diff = round(abs(m_fin - m_deb) / 5) * 5
            cases.insert(1, (("+" if m_fin > m_deb else "−") + euros(diff), f"par mois par rapport à {mois(p_deb)}"))
        l = L / len(cases)
        for i, (valeur, legende) in enumerate(cases):
            x = M + i * l + (0 if i == 0 else 16)
            if i:
                page.ligne(M + i * l, y + 2, M + i * l, y + 46, FILET, 0.8)
            chiffre(page, x, y + 26, valeur, 21, marque.couleur if i == 0 else TEXTE)
            paragraphe(page, x, y + 44, legende, l - 22, 8.5, "texte", GRIS, 1.4)
        y += 72
        y = paragraphe(page, M, y, f"Calcul pour un acheteur qui emprunte {base}, "
                       f"sur {MOIS_CREDIT} ans, au taux moyen de {mois(p_fin)}, hors assurance et frais de notaire. Les "
                       "banques demandent que le crédit ne dépasse pas 35 % des revenus.", L, 8.5, "texte", GRIS, 1.5)
    paragraphe(page, M, max(y + 10, 760), f"Source : {taux['source']}, taux mensuels des nouveaux crédits à "
               "l'habitat aux particuliers.", L, 7.5, "texte", GRIS, 1.5)



def charger_contexte(analyse, infos):
    """Plans, points d'intérêt et chiffres de l'INSEE (internet) ; ce qui ne répond pas est laissé de côté."""
    import contexte as ctxm
    bien = analyse.get("bien") or {}
    lat, lon = bien.get("lat"), bien.get("lon")
    ctx = {}
    if lat is not None and lon is not None:
        ctx["plan_couverture"] = ctxm.plan(lat, lon, 1100, 1100 * 390 / (A4_L / 2), 900)
        ctx["plan_bien"] = ctxm.plan(lat, lon, 650, 650 * 310 / L, 1500)
        ctx["poi"] = ctxm.points_interet(lat, lon)
        if ctx["poi"]:
            pts = [p_ for l_ in ctx["poi"].values() for p_ in l_]
            dx = max([abs(ctxm.c.distance_m(lat, lon, lat, p_["lon"])) for p_ in pts] + [300])
            dy = max([abs(ctxm.c.distance_m(lat, lon, p_["lat"], lon)) for p_ in pts] + [300])
            larg = max(2 * dx, 2 * dy * L / 300) * 1.18
            ctx["plan_quartier"] = ctxm.plan(lat, lon, larg, larg * 300 / L, 1500)
        q = quartier(analyse)
        ventes = sorted((v for v in (q["ventes"] if q else []) if not v.get("remarque")),
                        key=lambda v: (v["distance_m"], v["date"]))[:RESUME]
        pts = [v for v in ventes if v.get("lat") is not None]
        if pts:
            dx = max(abs(ctxm.c.distance_m(lat, lon, lat, v["lon"])) for v in pts)
            dy = max(abs(ctxm.c.distance_m(lat, lon, v["lat"], lon)) for v in pts)
            larg = max(2 * dx, 2 * dy * L / 205, 500) * 1.2
            ctx["plan_ventes"] = ctxm.plan(lat, lon, larg, larg * 205 / L, 1500)
    try:  # les taux des crédits immobiliers, pour la page « Le crédit des acheteurs »
        ctx["taux"] = ctxm.taux_credit()
    except Exception:  # la BCE ne répond pas comme prévu : pas de page crédit
        ctx["taux"] = None
    if bien.get("code_commune"):
        try:
            ctx["insee"] = ctxm.insee(bien["code_commune"], bien.get("type") or "appartement")
        except Exception:  # une réponse inattendue de l'INSEE ne doit jamais bloquer le dossier
            ctx["insee"] = None
        try:
            ctx["dpe"] = ctxm.dpe(bien["code_commune"], bien.get("type") or "appartement")
        except Exception:
            ctx["dpe"] = None
    return ctx


def composer(analyse, infos, ctx=None):
    """Le dossier en mémoire : (Pdf, avertissements). La photo du bien n'est jamais utilisée.

    `ctx` (plans, points d'intérêt, INSEE) vient de charger_contexte() ; sans lui, les pages qui en dépendent
    sont laissées de côté.
    """
    ctx = ctx or {}
    avertissements = []
    jour = infos.get("date") or date.today().isoformat()
    marque = Marque(infos["agent"], avertissements)
    marque.vendeur = infos.get("vendeur")
    marque.document = titre_document(infos)
    pdf = ps.Pdf()
    page_couverture(pdf.nouvelle_page(), analyse, infos, jour, marque, ctx)
    choix = infos.get("ventes_du_dossier") or infos.get("ventes_a_montrer")
    lignes = lignes_resume(analyse, choix, avertissements)
    numero = 0

    def suivant():
        nonlocal numero
        numero += 1
        return numero

    page_bien(pdf.nouvelle_page(), analyse, infos, marque, suivant(), ctx)
    vente = infos.get("document") == "vente"
    if vente:
        page_face_au_marche(pdf.nouvelle_page(), analyse, infos, marque, suivant())
        page_ventes(pdf.nouvelle_page(), analyse, infos, lignes, marque, suivant(), ctx)
        if analyse.get("concurrence"):
            page_concurrence(pdf.nouvelle_page(), analyse, infos, jour, marque, suivant())
        page_marche(pdf.nouvelle_page(), analyse, infos, marque, suivant(), ctx)
        if ctx.get("taux"):
            page_credit(pdf.nouvelle_page(), analyse, infos, marque, suivant(), ctx["taux"])
        bien_i, ev = infos.get("bien") or {}, infos.get("en_vente") or {}
        if bien_i.get("atouts") or bien_i.get("points") or ev.get("retours"):
            page_retours(pdf.nouvelle_page(), infos, marque, suivant())
    if ctx.get("poi"):
        page_quartier(pdf.nouvelle_page(), analyse, marque, suivant(), ctx)
    ins = ctx.get("insee")
    if ins and ins.get("pieces"):
        page_logement(pdf.nouvelle_page(), analyse, marque, suivant(), ctx)
    if ctx.get("dpe"):
        page_dpe(pdf.nouvelle_page(), analyse, infos, jour, marque, suivant(), ctx)
    if ins and ins.get("pieces"):
        page_acquereurs(pdf.nouvelle_page(), analyse, marque, suivant(), ctx)
    if not vente:
        page_marche(pdf.nouvelle_page(), analyse, infos, marque, suivant(), ctx)
        page_ventes(pdf.nouvelle_page(), analyse, infos, lignes, marque, suivant(), ctx)
        if analyse.get("concurrence"):
            page_concurrence(pdf.nouvelle_page(), analyse, infos, jour, marque, suivant())
        if ctx.get("taux"):
            page_credit(pdf.nouvelle_page(), analyse, infos, marque, suivant(), ctx["taux"])
    if (infos.get("estimation") or {}).get("afficher"):
        page_estimation(pdf.nouvelle_page(), analyse, infos, marque, suivant())
    if quartier(analyse):
        pages_liste(pdf, analyse, marque, suivant())
    page_contact(pdf.nouvelle_page(), analyse, infos, marque)
    pieds_de_page(pdf, marque)
    return pdf, avertissements


def fabriquer_dossier(analyse, infos, sortie, ctx=None):
    pdf, avertissements = composer(analyse, infos, ctx)
    pdf.enregistrer(sortie)
    return avertissements


def main(argv=None):
    p = argparse.ArgumentParser(description="Fabrique le dossier PDF à remettre au vendeur.")
    p.add_argument("--analyse", required=True, help="fichier JSON écrit par comparables.py --json")
    p.add_argument("--infos", required=True, help="fichier JSON : coordonnées de l'agent, bien, en_vente")
    p.add_argument("--sortie", required=True, help="chemin du PDF à écrire")
    p.add_argument("--liste", help="écrit aussi toutes les ventes du quartier dans ce fichier CSV (pour Excel)")
    p.add_argument("--sans-internet", action="store_true",
                   help="ne va chercher ni plans, ni points d'intérêt, ni chiffres de l'INSEE")
    args = p.parse_args(argv)
    try:
        with open(args.analyse, encoding="utf-8") as fh:
            analyse = json.load(fh)
        with open(args.infos, encoding="utf-8") as fh:
            infos = json.load(fh)
    except (OSError, ValueError) as e:
        print(f"Fichier illisible : {e}", file=sys.stderr)
        return 1
    manques = verifier_infos(infos)
    if manques:
        print("\n".join(manques), file=sys.stderr)
        return 1
    if not (analyse.get("comparables") or {}).get("nombre"):
        print("Aucune vente comparable : pas de dossier à fabriquer.", file=sys.stderr)
        return 2
    ctx = {} if args.sans_internet else charger_contexte(analyse, infos)
    pdf, avertissements = composer(analyse, infos, ctx)
    for cle, quoi in (("plan_bien", "les plans"), ("poi", "les points d'intérêt"), ("insee", "les chiffres de l'INSEE"),
                      ("dpe", "les DPE de l'ADEME"),
                      ("taux", "les taux des crédits immobiliers")):
        if not args.sans_internet and (analyse.get("bien") or {}).get("lat") is not None and not ctx.get(cle):
            avertissements.append(f"Pas de réponse pour {quoi} : pages correspondantes laissées de côté.")
    pdf.enregistrer(args.sortie)
    print(f"Dossier enregistré : {args.sortie} ({len(pdf.pages)} pages)")
    if args.liste:
        if quartier(analyse):
            print(f"Liste des ventes du quartier : {args.liste} ({ecrire_liste_csv(analyse, args.liste)} ventes)")
        else:
            print("Pas de liste des ventes du quartier : position du bien inconnue ou ventes fournies par l'agent.")
    for a in avertissements:
        print(f"Attention : {a}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
