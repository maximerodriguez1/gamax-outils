# Les données DVF et la méthode du programme

À lire quand l'agent pose une question sur la source, sur une vente qui l'étonne ou sur la façon dont la fourchette est calculée.

## Ce que sont les données DVF

- **DVF (Demandes de valeurs foncières)** : les ventes immobilières enregistrées par l'administration fiscale, publiées en données ouvertes sur data.gouv.fr. Le programme utilise deux sortes de fichiers :
  - les fichiers « geo-dvf » préparés par Etalab : une ligne par bien, avec les coordonnées GPS de la parcelle. Depuis octobre 2026, il y a un fichier national par année, plus le dernier semestre publié (par exemple « DVF 2026 (1er semestre) »). Le programme les interroge commune par commune grâce au service de recherche de data.gouv.fr (`tabular-api.data.gouv.fr`), et garde une copie sur l'ordinateur : la deuxième analyse dans la même commune est presque immédiate. La liste des fichiers est relue à chaque analyse : un nouveau semestre est pris en compte dès sa publication, sans rien réinstaller ;
  - en secours, l'ancien dossier geo-dvf par commune (`files.data.gouv.fr`, années complètes jusqu'à 2025, appelé à disparaître) et les fichiers DVF bruts plus récents que geo-dvf, sans coordonnées, placés par la parcelle ou l'adresse. **Dans claude.ai, data.gouv.fr coupe la connexion** : l'analyse s'y arrête à la fin de 2025, et le programme le signale. C'est pour ça que l'outil se lance dans Claude Code.
- **Couverture** : toute la France, sauf l'Alsace-Moselle (Bas-Rhin, Haut-Rhin, Moselle), qui relève du livre foncier, et Mayotte.
- **Décalage** : les données sont mises à jour deux fois par an (avril et octobre) et portent sur environ cinq ans. Les ventes des cinq à dix derniers mois n'y sont donc jamais. Le programme indique toujours la date de la dernière vente connue.
- **Le prix** : c'est le prix inscrit dans l'acte, hors frais de notaire. Les honoraires à la charge de l'acquéreur n'y figurent en général pas. Ceux à la charge du vendeur sont compris dans le prix.
- **La surface** : c'est la « surface réelle bâtie » déclarée, pas toujours la surface Carrez. Quand la surface Carrez d'un lot est connue, le programme l'affiche à côté. Les deux sont souvent proches. Un gros écart (combles, mezzanine) explique parfois un prix au m² qui étonne.
- **Ce qui n'y est pas** : l'étage, l'état, le DPE, la vue, l'extérieur. C'est pour ça que la position dans la fourchette se discute avec l'agent, qui connaît le bien.

## Ce que le programme garde et écarte

1. **Seulement les ventes de gré à gré** (« Vente »). Il écarte les ventes sur plan (VEFA), dont les prix sont ceux du neuf, ainsi que les adjudications et les échanges.
2. **Seulement les ventes d'un seul logement.** Quand un acte vend plusieurs appartements ou un logement avec un local commercial, le prix est global et ne dit rien du prix d'un logement. Les caves et parkings vendus avec le logement sont gardés : le tableau ne les détaille pas, mais leur nombre est compté.
3. **Seulement le bon type de bien** : appartement ou maison. Pour une maison, la surface de terrain additionne toutes les parcelles vendues ensemble.
4. **Pas de prix aberrants.** Il écarte les prix au m² sous 300 € ou au-dessus de 40 000 €, puis ceux très éloignés des autres ventes du secteur. Ce sont la plupart du temps des ventes en famille, des erreurs de saisie ou des ventes en viager.

## Comment il choisit les ventes comparables

Il cherche d'abord des ventes proches, récentes et de surface voisine. S'il en trouve moins de 8, il élargit pas à pas, dans cet ordre :

| Rayon | Période | Écart de surface |
|---|---|---|
| 300 m, puis 500 m | 12 mois | ± 25 % |
| 300 m à 800 m | 24 mois | ± 25 % |
| 500 m à 1,2 km | 24 mois | ± 40 % |
| 1,2 km | 36 mois | ± 40 % |
| 2 à 5 km | 24 à 60 mois | ± 40 % |

La période se compte à partir de la dernière vente publiée, pas d'aujourd'hui. Quand le cercle déborde sur une autre commune ou un autre arrondissement (Paris, Lyon, Marseille), les ventes de ce voisin sont ajoutées.

## Comment lire les chiffres

- **Prix au m² du milieu** (la médiane) : la moitié des ventes est au-dessus, la moitié en dessous. Il résiste mieux qu'une moyenne aux ventes atypiques.
- **Fourchette** : avec 8 ventes ou plus, de la vente du premier quart à celle du dernier quart, soit la moitié centrale des ventes, multipliée par la surface du bien. Avec moins de 8 ventes, les quarts ne veulent plus dire grand-chose : la fourchette va de la vente la moins chère à la plus chère.
- **Part des ventes moins chères** : la part des ventes retenues dont le prix au m² est inférieur à celui du bien. À 90 % ou plus, le bien est plus cher que presque tout ce qui s'est vendu autour.
- **Évolution dans la commune** : le prix au m² du milieu de toutes les ventes du même type, année par année. La dernière année est marquée si elle est incomplète, par exemple « 2026 (janv. à juin) ». Le programme donne la variation sur la dernière période, l'écart avec le plus haut et l'écart avec le plus bas. C'est un indicateur de tendance, qui dépend aussi des biens vendus chaque année. Une variation est marquée « fragile » quand une des deux périodes compte moins de 30 ventes.
- **Remarque** : une vente est signalée quand sa surface Carrez diffère de plus de 15 % de la surface DVF (combles, mezzanine, erreur), ou, à partir de 8 ventes, quand son prix au m² est très éloigné des autres.

