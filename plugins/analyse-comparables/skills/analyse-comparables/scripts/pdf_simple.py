"""Écriture de PDF sans aucune bibliothèque à installer (Gamax Academy).

Juste ce qu'il faut pour le dossier à remettre au vendeur : textes en Helvetica
et Helvetica-Bold (polices standard de tout lecteur PDF, encodage WinAnsi),
rectangles, traits et photos JPEG. Les coordonnées sont en points, l'origine
en haut à gauche de la page, y vers le bas (A4 = 595 × 842).
"""

import os
import re
import struct
import zlib

A4 = (595, 842)

# Largeurs des caractères (millièmes de la taille), codes 0 à 255 en WinAnsi (cp1252),
# tirées une fois des métriques Adobe (reportlab.pdfbase.pdfmetrics).
LARGEURS = (
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278,
    556, 556, 556, 556, 556, 556, 556, 556, 556, 556, 278, 278, 584, 584, 584, 556,
    1015, 667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833, 722, 778,
    667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 278, 278, 278, 469, 556,
    333, 556, 556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833, 556, 556,
    556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500, 334, 260, 334, 584, 761,
    556, 0, 222, 556, 333, 1000, 556, 556, 333, 1000, 667, 333, 1000, 0, 611, 0,
    0, 222, 222, 333, 333, 350, 556, 1000, 333, 1000, 500, 333, 944, 0, 500, 667,
    278, 333, 556, 556, 556, 556, 260, 556, 333, 737, 370, 556, 584, 333, 737, 333,
    400, 584, 333, 333, 333, 556, 537, 278, 333, 333, 365, 556, 834, 834, 834, 611,
    667, 667, 667, 667, 667, 667, 1000, 722, 667, 667, 667, 667, 278, 278, 278, 278,
    722, 722, 778, 778, 778, 778, 778, 584, 778, 722, 722, 722, 722, 667, 667, 611,
    556, 556, 556, 556, 556, 556, 889, 500, 556, 556, 556, 556, 278, 278, 278, 278,
    556, 556, 556, 556, 556, 556, 556, 584, 611, 556, 556, 556, 556, 500, 556, 500,
)

LARGEURS_GRAS = (
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    278, 333, 474, 556, 556, 889, 722, 238, 333, 333, 389, 584, 278, 333, 278, 278,
    556, 556, 556, 556, 556, 556, 556, 556, 556, 556, 333, 333, 584, 584, 584, 611,
    975, 722, 722, 722, 722, 667, 611, 778, 722, 278, 556, 722, 611, 833, 722, 778,
    667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 333, 278, 333, 584, 556,
    333, 556, 611, 556, 611, 556, 333, 611, 611, 278, 278, 556, 278, 889, 611, 611,
    611, 611, 389, 556, 333, 611, 556, 778, 556, 556, 500, 389, 280, 389, 584, 761,
    556, 0, 278, 556, 500, 1000, 556, 556, 333, 1000, 667, 333, 1000, 0, 611, 0,
    0, 278, 278, 500, 500, 350, 556, 1000, 333, 1000, 556, 333, 944, 0, 500, 667,
    278, 333, 556, 556, 556, 556, 280, 556, 333, 737, 370, 556, 584, 333, 737, 333,
    400, 584, 333, 333, 333, 611, 556, 278, 333, 333, 365, 556, 834, 834, 834, 611,
    722, 722, 722, 722, 722, 722, 1000, 722, 667, 667, 667, 667, 278, 278, 278, 278,
    722, 722, 778, 778, 778, 778, 778, 584, 778, 722, 722, 722, 722, 667, 667, 611,
    556, 556, 556, 556, 556, 556, 889, 556, 556, 556, 556, 556, 278, 278, 278, 278,
    611, 611, 611, 611, 611, 611, 611, 584, 611, 611, 611, 611, 611, 556, 611, 556,
)

ESPACES_INSECABLES = {" ": " ", " ": " ", " ": " "}
COULEURS_JPEG = {1: b"/DeviceGray", 3: b"/DeviceRGB", 4: b"/DeviceCMYK"}


