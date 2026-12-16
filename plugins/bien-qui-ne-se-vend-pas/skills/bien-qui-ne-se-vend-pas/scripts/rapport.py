"""Le rapport complet pour l'agent (Gamax Academy, outil « bien qui ne se vend pas »).

Un document de travail, à garder pour lui : le verdict, les chiffres (y compris la valeur et la fourchette, qui
ne sont jamais dans le dossier du vendeur), puis les parties écrites par Claude dans rapport.json : le prix, les
points positifs et négatifs, l'annonce, les photos, le message, le rendez-vous. Aux couleurs de l'agent.

    python3 rapport.py --analyse analyse.json --infos infos.json --rapport rapport.json --sortie rapport.pdf

rapport.json :
    {"verdict": "Le prix bloque : …",
     "sections": [{"titre": "Le prix", "blocs": [
         "Un paragraphe.",
         {"puces": ["…", "…"]},
         {"sous_titre": "…"},
         {"citation": "Texte à copier (SMS, annonce réécrite…)"},
         {"plus": ["ce qui plaît…"], "moins": ["ce qui freine…"]},
         {"tableau": {"colonnes": ["Photo", "Verdict", "Ce qu'il faut faire"], "lignes": [["…", "…", "…"]]}}]}]}

Codes de sortie : 0 fait, 1 fichier illisible ou informations manquantes.
"""

import argparse
import json
import os
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dossier as d  # noqa: E402
import pdf_simple as ps  # noqa: E402

M, D, L = d.M, d.D, d.L
HAUT, BAS = 70, 772          # zone écrite des pages suivantes
VERT, ORANGE = (0.18, 0.55, 0.33), (0.85, 0.45, 0.15)


def lignes(texte, largeur, taille, style="texte"):
    return ps.couper(d.insecables(str(texte)), largeur, taille, style in d.STYLES_GRAS, d._police(style))


