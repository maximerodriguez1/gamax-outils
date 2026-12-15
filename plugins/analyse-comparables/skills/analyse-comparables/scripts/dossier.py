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


def lignes_liste(analyse):
    """La liste complète du quartier : les 60 ventes les plus récentes."""
    q = quartier(analyse)
    return [formater_vente(v) for v in q["ventes"][:LISTE_MAX]] if q else []


def ecrire_liste_csv(analyse, chemin):
    """Toutes les ventes du quartier dans un fichier à ouvrir avec Excel (séparateur « ; »). Renvoie le nombre."""
    q = quartier(analyse)
    ventes = q["ventes"] if q else []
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


def entete(page, marque, numero, rubrique, titre):
    etiquette(page, M, 78, f"{numero:02d} · {rubrique}", marque.couleur)
    return paragraphe(page, M, 116, titre, L, 33, "titre", TEXTE, 1.05) + 8


def chiffre_cle(page, y, marque, valeur, legende, complement=None):
    """Le grand chiffre entre deux filets, avec sa légende à droite."""
    page.ligne(M, y, D, y, FILET, 0.8)
    ecrire(page, M, y + 45, valeur, 40, "titre_fort", marque.couleur)
    x = M + mesure(valeur, 40, "titre_fort") + 16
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

def page_couverture(page, analyse, infos, jour, marque):
    agent, bien_i, bien_a = infos["agent"], infos.get("bien") or {}, analyse.get("bien") or {}
    m = 54
    largeur = A4_L - 2 * m
    w = marque.pastille(page, m, 52, 40, 13)
    ecrire(page, m + w + 12, 76.5, une_ligne(agent["agence"], largeur - w - 140, 11.5, "fort"), 11.5, "fort")
    mois = _date(jour)
    a_droite(page, m + largeur, 76.5, f"{MOIS[mois.month - 1]} {mois.year}".upper(), 7.5, "moyen", GRIS, 1.3)

    y = 345
    etiquette(page, m, y, "Étude de marché")
    y = paragraphe(page, m, y + 50, "Votre bien face au marché", largeur, 48, "titre", TEXTE, 1.02) - 22
    page.rect(m, y, 72, 3, remplissage=marque.couleur)
    adresse = bien_i.get("adresse") or bien_a.get("adresse_trouvee") or ""
    y = paragraphe(page, m, y + 34, adresse, largeur, 14, "moyen", TEXTE, 1.35)
    description = bien_i.get("description") or (
        f"{(bien_a.get('type') or 'bien').capitalize()} · {surface(bien_a['surface'])}"
        + (f" · {bien_a['pieces']} pièces" if bien_a.get("pieces") else ""))
    y = paragraphe(page, m, y + 2, description, largeur, 12, "texte", GRIS, 1.4)

    en_vente = infos.get("en_vente") or {}
    faits = [f for f in (f"En vente depuis {en_vente['en_ligne_depuis']}" if en_vente.get("en_ligne_depuis") else None,
                         pluriel(en_vente["visites"], "visite") if en_vente.get("visites") is not None else None,
                         pluriel(en_vente["offres"], "offre") if en_vente.get("offres") is not None else None) if f]
    if faits:
        y = paragraphe(page, m, y + 14, " · ".join(faits), largeur, 11, "moyen", TEXTE, 1.4)
    prix = en_vente.get("prix_affiche")
    if prix and bien_a.get("surface"):
        ligne = f"Prix affiché : {euros(prix)} ({euros_m2(round(prix / bien_a['surface'] / 10) * 10)})"
        if en_vente.get("honoraires"):
            ligne += f", honoraires {en_vente['honoraires']}"
        paragraphe(page, m, y + (2 if faits else 14), ligne, largeur, 11, "texte", GRIS, 1.4)

    page.ligne(m, 724, m + largeur, 724, FILET, 0.8)
    etiquette(page, m, 746, "Préparé par")
    ecrire(page, m, 767, une_ligne(agent["nom"], largeur, 12.5, "fort"), 12.5, "fort")
    contact = agent["telephone"] + (f" · {agent['email']}" if agent.get("email") else "")
    ecrire(page, m, 784, une_ligne(contact, largeur, 10), 10, "texte", GRIS)


COLONNES_VENTES = [("Date", 58, "g"), ("Rue", 160, "g"), ("Distance", 52, "d"), ("Surface", 50, "d"),
                   ("Pièces", 40, "d"), ("Prix signé", 72, "d"), ("Prix au m²", 67, "d")]


def cellules(l):
    return [l["date"], l["rue"], l["distance"], l["surface"], l["pieces"], l["prix"], l["prix_m2"]]