class PoliceTTF:
    """Une police TrueType (.ttf) à intégrer au PDF : largeurs des caractères WinAnsi et métriques."""

    def __init__(self, chemin):
        with open(chemin, "rb") as fh:
            self.data = fh.read()
        d = self.data
        tables = {}
        for i in range(struct.unpack(">H", d[4:6])[0]):
            tag, _, debut, longueur = struct.unpack(">4sIII", d[12 + 16 * i:28 + 16 * i])
            tables[tag.decode("latin-1")] = (debut, longueur)
        t = lambda nom: tables[nom][0]
        self.upm = struct.unpack(">H", d[t("head") + 18:t("head") + 20])[0]
        x0, y0, x1, y1 = struct.unpack(">hhhh", d[t("head") + 36:t("head") + 44])
        ech = 1000 / self.upm
        self.bbox = [round(v * ech) for v in (x0, y0, x1, y1)]
        asc, desc = struct.unpack(">hh", d[t("hhea") + 4:t("hhea") + 8])
        self.ascent, self.descent = round(asc * ech), round(desc * ech)
        nb_metriques = struct.unpack(">H", d[t("hhea") + 34:t("hhea") + 36])[0]
        avances = [struct.unpack(">H", d[t("hmtx") + 4 * i:t("hmtx") + 4 * i + 2])[0] for i in range(nb_metriques)]
        self.cap = self.ascent
        if "OS/2" in tables and tables["OS/2"][1] >= 90:
            self.cap = round(struct.unpack(">h", d[t("OS/2") + 88:t("OS/2") + 90])[0] * ech) or self.ascent
        cmap = self._cmap(d, t("cmap"))
        self.largeurs = []
        for code in range(32, 256):
            ch = bytes([code]).decode("cp1252", errors="ignore") or " "
            gid = cmap.get(ord(ch), 0)
            self.largeurs.append(round(avances[min(gid, nb_metriques - 1)] * ech))
        self.nom = self._nom_postscript(d, tables) or os.path.splitext(os.path.basename(chemin))[0]

    @staticmethod
    def _cmap(d, debut):
        """Table caractère → glyphe, sous-table Unicode au format 4."""
        nb = struct.unpack(">H", d[debut + 2:debut + 4])[0]
        for i in range(nb):
            plateforme, encodage, decalage = struct.unpack(">HHI", d[debut + 4 + 8 * i:debut + 12 + 8 * i])
            sous = debut + decalage
            if struct.unpack(">H", d[sous:sous + 2])[0] != 4 or (plateforme, encodage) not in ((3, 1), (0, 3), (0, 4)):
                continue
            n = struct.unpack(">H", d[sous + 6:sous + 8])[0] // 2
            fins = struct.unpack(f">{n}H", d[sous + 14:sous + 14 + 2 * n])
            debuts = struct.unpack(f">{n}H", d[sous + 16 + 2 * n:sous + 16 + 4 * n])
            deltas = struct.unpack(f">{n}h", d[sous + 16 + 4 * n:sous + 16 + 6 * n])
            pos_ro = sous + 16 + 6 * n
            ros = struct.unpack(f">{n}H", d[pos_ro:pos_ro + 2 * n])
            table = {}
            for k in range(n):
                for c in range(debuts[k], fins[k] + 1):
                    if c == 0xFFFF:
                        continue
                    if ros[k] == 0:
                        g = (c + deltas[k]) & 0xFFFF
                    else:
                        adr = pos_ro + 2 * k + ros[k] + 2 * (c - debuts[k])
                        g = struct.unpack(">H", d[adr:adr + 2])[0]
                        g = (g + deltas[k]) & 0xFFFF if g else 0
                    table[c] = g
            return table
        return {}

    @staticmethod
    def _nom_postscript(d, tables):
        if "name" not in tables:
            return None
        debut = tables["name"][0]
        nb, stock = struct.unpack(">HH", d[debut + 2:debut + 6])
        for i in range(nb):
            pf, enc, lang, ident, lg, dec = struct.unpack(">6H", d[debut + 6 + 12 * i:debut + 18 + 12 * i])
            if ident == 6:
                brut = d[debut + stock + dec:debut + stock + dec + lg]
                nom = brut.decode("utf-16-be" if pf in (0, 3) else "latin-1", errors="ignore")
                return re.sub(r"[^A-Za-z0-9-]", "", nom) or None
        return None


POLICES = {}  # nom choisi par le programme → PoliceTTF