**Fiabilité**
- « Bonne » : au moins 10 ventes, à 1,2 km au plus, sur 24 mois au plus, avec des prix assez groupés.
- « Moyenne » : au moins 6 ventes sur 36 mois, ou des prix très dispersés.
- « Faible » : en dessous. Avec les ventes fournies par l'agent : bonne à partir de 8, moyenne à partir de 5.

## Les annonces en cours (la concurrence)

Elles viennent de la page de résultats d'une recherche Leboncoin réglée sur le bien (ancien, même type, surface ± 25 %, mêmes pièces, dans la commune) : Claude l'ouvre dans le navigateur de l'agent, ou l'agent la copie-colle. Le programme ne va jamais lui-même sur Leboncoin. Une capture d'écran d'un autre portail (SeLoger, Bien'ici, Moteur Immo…) reste possible.

- **Ce que donne la page de résultats** : le prix affiché, la mention « Baisse de prix », la surface, les pièces, l'étage, le DPE, les extérieurs, le quartier, et si le vendeur est un professionnel. **Pas la rue, ni la date de mise en ligne** : la comparaison se fait par quartier, et l'ancienneté reste vide.
- **Ce que le programme écarte** : le neuf (programmes, « À partir de »), les autres types de biens, les surfaces trop différentes et les doublons. Le résultat dit combien d'annonces il a lues, gardées et écartées.

- **Ce sont des prix demandés**, en général honoraires compris. Les ventes DVF sont des prix d'acte, en général sans les honoraires payés par l'acquéreur. L'écart entre les deux comprend donc les honoraires et la négociation.
- **Ce que le programme en tire**, toujours à part des ventes signées :
  - le nombre d'annonces et leur prix affiché au m² (milieu, plus bas, plus haut) ;
  - l'écart avec le prix au m² signé ;
  - le nombre d'annonces plus chères que le haut de la fourchette des ventes signées ;
  - leur ancienneté, et les baisses de prix quand elles sont indiquées.
- **À quoi ça sert** : montrer au vendeur ce que verront ses acheteurs, repérer les biens trop chers qui ne partent pas, et placer le prix de mise en vente face aux annonces les plus ressemblantes. Jamais à fixer la valeur du bien.
- **Fichier attendu** (`--annonces`) : `adresse;surface;pieces;prix;en ligne depuis;baisse`. « En ligne depuis » accepte « 3 mois », « 12 jours », « 2 semaines » ou une date de publication. « Baisse » vaut « oui » quand le portail indique une baisse de prix.

## Respect des données

Les règles d'usage des données DVF interdisent de chercher à retrouver l'identité des vendeurs ou des acheteurs. Dans tout document écrit pour le vendeur, cite la rue sans le numéro.

## Sans accès à internet

Dans Claude Code, le programme utilise la connexion de l'ordinateur : `data.geopf.fr` (adresses, IGN), `www.data.gouv.fr` (liste des fichiers) et `tabular-api.data.gouv.fr` (les ventes). En secours : `api-adresse.data.gouv.fr`, `files.data.gouv.fr`, `geo-dvf.s3.sbg.io.cloud.ovh.net` et `static.data.gouv.fr`.

Dans claude.ai, seules `data.geopf.fr`, `files.data.gouv.fr` et `geo-dvf.s3.sbg.io.cloud.ovh.net` passent (à autoriser dans Réglages > Capacités, offre payante) : les ventes s'y arrêtent à la fin de 2025.

Si l'environnement les bloque, l'agent peut aussi télécharger lui-même les fichiers de sa commune et te les donner (option `--fichiers`). Il y a un fichier par année :

`https://files.data.gouv.fr/geo-dvf/latest/csv/ANNÉE/communes/DÉPARTEMENT/CODE_INSEE.csv`

Exemple pour Lyon 2e, 2025 : `https://files.data.gouv.fr/geo-dvf/latest/csv/2025/communes/69/69382.csv`. Paris, Lyon et Marseille ont un code par arrondissement (75101 à 75120, 69381 à 69389, 13201 à 13216).

## Les autres sources de l'avis de valeur

- **Plans** : Plan IGN de la Géoplateforme (`data.geopf.fr`, service WMS), libre de droits, mention « Plan IGN ».
- **Lieux autour du bien** : OpenStreetMap (`overpass-api.de`, secours `overpass.kumi.systems`), licence ODbL, mention « © les contributeurs d'OpenStreetMap ». Quatre catégories (transports ; commerces ; écoles ; santé et loisirs : pharmacies, médecins, parcs, sport, bibliothèques, cinémas), 5 lieux par catégorie, distances à vol d'oiseau, 800 m au plus. Ce service est souvent saturé : le programme réessaie, puis laisse la page de côté.
- **Logement et habitants** : INSEE, API Melodi (`api.insee.fr/melodi`, sans clé), recensement 2023 (résidences principales du type du bien) et Filosofi 2023 (niveau de vie médian). Licence ouverte Etalab, mention « Source : Insee ». Les revenus par tranche ne sont pas publiés commune par commune : seul le niveau de vie médian est donné. Paris, Lyon et Marseille sont lus par arrondissement.
- **DPE** : ADEME, jeu « DPE Logements existants (depuis juillet 2021) » (`data.ademe.fr`, sans clé), compté par étiquette pour la commune et pour la France, logements du même type. Ce sont des diagnostics, pas des logements : un logement diagnostiqué deux fois compte deux fois. Calendrier des interdictions de louer en métropole (loi Climat et résilience) : G depuis le 1er janvier 2025, F au 1er janvier 2028, E au 1er janvier 2034 ; à revérifier si la loi change.