class Flux:
    """Écrit de haut en bas et passe à la page suivante quand il n'y a plus de place."""

    def __init__(self, pdf):
        self.pdf, self.page, self.y = pdf, None, BAS

    def nouvelle_page(self):
        self.page, self.y = self.pdf.nouvelle_page(), HAUT

    def place(self, h):
        if self.y + h > BAS:
            self.nouvelle_page()

    def paragraphe(self, texte, taille=10.5, style="texte", couleur=d.TEXTE, interligne=1.5, x=M, largeur=L):
        for l_ in lignes(texte, largeur, taille, style):
            self.place(taille * interligne)
            self.page.texte(x, self.y, l_, taille, style in d.STYLES_GRAS, couleur, d._police(style))
            self.y += taille * interligne

    def puces(self, elements, couleur, taille=10.5):
        for e in elements:
            for k, l_ in enumerate(lignes(e, L - 16, taille)):
                self.place(taille * 1.5)
                if k == 0:
                    self.page.cercle(M + 4, self.y - 3.6, 2.2, couleur)
                d.ecrire(self.page, M + 16, self.y, l_, taille)
                self.y += taille * 1.5
            self.y += 3

    def citation(self, texte, couleur):
        """Encadré à recopier : coupé ligne à ligne, il peut passer d'une page à l'autre."""
        fond = d.teinte(couleur, 0.07)
        self.place(30)
        self.page.rect(M, self.y - 4, L, 10, remplissage=fond)
        self.y += 6
        for para in str(texte).split("\n"):
            for l_ in (lignes(para, L - 36, 10) or [""]):
                if self.y + 15 > BAS:
                    self.nouvelle_page()
                    self.y += 4
                self.page.rect(M, self.y - 11, L, 15, remplissage=fond)
                self.page.rect(M, self.y - 11, 2.5, 15, remplissage=couleur)
                d.ecrire(self.page, M + 18, self.y, l_, 10)
                self.y += 15
        self.page.rect(M, self.y - 11, L, 8, remplissage=fond)
        self.page.rect(M, self.y - 11, 2.5, 8, remplissage=couleur)
        self.y += 8

    @staticmethod
    def hauteur_plus_moins(plus, moins):
        demi = (L - 16) / 2
        return max(52 + sum(15 * len(lignes(e, demi - 46, 10)) + 5 for e in el) for el in (plus or [], moins or [])) + 6

    def plus_moins(self, plus, moins):
        demi = (L - 16) / 2
        blocs = (("Points positifs", plus or [], "+", VERT), ("Points négatifs", moins or [], "–", ORANGE))
        hauteur = self.hauteur_plus_moins(plus, moins)
        self.place(min(hauteur, BAS - HAUT))
        y = self.y - 10
        for j, (titre, elements, signe, couleur) in enumerate(blocs):
            x = M + j * (demi + 16)
            self.page.rect(x, y, demi, hauteur, remplissage=d.teinte(couleur, 0.08))
            self.page.cercle(x + 22, y + 22, 9, couleur)
            d.centre(self.page, x + 22, y + 26.5, signe, 13, "fort", (1, 1, 1))
            d.ecrire(self.page, x + 38, y + 26, titre, 11, "fort", d.TEXTE)
            yy = y + 50
            for e in elements:
                for k, l_ in enumerate(lignes(e, demi - 46, 10)):
                    if yy > BAS:
                        break
                    if k == 0:
                        self.page.cercle(x + 22, yy - 3.5, 2, couleur)
                    d.ecrire(self.page, x + 32, yy, l_, 10)
                    yy += 15
                yy += 5
        self.y = y + hauteur + 18

    def tableau(self, colonnes, rangees, couleur):
        """Tableau dont les cases passent à la ligne ; l'en-tête est répété en haut de chaque page."""
        n = len(colonnes)
        poids = [1.0] + [1.6] * (n - 1) if n > 2 else [1.0] * n
        larg = [L * p / sum(poids) for p in poids]

        def entete():
            x = M
            for t, l_ in zip(colonnes, larg):
                d.ecrire(self.page, x + 4, self.y + 11, d.une_ligne(str(t).upper(), l_ - 10, 6.8, "fort", 0.9), 6.8,
                         "fort", d.GRIS, 0.9)
                x += l_
            self.y += 17
            self.page.ligne(M, self.y, D, self.y, d.TEXTE, 0.9)

        self.place(40)
        entete()
        for rang in rangees:
            cases = [lignes(v, l_ - 10, 9) or [""] for v, l_ in zip(list(rang) + [""] * (n - len(rang)), larg)]
            h = max(len(c) for c in cases) * 13 + 9
            if self.y + h > BAS:
                self.nouvelle_page()
                entete()
            x = M
            for c, l_ in zip(cases, larg):
                for k, t in enumerate(c):
                    d.ecrire(self.page, x + 4, self.y + 15 + k * 13, t, 9)
                x += l_
            self.y += h
            self.page.ligne(M, self.y, D, self.y, d.FILET, 0.5)
        self.y += 16