def charger_police(nom, chemin):
    """Enregistre une police TrueType sous ce nom. Renvoie False si le fichier est absent ou illisible."""
    try:
        POLICES[nom] = PoliceTTF(chemin)
        return True
    except (OSError, struct.error, KeyError, IndexError, ValueError):
        POLICES.pop(nom, None)
        return False


def _octets(s):
    """Le texte en WinAnsi, sans échappement ; un caractère inconnu devient « ? »."""
    out = bytearray()
    for ch in s:
        ch = ESPACES_INSECABLES.get(ch, ch)
        try:
            out += ch.encode("cp1252")
        except UnicodeEncodeError:
            out += b"?"
    return bytes(out)


def encoder(s):
    """Le texte prêt à mettre entre parenthèses dans le PDF."""
    return _octets(s).replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")


def largeur(s, taille, gras=False, police=None, espacement=0):
    """Largeur du texte en points ; `espacement` = espace ajoutée entre les lettres (points)."""
    octets = _octets(s)
    if police in POLICES:
        unites = sum(POLICES[police].largeurs[b - 32] if b >= 32 else 0 for b in octets)
    else:
        table = LARGEURS_GRAS if gras else LARGEURS
        unites = sum(table[b] for b in octets)
    return unites * taille / 1000 + espacement * max(len(octets) - 1, 0)


def couper(s, largeur_max, taille, gras=False, police=None, espacement=0):
    """Coupe le texte en lignes qui tiennent dans la largeur ; un mot trop long est coupé au caractère."""
    mesure = lambda t: largeur(t, taille, gras, police, espacement)
    lignes, courante = [], ""
    for mot in s.split(" "):
        essai = f"{courante} {mot}" if courante else mot
        if mesure(essai) <= largeur_max:
            courante = essai
            continue
        if courante:
            lignes.append(courante)
        while mesure(mot) > largeur_max and len(mot) > 1:
            i = 1
            while i < len(mot) and mesure(mot[:i + 1]) <= largeur_max:
                i += 1
            lignes.append(mot[:i])
            mot = mot[i:]
        courante = mot
    if courante or not lignes:
        lignes.append(courante)
    return lignes


def _n(v):
    return (f"{v:.2f}".rstrip("0").rstrip(".") or "0").encode()


def _rgb(c):
    return b" ".join(_n(x) for x in c)


def _taille_jpeg(data):
    """(largeur, hauteur, composantes) lues dans l'en-tête SOF, ou None si ce n'est pas un JPEG lisible."""
    if not data.startswith(b"\xff\xd8"):
        return None
    i = 2
    while i + 4 <= len(data):
        if data[i] != 0xFF:
            return None
        marque = data[i + 1]
        if marque in (0xD8, 0x01) or 0xD0 <= marque <= 0xD7:
            i += 2
            continue
        longueur = int.from_bytes(data[i + 2:i + 4], "big")
        if marque in (0xC0, 0xC1, 0xC2) and i + 10 <= len(data):
            h = int.from_bytes(data[i + 5:i + 7], "big")
            w = int.from_bytes(data[i + 7:i + 9], "big")
            return w, h, data[i + 9]
        i += 2 + longueur
    return None


def dimensions_jpeg(chemin):
    """(largeur, hauteur) en pixels d'un JPEG utilisable, sinon None."""
    try:
        with open(chemin, "rb") as fh:
            infos = _taille_jpeg(fh.read())
    except OSError:
        return None
    return (infos[0], infos[1]) if infos and infos[2] in COULEURS_JPEG else None