def page_ventes(page, analyse, infos, lignes, marque, numero):
    q = quartier(analyse)
    c, crit = (q, q) if q else (analyse["comparables"], analyse.get("criteres") or {})
    n = c["nombre"]
    y = entete(page, marque, numero, "Les ventes signées", dict(titres_pages(analyse))["ventes"])
    if q:
        zone = f"à moins de {nombre(q['rayon_m'])}{NBSP}m de votre bien ces 12 derniers mois"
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
        phrase += (f" (de {MOIS[d1.month - 1]} {d1.year} à {MOIS[d2.month - 1]} {d2.year})" if q else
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
             f"signées à moins de {nombre(q['rayon_m'])}{NBSP}m de votre bien ces 12 derniers mois, de la plus récente "
             "à la plus ancienne.")
    if q["nombre"] > LISTE_MAX:
        texte += (f" Voici les {LISTE_MAX} plus récentes ; la liste complète des {q['nombre']} ventes est disponible "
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
        ecrire(page, x, y + 38, une_ligne(valeur, l - 20, 26, "titre_fort"), 26, "titre_fort",
               marque.couleur if i < 2 else TEXTE)
        ecrire(page, x, y + 54, une_ligne(legende, l - 20, 8.5), 8.5, "texte", GRIS)
    page.ligne(M, y + 68, D, y + 68, FILET, 0.8)
    y += 86
    en_vente, surface_bien = infos.get("en_vente") or {}, (analyse.get("bien") or {}).get("surface")
    if en_vente.get("prix_affiche") and surface_bien:
        y = paragraphe(page, M, y, "Votre prix affiché : " + euros_m2(round(en_vente["prix_affiche"] / surface_bien / 10) * 10),
                       L, 10, "moyen", TEXTE) + 6

    annonces = cc.get("annonces") or []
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
              for a in annonces[:16]]
    y = tableau(page, y, colonnes, lignes, marque, surlignees)
    faits = []
    if cc.get("en_ligne_plus_de_3_mois"):
        faits.append(f"{cc['en_ligne_plus_de_3_mois']} en ligne depuis plus de 3 mois")
    if cc.get("avec_baisse"):
        faits.append(f"{cc['avec_baisse']} avec une baisse de prix")
    if faits:
        y = paragraphe(page, M, y + 2, "En couleur : " + " et ".join(faits) + ".", L, 9.5, "moyen", TEXTE)
    source = "sur Leboncoin" if cc.get("page") else "sur les portails immobiliers"
    ecrire(page, M, y + 4, f"Relevé {source} le {date_longue(jour)}.", 7.5, "texte", GRIS)


def page_marche(page, analyse, infos, marque, numero):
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

    bien = infos.get("bien") or {}
    atouts, points = bien.get("atouts") or [], bien.get("points") or []
    if atouts or points:
        y += 28
        page.ligne(M, y, D, y, FILET, 0.8)
        y += 24
        demi = (L - 32) / 2
        ya = liste(page, M, y, "Ses atouts", atouts, demi, marque) if atouts else y
        yp = liste(page, M + demi + 32, y, "Ce que regardent les acheteurs", points, demi, marque) if points else y
        y = max(ya, yp)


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
    for i, page in enumerate(pdf.pages[1:], start=2):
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


# --------------------------------------------------------------------------- assemblage

def composer(analyse, infos):
    """Le dossier en mémoire : (Pdf, avertissements). La photo du bien n'est jamais utilisée."""
    avertissements = []
    jour = infos.get("date") or date.today().isoformat()
    marque = Marque(infos["agent"], avertissements)
    pdf = ps.Pdf()
    page_couverture(pdf.nouvelle_page(), analyse, infos, jour, marque)
    choix = infos.get("ventes_du_dossier") or infos.get("ventes_a_montrer")
    lignes = lignes_resume(analyse, choix, avertissements)
    numero = 1
    page_ventes(pdf.nouvelle_page(), analyse, infos, lignes, marque, numero)
    if analyse.get("concurrence"):
        numero += 1
        page_concurrence(pdf.nouvelle_page(), analyse, infos, jour, marque, numero)
    page_marche(pdf.nouvelle_page(), analyse, infos, marque, numero + 1)
    if quartier(analyse):
        pages_liste(pdf, analyse, marque, numero + 2)
    pieds_de_page(pdf, marque)
    return pdf, avertissements


def fabriquer_dossier(analyse, infos, sortie):
    pdf, avertissements = composer(analyse, infos)
    pdf.enregistrer(sortie)
    return avertissements


def main(argv=None):
    p = argparse.ArgumentParser(description="Fabrique le dossier PDF à remettre au vendeur.")
    p.add_argument("--analyse", required=True, help="fichier JSON écrit par comparables.py --json")
    p.add_argument("--infos", required=True, help="fichier JSON : coordonnées de l'agent, bien, en_vente")
    p.add_argument("--sortie", required=True, help="chemin du PDF à écrire")
    p.add_argument("--liste", help="écrit aussi toutes les ventes du quartier dans ce fichier CSV (pour Excel)")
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
    pdf, avertissements = composer(analyse, infos)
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