def chiffres(analyse, infos):
    """Les faits chiffrés du rapport, tirés de l'analyse (jamais réécrits à la main)."""
    q = d.quartier(analyse)
    c = q or analyse["comparables"]
    cc, est = analyse.get("concurrence"), analyse.get("estimation") or {}
    pm2 = d.prix_m2_du_bien(analyse, infos)
    cases = [(d.euros_m2(pm2), "votre prix")] if pm2 else []
    cases.append((d.euros_m2(c["prix_m2_median"]), f"milieu des {c['nombre']} ventes signées"))
    if cc:
        cases.append((d.euros_m2(cc["prix_m2_median"]), f"milieu des {cc['nombre']} biens en vente"))
    faits = []
    if pm2:
        ecart = (pm2 - c["prix_m2_median"]) / c["prix_m2_median"] * 100
        moins = sum(1 for v in c.get("prix_m2_tous") or [] if v < pm2)
        faits.append(f"Votre prix est {d.pourcent_sans_signe(round(ecart))} {'au-dessus' if ecart >= 0 else 'en dessous'} du "
                     f"prix du milieu des ventes signées ; {moins} ventes sur {c['nombre']} se sont faites moins cher au m².")
    if est.get("valeur_mediane"):
        faits.append(f"Valeur du milieu : {d.euros(est['valeur_mediane'])}" +
                     (f", fourchette de {d.euros(est['fourchette_basse'])} à {d.euros(est['fourchette_haute'])}"
                      if est.get("fourchette_basse") else "") + " (pour vous seulement : jamais dans le dossier du vendeur).")
    if cc:
        t = f"{d.pluriel(cc['nombre'], 'bien')} comparable{'s' if cc['nombre'] > 1 else ''} en vente en face"
        if cc.get("avec_baisse"):
            t += f", dont {cc['avec_baisse']} avec une baisse de prix"
        faits.append(t + ".")
    else:
        faits.append("Aucun bien comparable relevé en vente en face.")
    if infos.get("concurrence_elargie"):
        faits.append(infos["concurrence_elargie"].strip().rstrip(".") + ".")
    ev = infos.get("en_vente") or {}
    morceaux = [m for m in (f"en vente depuis {ev['en_ligne_depuis']}" if ev.get("en_ligne_depuis") else None,
                            d.pluriel(ev["visites"], "visite") if ev.get("visites") is not None else None,
                            d.pluriel(ev["offres"], "offre") if ev.get("offres") is not None else None) if m]
    if morceaux:
        faits.append("Le bien : " + ", ".join(morceaux) + ".")
    return cases, faits


def premiere_page(f, analyse, infos, rapport, marque, jour):
    f.nouvelle_page()
    page, blanc = f.page, (1, 1, 1)
    page.rect(0, 0, d.A4_L, 178, remplissage=marque.couleur)
    d.etiquette(page, M, 52, "Document de travail, à garder pour vous", d.teinte(marque.couleur, 0.35))
    d.ecrire(page, M, 98, "Rapport complet", 34, "titre", blanc)
    bien = analyse.get("bien") or {}
    adresse = (infos.get("bien") or {}).get("adresse") or bien.get("adresse_trouvee") or ""
    sous = " · ".join(x for x in (adresse, infos.get("vendeur"), d.date_longue(jour)) if x)
    d.ecrire(page, M, 128, d.une_ligne(sous, L, 10.5), 10.5, "texte", blanc)
    d.ecrire(page, M, 150, d.une_ligne(f"Préparé pour {infos['agent']['nom']} · {infos['agent']['agence']}", L, 8.5),
             8.5, "texte", d.teinte(marque.couleur, 0.35))
    f.y = 222
    if rapport.get("verdict"):
        d.etiquette(page, M, f.y, "Le verdict", marque.couleur)
        f.y += 26
        y0 = f.y
        f.paragraphe(rapport["verdict"], 15, "titre", d.TEXTE, 1.4, x=M + 16, largeur=L - 16)
        page.rect(M, y0 - 14, 3, f.y - y0 + 6, remplissage=marque.couleur)
        f.y += 18
    cases, faits = chiffres(analyse, infos)
    d.etiquette(page, M, f.y, "Les chiffres", marque.couleur)
    f.y += 14
    page.ligne(M, f.y, D, f.y, d.FILET, 0.8)
    l_ = L / len(cases)
    for i, (valeur, legende) in enumerate(cases):
        x = M + i * l_ + (0 if i == 0 else 16)
        if i:
            page.ligne(M + i * l_, f.y + 12, M + i * l_, f.y + 58, d.FILET, 0.8)
        d.chiffre(page, x, f.y + 38, valeur, 22, marque.couleur if i == 0 else d.TEXTE)
        d.ecrire(page, x, f.y + 54, d.une_ligne(legende, l_ - 20, 8.5), 8.5, "texte", d.GRIS)
    f.y += 68
    page.ligne(M, f.y, D, f.y, d.FILET, 0.8)
    f.y += 24
    f.puces(faits, marque.couleur, 10)
    liens = [l for l in (analyse.get("recherche_annonces"),) if l]
    if infos.get("concurrence_elargie") and analyse.get("recherche_annonces_elargie"):
        liens.append(analyse["recherche_annonces_elargie"])
    for lien in liens:
        f.paragraphe("Recherche Leboncoin utilisée : " + lien, 7.5, "texte", d.GRIS, 1.45)
    f.y += 14