class Page:
    def __init__(self, largeur_page=A4[0], hauteur_page=A4[1]):
        self.largeur, self.hauteur = largeur_page, hauteur_page
        self.ops = []
        self.textes = []   # journal des textes posés : (x, y, texte, taille, gras, police, espacement)
        self.images = []   # (nom, octets, largeur, hauteur, composantes)
        self.polices = set()  # polices TrueType utilisées sur la page

    def texte(self, x, y, s, taille=10, gras=False, couleur=(0, 0, 0), police=None, espacement=0):
        """Pose une ligne de texte ; y est la ligne de base. `police` : nom donné à charger_police()."""
        if police not in POLICES:
            police = None
        self.textes.append((x, y, s, taille, gras, police, espacement))
        if police:
            self.polices.add(police)
            ressource = b"/P" + police.encode()
        else:
            ressource = b"/F2" if gras else b"/F1"
        tc = _n(espacement) + b" Tc "  # toujours posé : l'espacement reste actif d'un texte à l'autre
        self.ops.append(b"BT " + _rgb(couleur) + b" rg " + ressource + b" " + _n(taille) + b" Tf " + tc
                        + _n(x) + b" " + _n(self.hauteur - y) + b" Td (" + encoder(s) + b") Tj ET")

    def cercle(self, x, y, r, remplissage=(0, 0, 0)):
        """Disque plein de centre (x, y) et de rayon r (quatre arcs de Bézier)."""
        k = 0.5523 * r
        cy = self.hauteur - y
        p = lambda *v: b" ".join(_n(a) for a in v)
        self.ops.append(b"q " + _rgb(remplissage) + b" rg " + p(x + r, cy) + b" m "
                        + p(x + r, cy + k, x + k, cy + r, x, cy + r) + b" c "
                        + p(x - k, cy + r, x - r, cy + k, x - r, cy) + b" c "
                        + p(x - r, cy - k, x - k, cy - r, x, cy - r) + b" c "
                        + p(x + k, cy - r, x + r, cy - k, x + r, cy) + b" c f Q")

    def rect(self, x, y, l, h, remplissage=None, trait=None, epaisseur=0.5):
        if remplissage is None and trait is None:
            return
        op = b"q "
        if remplissage is not None:
            op += _rgb(remplissage) + b" rg "
        if trait is not None:
            op += _rgb(trait) + b" RG " + _n(epaisseur) + b" w "
        op += b" ".join(_n(v) for v in (x, self.hauteur - y - h, l, h)) + b" re "
        op += b"B" if remplissage is not None and trait is not None else (b"f" if remplissage is not None else b"S")
        self.ops.append(op + b" Q")

    def ligne(self, x1, y1, x2, y2, couleur=(0, 0, 0), epaisseur=0.5, tirets=None):
        motif = (b"[" + b" ".join(_n(t) for t in tirets) + b"] 0 d ") if tirets else b""
        self.ops.append(b"q " + _rgb(couleur) + b" RG " + _n(epaisseur) + b" w " + motif + _n(x1) + b" "
                        + _n(self.hauteur - y1) + b" m " + _n(x2) + b" " + _n(self.hauteur - y2) + b" l S Q")

    def image_jpeg(self, chemin, x, y, l, h):
        """Pose une photo JPEG dans le cadre (x, y, l, h). Renvoie False si le fichier n'est pas un JPEG lisible."""
        try:
            with open(chemin, "rb") as fh:
                data = fh.read()
        except OSError:
            return False
        infos = _taille_jpeg(data)
        if not infos or infos[2] not in COULEURS_JPEG:
            return False
        nom = f"Im{len(self.images) + 1}".encode()
        self.images.append((nom, data) + infos)
        self.ops.append(b"q " + b" ".join(_n(v) for v in (l, 0, 0, h, x, self.hauteur - y - h)) + b" cm /" + nom + b" Do Q")
        return True

    def _chemin_cercle(self, x, y, r):
        k, cy = 0.5523 * r, self.hauteur - y
        p = lambda *v: b" ".join(_n(a) for a in v)
        return (p(x + r, cy) + b" m " + p(x + r, cy + k, x + k, cy + r, x, cy + r) + b" c "
                + p(x - k, cy + r, x - r, cy + k, x - r, cy) + b" c "
                + p(x - r, cy - k, x - k, cy - r, x, cy - r) + b" c "
                + p(x + k, cy - r, x + r, cy - k, x + r, cy) + b" c")

    def image_ronde(self, chemin, x, y, r):
        """Photo JPEG découpée en disque de centre (x, y) et de rayon r, cadrée pour remplir le disque."""
        try:
            with open(chemin, "rb") as fh:
                infos = _taille_jpeg(fh.read())
        except OSError:
            return False
        if not infos:
            return False
        lp, hp = infos[0], infos[1]
        echelle = 2 * r / min(lp, hp)
        l, h = lp * echelle, hp * echelle
        self.ops.append(b"q " + self._chemin_cercle(x, y, r) + b" W n")
        ok = self.image_jpeg(chemin, x - l / 2, y - h / 2, l, h)
        self.ops.append(b"Q")
        return ok

    def polygone(self, points, remplissage=(0, 0, 0)):
        """Polygone plein ; points : [(x, y), …]."""
        if len(points) < 3:
            return
        ops = [_n(points[0][0]) + b" " + _n(self.hauteur - points[0][1]) + b" m"]
        ops += [_n(px) + b" " + _n(self.hauteur - py) + b" l" for px, py in points[1:]]
        self.ops.append(b"q " + _rgb(remplissage) + b" rg " + b" ".join(ops) + b" h f Q")


class Pdf:
    def __init__(self):
        self.pages = []

    def nouvelle_page(self):
        page = Page()
        self.pages.append(page)
        return page

    def enregistrer(self, chemin):
        objets = [b"", b""]  # 1 : catalogue, 2 : arbre des pages, remplis à la fin

        def ajouter(corps):
            objets.append(corps)
            return len(objets)

        def flux(dico, contenu):
            return dico + b" /Length " + str(len(contenu)).encode() + b" >>\nstream\n" + contenu + b"\nendstream"

        f1 = ajouter(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
        f2 = ajouter(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")
        polices_pdf = b""
        for nom in sorted(set().union(*(p.polices for p in self.pages)) if self.pages else ()):
            pol = POLICES[nom]
            fichier = ajouter(flux(b"<< /Length1 %d /Filter /FlateDecode" % len(pol.data), zlib.compress(pol.data)))
            desc = ajouter(b"<< /Type /FontDescriptor /FontName /%s /Flags 32 /FontBBox [%s] /ItalicAngle 0 "
                           b"/Ascent %d /Descent %d /CapHeight %d /StemV 80 /FontFile2 %d 0 R >>"
                           % (pol.nom.encode(), b" ".join(str(v).encode() for v in pol.bbox), pol.ascent,
                              pol.descent, pol.cap, fichier))
            ref = ajouter(b"<< /Type /Font /Subtype /TrueType /BaseFont /%s /FirstChar 32 /LastChar 255 /Widths [%s] "
                          b"/Encoding /WinAnsiEncoding /FontDescriptor %d 0 R >>"
                          % (pol.nom.encode(), b" ".join(str(v).encode() for v in pol.largeurs), desc))
            polices_pdf += b" /P" + nom.encode() + b" %d 0 R" % ref
        enfants = []
        for page in self.pages:
            xobjets = b""
            for nom, data, w, h, comp in page.images:
                # Les JPEG CMJN écrits par Adobe (et Pillow) stockent les couleurs inversées.
                inverse = b" /Decode [1 0 1 0 1 0 1 0]" if comp == 4 and re.search(rb"\xff\xee..Adobe", data[:4096], re.S) else b""
                n = ajouter(flux(b"<< /Type /XObject /Subtype /Image /Width %d /Height %d /ColorSpace %s "
                                 b"/BitsPerComponent 8 /Filter /DCTDecode" % (w, h, COULEURS_JPEG[comp]) + inverse, data))
                xobjets += b"/" + nom + b" %d 0 R " % n
            contenu = ajouter(flux(b"<<", b"\n".join(page.ops)))
            ressources = b"<< /Font << /F1 %d 0 R /F2 %d 0 R" % (f1, f2) + polices_pdf + b" >>"
            if xobjets:
                ressources += b" /XObject << " + xobjets + b">>"
            ressources += b" >>"
            enfants.append(ajouter(b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %s %s] /Resources %s /Contents %d 0 R >>"
                                   % (_n(page.largeur), _n(page.hauteur), ressources, contenu)))
        objets[0] = b"<< /Type /Catalog /Pages 2 0 R >>"
        objets[1] = b"<< /Type /Pages /Kids [" + b" ".join(b"%d 0 R" % e for e in enfants) + b"] /Count %d >>" % len(enfants)

        sortie = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        decalages = []
        for i, corps in enumerate(objets, start=1):
            decalages.append(len(sortie))
            sortie += b"%d 0 obj\n" % i + corps + b"\nendobj\n"
        debut_xref = len(sortie)
        sortie += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objets) + 1)
        for d in decalages:
            sortie += b"%010d 00000 n \n" % d
        sortie += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objets) + 1, debut_xref)
        with open(chemin, "wb") as fh:
            fh.write(sortie)