def composer(analyse, infos, rapport):
    avertissements = []
    jour = infos.get("date") or date.today().isoformat()
    marque = d.Marque(infos["agent"], avertissements)
    pdf = ps.Pdf()
    f = Flux(pdf)
    premiere_page(f, analyse, infos, rapport, marque, jour)
    for n, s in enumerate(rapport.get("sections") or [], start=1):
        premier = (s.get("blocs") or [None])[0]
        besoin = 50  # le titre ne reste jamais seul en bas de page
        if isinstance(premier, dict) and ("plus" in premier or "moins" in premier):
            besoin = min(f.hauteur_plus_moins(premier.get("plus"), premier.get("moins")), BAS - HAUT - 80)
        f.place(70 + besoin)
        f.y += 8
        d.etiquette(f.page, M, f.y, f"{n:02d}", marque.couleur)
        f.y += 26
        f.paragraphe(s.get("titre") or "", 20, "titre", d.TEXTE, 1.2)
        f.y += 6
        for b in s.get("blocs") or []:
            if isinstance(b, str):
                f.paragraphe(b)
                f.y += 6
            elif "puces" in b:
                f.puces(b["puces"], marque.couleur)
                f.y += 4
            elif "sous_titre" in b:
                f.place(40)
                f.y += 6
                f.paragraphe(b["sous_titre"], 11, "fort", d.TEXTE, 1.4)
                f.y += 2
            elif "citation" in b:
                f.citation(b["citation"], marque.couleur)
                f.y += 8
            elif "plus" in b or "moins" in b:
                f.plus_moins(b.get("plus"), b.get("moins"))
            elif "tableau" in b:
                t = b["tableau"]
                f.tableau(t.get("colonnes") or [], t.get("lignes") or [], marque.couleur)
        f.y += 14
    total = len(pdf.pages)
    for i, page in enumerate(pdf.pages, start=1):
        page.ligne(M, 797, D, 797, d.FILET, 0.6)
        d.ecrire(page, M, 816, d.une_ligne(f"Rapport pour {infos['agent']['nom']} · document de travail, à ne pas "
                                           "remettre au vendeur", L - 60, 7.5), 7.5, "texte", d.GRIS)
        d.a_droite(page, D, 816, f"{i} / {total}", 7.5, "texte", d.GRIS)
    return pdf, avertissements


def main(argv=None):
    p = argparse.ArgumentParser(description="Fabrique le rapport complet pour l'agent.")
    p.add_argument("--analyse", required=True, help="fichier JSON écrit par comparables.py --json")
    p.add_argument("--infos", required=True, help="le même infos.json que pour le dossier du vendeur")
    p.add_argument("--rapport", required=True, help="fichier JSON : verdict et parties du rapport")
    p.add_argument("--sortie", required=True, help="chemin du PDF à écrire")
    args = p.parse_args(argv)
    try:
        contenus = []
        for chemin in (args.analyse, args.infos, args.rapport):
            with open(chemin, encoding="utf-8") as fh:
                contenus.append(json.load(fh))
    except (OSError, ValueError) as e:
        print(f"Fichier illisible : {e}", file=sys.stderr)
        return 1
    analyse, infos, rapport = contenus
    manques = d.verifier_infos(infos)
    if manques:
        print("\n".join(manques), file=sys.stderr)
        return 1
    if not (analyse.get("comparables") or {}).get("nombre"):
        print("Aucune vente comparable : pas de rapport chiffré.", file=sys.stderr)
        return 1
    pdf, avertissements = composer(analyse, infos, rapport)
    pdf.enregistrer(args.sortie)
    print(f"Rapport enregistré : {args.sortie} ({len(pdf.pages)} pages)")
    for a in avertissements:
        print(f"Attention : {a}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
