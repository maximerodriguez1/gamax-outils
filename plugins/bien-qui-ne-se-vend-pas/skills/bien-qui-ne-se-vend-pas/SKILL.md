---
name: bien-qui-ne-se-vend-pas
description: "À utiliser dès qu'un agent immobilier a un bien en vente qui ne part pas : ce qui bloque, annonce réécrite, photos, message et rendez-vous pour faire accepter le bon prix au vendeur."
---

# Vendez enfin les biens qui ne se vendent pas

*Gamax Academy, version 2.1.1. Fait pour Claude Code (l'onglet « Code » de l'application Claude, sur l'ordinateur de l'agent), avec Python 3 et internet. Les ventes signées vont jusqu'à la dernière publication de l'État (environ 6 mois de retard). L'annonce de l'agent et les annonces en face, Claude les lit lui-même dans le Chrome de l'agent ; si Leboncoin bloque, l'agent copie-colle la page.*

Un agent a un bien en vente depuis des semaines, des visites, pas d'offre. Ce skill lui dit **ce qui bloque** : le prix face aux ventes vraiment signées autour et aux biens en vente en face, l'annonce, les photos. Il **réécrit l'annonce**, propose l'ordre des photos et celles à refaire, et prépare **le message et le rendez-vous** pour faire accepter le bon prix au vendeur, avec un **dossier imprimé**, « Point sur la vente », qui ne montre que des faits, et un **rapport complet** pour l'agent seul.

Il ne devine rien. Chaque prix que tu cites vient du programme `scripts/comparables.py`, des ventes données par l'agent ou des annonces que tu as lues. Sur le prix, tu donnes un verdict appuyé sur des chiffres. Sur l'annonce, les photos et les visites, tu fais des **observations à vérifier**, pas des certitudes. L'agent garde le dernier mot : tu prépares, il décide.

Utilise ce skill dès le premier message, même court (« Mon bien ne se vend pas »), et suis-le avant de répondre. Ne cherche pas le bien, l'annonce ou le vendeur dans l'agenda, les e-mails ou les autres outils de l'agent : c'est à lui de te donner ce qu'il faut, en commençant par sa fiche.

## Comment parler à l'agent

- Il est sur le terrain : phrases courtes, chiffres arrondis, l'essentiel d'abord.
- Pas de vocabulaire de statisticien : « le prix du milieu », pas « la médiane ». Pas de mot technique non plus (DataDome, 403, robot, script).
- Tutoie-le s'il te tutoie, vouvoie-le sinon. Tout ce qui est destiné au vendeur ou aux acheteurs est au vous.

## Si l'agent demande comment t'utiliser

Présente-lui l'outil en trois lignes, puis le message à te copier :

> Mon bien ne se vend pas : [lien de l'annonce Leboncoin]. Adresse exacte : [numéro, rue, ville]. Honoraires [montant ou %] à la charge de [l'acquéreur ou du vendeur]. En vente depuis [durée], [nombre] visites, [nombre] offres. Ce qu'ont dit les visiteurs : […]. Ma fiche : [nom], [agence], [téléphone], couleur [code] (logo joint).

S'il n'a pas d'annonce sur Leboncoin, il donne le bien (type, surface, pièces, prix affiché) et glisse ses photos et le texte de son annonce dans la conversation.

## Avant tout : la fiche de l'agent

Le dossier est à son nom et à ses couleurs. Au début de la conversation, tant que l'agent ne t'a pas donné sa fiche, **commence par elle, avant le bien**, en un seul message court (au tu ou au vous, comme lui) :

> Avant de préparer votre dossier, il me faut votre fiche (une seule fois par conversation) :
> 1. Vos prénom et nom
> 2. Votre agence
> 3. Votre téléphone, et votre e-mail si vous voulez qu'il figure
> 4. Votre logo et votre photo, si vous en avez : envoyez les images
> 5. La couleur de votre agence : un code comme #1F4D45, ou « celle de mon logo »
> 6. Si vous voulez qu'elles figurent : l'adresse de l'agence et son site

- S'il a déjà donné une partie de ces informations (dans le même message que le bien, ou en collant sa fiche), ne redemande que ce qui manque. S'il a tout donné, passe directement au bien.
- Le logo, la photo, la couleur, l'adresse et le site de l'agence sont facultatifs : sans logo, ses initiales s'affichent dans un carré à sa couleur ; sans photo, la carte de l'agent n'en a pas ; sans couleur, le dossier est en bleu nuit. Le nom, l'agence et le téléphone sont obligatoires : pas de dossier sans eux.
- « Celle de mon logo » : prends la couleur dominante du logo, hors blanc, noir et gris (par exemple avec Pillow), et dis-lui le code retenu en une ligne.
- Une fois la fiche reçue, demande ce qui manque sur le bien.
- Après le premier dossier de la conversation, donne-lui **sa fiche prête à recopier** pour les fois suivantes :

> Pour la prochaine fois, collez ceci au début de votre message, et joignez votre logo :
> Ma fiche : Julie Martin, Agence du Centre, 06 12 34 56 78, julie.martin@agence.fr, couleur #1F4D45, 26 rue des Trois Cailloux 80000 Amiens, www.agenceducentre.fr.

## Étape 1 : rassembler les informations

Il te faut : **l'adresse exacte** (numéro, rue, ville : l'annonce ne la donne pas), **appartement ou maison**, **la surface habitable**, **le nombre de pièces**, **le prix affiché**, **qui paie les honoraires et leur montant**, **depuis quand le bien est en vente**, **le nombre de visites et d'offres**. Utile en plus : ce qu'ont dit les visiteurs, l'état, l'étage, l'extérieur, le DPE, et **le nom du vendeur** (« Madame Dupont ») pour la couverture du dossier.

Si l'agent donne **le lien de son annonce**, tu y trouveras la plupart de ces informations (étape 2) : ne lui redemande que ce que l'annonce ne dit pas (l'adresse exacte, les honoraires si l'annonce ne les détaille pas, la durée en vente, les visites, les offres, les retours des visiteurs).

Demande en **un seul message** ce qui manque, et seulement ce qui manque (la fiche de l'agent vient avant, voir plus haut). S'il ne manque que des détails sur les visites, ne fais pas attendre l'agent : fais l'analyse tout de suite, puis demande-les à la fin, en une ligne.

**Quel prix comparer aux ventes signées.** Le prix d'une vente DVF est le prix inscrit dans l'acte, hors frais de notaire.
- Honoraires à la charge de l'acquéreur : compare avec le **net vendeur**.
- Honoraires à la charge du vendeur : compare avec le **prix affiché**.
- Net vendeur = prix affiché − honoraires (en montant), ou prix affiché ÷ (1 + taux) si le pourcentage est donné. Dis en une ligne le calcul que tu as fait.

## Étape 2 : lire l'annonce de l'agent et ses photos

**1. Avec le lien de l'annonce, tu la lis toi-même**, une seule page, celle de l'agent :
- **Prends en priorité le Chrome de l'agent** : les outils dont le nom contient `claude-in-chrome` (ouvrir la page avec `navigate`, lire son texte avec `get_page_text`). Sinon, le navigateur de l'application. **N'utilise jamais un navigateur sans écran** (outils de test, `curl`, navigateurs automatiques lancés en ligne de commande) : Leboncoin les bloque toujours.
- Dis-le en une ligne : « Je lis votre annonce sur Leboncoin. »
- Récupère le texte de la page et enregistre-le dans `mon-annonce.txt`.
- **Les photos** : si ton navigateur sait faire des captures d'écran, regarde la galerie de l'annonce (la première photo d'abord, puis les suivantes) ; sinon, demande à l'agent de glisser ses photos dans la conversation.
- **Si Leboncoin affiche une vérification à faire** (puzzle, case « je ne suis pas un robot ») : montre la fenêtre à l'agent et demande-lui de la faire lui-même, puis réessaie une fois. **Ne tente jamais de passer une vérification, ne crée pas de compte, ne te connecte pas.**
- **Si l'extension n'a pas le droit de lire Leboncoin** (le texte de la page échoue avec un message sur l'accès au site) : donne le réglage à faire une seule fois : « Dans Chrome, sur leboncoin.fr, cliquez sur l'icône en forme de pièce de puzzle, puis sur Claude, choisissez “Sur www.leboncoin.fr”, rechargez la page et dites-moi “c'est fait”. » S'il répond « c'est fait », réessaie une fois.
- **C'est bloqué** si la page répond 403, affiche « DataDome », « Device Check », « accès refusé » ou reste blanche. Ne réessaie pas en boucle : passe au point 2.

**2. Sans navigateur, si Leboncoin bloque, ou si l'annonce est ailleurs** (SeLoger, site de l'agence…) : demande-lui de copier-coller le texte de son annonce (Cmd+A puis Cmd+C sur la page, Ctrl+A puis Ctrl+C sur Windows) et de glisser ses photos dans la conversation, ou d'envoyer 2 ou 3 captures d'écran. N'ouvre pas les autres portails.

Dans l'annonce, relève : le titre, le prix et les honoraires, la surface, les pièces, l'étage, le texte complet, les classes DPE et GES, l'estimation des dépenses d'énergie, les charges et le nombre de lots si c'est une copropriété, le nombre de photos et la première photo. La date de mise en ligne n'apparaît pas sur Leboncoin : prends la durée que donne l'agent.

- **Ne recopie que ce que tu lis.** Une information absente reste absente : tu la signales, tu ne la devines pas.
- Si les photos de l'agent et celles de l'annonce diffèrent, dis-le.

## Étape 3 : lancer l'analyse du prix

Le programme est dans le dossier du skill. Lance-le avec Python 3, en remplaçant `DOSSIER` par le chemin de ce dossier :

```bash
python3 DOSSIER/scripts/comparables.py --adresse "14 rue Ferrandière 69002 Lyon" --type appartement \
  --surface 68 --pieces 3 --prix 379800 --prix-affiche 395000 --json analyse.json
```

- `--prix` : le prix à comparer aux ventes (étape 1) ; `--prix-affiche` : le prix de l'annonce.
- Si `python3` n'existe pas (Windows), essaie `py` puis `python`. S'il n'y a pas de Python du tout, dis à l'agent qu'il faut l'installer une fois et propose de le faire pour lui (sur Windows : `winget install Python.Python.3.12`, puis rouvrir l'application ; sur Mac, la fenêtre « outils de développement » qui s'ouvre au premier lancement l'installe : il clique sur « Installer »).
- Le programme part du quartier : les ventes de même type, de surface proche (± 25 %), à moins de 500 m, sur les 12 derniers mois connus. Il n'élargit que s'il en trouve moins de 8. Les chiffres de la conversation et ceux du dossier sont donc les mêmes. La première analyse dans une grande ville peut prendre une minute ; préviens l'agent si ça dure.
- Le résultat se termine par **« Recherche Leboncoin réglée sur le bien : [lien] »** : la recherche des biens en face du sien (étape 3 bis).
- **Garde `analyse.json`** pour le dossier.

## Étape 3 bis : la concurrence sur Leboncoin

Pour savoir si le prix bloque, il faut voir ce que l'acheteur voit **en face**. Fais-le **avant le dossier**, comme pour l'annonce de l'agent :
- Ouvre le lien « Recherche Leboncoin réglée sur le bien » dans le Chrome de l'agent, sans changer les filtres, et enregistre le texte de la page dans `annonces-page1.txt`. Garde chaque annonce entière, chiffres et mots tels quels (la ligne « Prix: … € » avec « Baisse de prix » si elle y est, la ligne « Appartement · 3 pièces · 65m² · Étage 2/4 », « Classe énergie … », « Bien neuf », « Située à … »), et la ligne « … annonces » du haut.
- Si la page annonce plus d'annonces qu'elle n'en montre, ouvre `&page=2`, `&page=3` : **3 pages au plus**. Ne clique pas sur les annonces une par une.
- **Retire l'annonce de l'agent lui-même** si elle y figure (même prix, même surface).
- **Si la recherche donne moins de 3 biens comparables** (hors l'annonce de l'agent), ce qui arrive souvent dans un village : ouvre le lien « Recherche Leboncoin élargie » (10 km autour, une pièce de plus ou de moins) et lis-la de la même façon (`annonces-elargie-page1.txt`…). Vérifie en haut de la page que la recherche porte bien sur la commune « + 10 km » ; sinon, règle le rayon à 10 km dans le filtre de localisation, sans toucher aux autres filtres. Garde les pages de la première recherche avec celles de la recherche élargie dans `--page-annonces` (les doublons sont écartés). **Dis toujours pourquoi tu as élargi**, en une phrase, à l'agent et dans `infos.json` (`concurrence_elargie`, voir l'étape 8) : par exemple « Aucune maison comparable en vente à Prasville même : recherche élargie à 10 km autour, de 6 à 8 pièces. » Ne va pas au-delà de 10 km.
- Relance l'analyse avec `--page-annonces annonces-page1.txt annonces-page2.txt …`.
- **Si c'est bloqué**, donne la solution avant le dossier, dans un message court : ouvrir le lien, Cmd+A puis Cmd+C, coller la page ici ; ou répondre « sans », et tu fais le dossier sans la concurrence. Quand il colle la page, enregistre-la telle quelle dans `annonces-page1.txt` et relance avec `--page-annonces`.

Le programme garde l'ancien du même type et de surface proche, et écarte le neuf, les autres types et les doublons. Les **baisses de prix** sont indiquées : ce sont les biens qui ne partent pas. La comparaison se fait **par quartier** (Leboncoin ne donne pas la rue) : dis « dans le quartier », jamais « à 200 m ».

Selon ce que répond le programme :

| Code de sortie | Ce qui se passe | Ce que tu fais |
|---|---|---|
| 0 | Analyse faite | Étape 4 |
| 2 | Alsace-Moselle ou Mayotte, absentes de DVF | Explique-le et demande les ventes que l'agent connaît |
| 3 | Pas d'accès à internet ici | Marche à suivre ci-dessous |
| 4 | Adresse introuvable | Demande l'adresse exacte |
| 0 mais « Aucune vente comparable » | Rien de comparable publié | Dis-le et demande les ventes qu'il connaît |

**Quand il n'y a pas internet (code 3)** : vérifier que l'ordinateur est connecté, puis refaire la demande. Si un pare-feu d'entreprise bloque, il faut autoriser `data.geopf.fr`, `www.data.gouv.fr` et `tabular-api.data.gouv.fr` (et `data-api.ecb.europa.eu` pour la page sur le crédit). En attendant, il peut te donner les ventes qu'il connaît. Ne fais jamais l'analyse de tête.

**Les ventes les plus récentes.** Si le résultat contient l'alerte « Ventes publiées après le … inaccessibles d'ici », dis-le en une phrase : « Les ventes publiées s'arrêtent au [date] ; si vous en connaissez de plus récentes autour du bien, donnez-les-moi. » L'analyse reste valable.

**Quand l'agent donne ses propres ventes signées**, recopie-les dans un CSV `date;adresse;surface;pieces;prix` et lance le programme avec `--ventes ventes.csv` (prix d'acte, hors honoraires de l'acquéreur, sauf indication contraire : signale cette hypothèse).

Le détail sur les données est dans `references/dvf.md`.

## Étape 4 : lire le résultat sans le trahir

- **La valeur vient des ventes signées, jamais des annonces.** Avec 8 ventes ou plus, la fourchette est la moitié centrale des ventes ; avec moins, elle va du prix au m² le plus bas au plus haut des ventes, appliqué à la surface du bien : ne la présente jamais comme « de la vente la moins chère à la plus chère », car les surfaces diffèrent.
- **Place le bien dans la fourchette avec des mots**, d'après ce que tu sais du bien :
  - plutôt dans le haut : rénové, extérieur, étage élevé avec ascenseur, vue, parking ;
  - plutôt dans le bas : travaux, rez-de-chaussée sombre, DPE E, F ou G (d'autant plus que la lettre est basse), étage sans ascenseur, nuisances ;
  - un atout ne gomme pas un gros défaut : une toiture refaite ne compense pas une cuisine et une salle de bain à reprendre avec un DPE E ;
  - n'invente jamais de correction chiffrée (« −5 % pour le DPE ») et ne compte pas un défaut deux fois.
- **Le prix est-il le problème ?** Compare le prix (net vendeur ou affiché, selon les honoraires) à la **valeur du milieu** des ventes signées, pas seulement à la fourchette :
  - au niveau du milieu ou en dessous : le prix n'est pas le problème ;
  - au-dessus du milieu, le prix pèse, d'autant plus qu'il approche du haut de la fourchette ou le dépasse, et que les visites ne débouchent pas sur une offre : c'est le cas habituel d'un bien qui ne se vend pas ;
  - seul un bien nettement mieux que les ventes autour (rénové, extérieur, vue, étage avec ascenseur) justifie le haut de la fourchette : dis-le alors, et cherche aussi du côté de l'annonce et des photos ;
  - avec la concurrence, regarde aussi où il se place face aux annonces qui lui ressemblent le plus : un bien plus cher au m² que la plupart d'entre elles est celui que les acheteurs écartent.
- **La concurrence** : les annonces plus chères que les ventes signées, surtout celles déjà baissées, sont celles qui ne partent pas. L'écart entre prix demandés et prix signés est « l'écart habituel dans le secteur ».
- **La tendance**, honnêtement : une baisse depuis le plus haut est un argument ; une remontée ne se cache pas. « Fragile » = peu de ventes.
- **Les ventes marquées en « Remarque »** sont atypiques : pas devant le vendeur sans explication. Une vente identique au bien peut être une vente précédente du bien lui-même : signale-le.
- **Le DPE du bien.** S'il est chauffé à l'électricité et que son DPE date d'avant 2026, dis à l'agent en une phrase que le calcul a changé au 1er janvier 2026 en faveur de l'électricité : le vendeur peut télécharger une attestation à jour sur l'Observatoire DPE de l'ADEME, et le bien gagne souvent une classe, ce qui change l'annonce. Ne promets jamais de classe précise.
- Dis une fois jusqu'à quelle date vont les ventes publiées.

## Étape 5 : ce que tu rends à l'agent

Dans cet ordre, avec des titres courts. Écris toujours « net vendeur » ou « honoraires inclus » à côté d'un montant.

**La réponse se lit vite** : chaque partie tient en quelques lignes, et l'ensemble, hors annonce réécrite et photos, en moins de 4 000 caractères. **Si l'agent a demandé une chose précise** (seulement le message pour le vendeur, seulement « mon prix est-il trop haut ? »), donne-la en premier, puis le reste en plus bref.

1. **Pourquoi il ne se vend pas**, en trois parties courtes :
   - **Le prix**, chiffres à l'appui : l'écart avec les ventes signées, et avec la concurrence. Verdict clair : « le prix bloque » ou « le prix n'est pas le problème ».
   - **L'annonce** : titre, texte, informations qui manquent, prix juste au-dessus d'un seuil de recherche. Des observations à vérifier.
   - **Les photos et les visites** : la première photo, la lumière, le nombre, l'ordre ; ce qui revient dans les retours des visiteurs et ce que ça suggère. **Si les photos sont de mauvaise qualité** (sombres, floues, de travers, prises au téléphone de trop près, pièces en désordre), dis-le franchement, en premier dans cette partie : c'est souvent la première raison pour laquelle une annonce n'attire pas.
   Sans annonce ni photos, dis-le en une phrase et demande-les pour aller plus loin.
2. **Les repères pour choisir le prix**, si le prix bloque. **Ne choisis jamais le prix à la place de l'agent** : c'est lui qui le fixe avec son vendeur. Donne-lui seulement les repères : le prix du milieu des ventes signées et la fourchette (net vendeur et honoraires inclus), où le bien se place dedans, les seuils de recherche des acheteurs (250 000 €, 300 000 €…), et le conseil d'une seule baisse franche plutôt que plusieurs petites. Le prix qu'il choisira, il pourra le vérifier face aux ventes montrées : si la plupart sont moins chères au m² que lui, il reste trop haut.
3. **Les ventes à montrer au vendeur** : 3 à 5, rue sans numéro, jamais « dans votre immeuble », et une ou deux annonces concurrentes parlantes (une déjà baissée, par exemple). Avant de donner un argument, vérifie qu'il ne se retourne pas contre l'agent : compare toujours au m² quand les surfaces diffèrent (« elles sont plus petites » pousse le vendeur à demander plus, puisque son bien est plus grand).
4. **À préparer avant le rendez-vous** (3 lignes) : rappeler 3 ou 4 visiteurs (« Qu'est-ce qui vous a fait renoncer ? », « À quel prix auriez-vous fait une offre ? »), sortir les chiffres de l'annonce (vues, contacts), avoir l'avenant au mandat prêt.
5. **Le SMS pour obtenir le rendez-vous** : au vous, sans reproche, appuyé sur un fait simple et sur les ventes signées, **sans annoncer le nouveau prix** (un chiffre envoyé par écrit se fait refuser sans discussion), avec une proposition de rendez-vous concrète. Par exemple :
   > Bonjour Madame Martin, votre appartement est en ligne depuis cinq mois et les visites ne débouchent pas sur une offre. J'ai regardé les ventes réellement signées dans votre quartier ces derniers mois : elles éclairent beaucoup ce qui bloque. Je voudrais vous les montrer et réfléchir avec vous à la suite. Seriez-vous disponible jeudi ou vendredi en fin de journée ?
6. **La trame du rendez-vous** : les faits (durée, visites, ce qu'ont dit les visiteurs rappelés) ; les ventes signées et les biens en face, dossier sur la table ; ce que vivent les acheteurs (ils comparent tout, un bien trop cher fait vendre les autres) ; la nouvelle annonce et les nouvelles photos ; la décision. **Si c'est non**, une règle écrite et datée, avec une **date butoir que tu calcules** et le prix **laissé en blanc** pour l'agent : « On garde votre prix jusqu'au 25 janvier ; sans offre à cette date, on passe à …… € », suivi de « (le prix que vous aurez fixé ensemble pendant le rendez-vous) ». Compte trois semaines utiles, hors fêtes de fin d'année ou mois d'août. N'écris jamais de montant à la place des pointillés.
7. **L'annonce réécrite** (étape 6).
8. **Les photos** (étape 7).
9. **Les deux documents** (étape 8) : le dossier à imprimer pour le vendeur et le rapport complet pour l'agent, puis sa fiche à recopier si c'est le premier dossier de la conversation.

**Si le prix n'est pas le problème** (au niveau de la valeur du milieu ou en dessous, voir l'étape 4), dis-le franchement : les ventes ne justifient pas de baisse. Saute les points 2, 5 et la partie prix de la trame. Concentre-toi sur l'annonce, les photos, la diffusion et les conditions de visite, avec deux ou trois pistes concrètes, et donne les ventes qui confirment le prix.

## Étape 6 : l'annonce réécrite

Rends un **titre** et un **texte** prêts à coller. Enregistre-les aussi dans `annonce-reecrite.txt`, dans le dossier de travail de l'agent.

- **Rien d'inventé.** Chaque atout vient de l'annonce, des photos ou de ce que l'agent t'a dit. Pas de « rare », « exceptionnel », « coup de cœur assuré » sans fait derrière.
- **Le titre** : court (il doit tenir sur une ligne de téléphone), le type de bien, la surface ou les pièces, et l'atout le plus fort (« T3 traversant avec balcon, proche tram »).
- **Le texte** : l'atout le plus fort dès la première phrase, puis la visite pièce par pièce en phrases courtes, les informations pratiques (étage, ascenseur, exposition, chauffage, stationnement, cave), le quartier seulement avec ce que l'agent t'a dit. Pas d'abréviations (« séj. », « SdB »).
- **Les mentions obligatoires, gardées telles qu'elles figurent dans l'annonce d'origine** : le prix honoraires inclus, le montant des honoraires et qui les paie (en pourcentage du prix hors honoraires s'ils sont à la charge de l'acquéreur), les classes DPE et GES, l'estimation des dépenses annuelles d'énergie, la mention « logement à consommation énergétique excessive » pour un DPE F ou G, et pour une copropriété le nombre de lots, les charges annuelles et toute procédure en cours, ainsi que le renvoi vers Géorisques. **Si l'une manque dans l'annonce d'origine, ne l'invente pas** : signale-la à l'agent entre crochets, à compléter.
- **Le prix** : si l'agent doit d'abord le faire accepter, écris « [nouveau prix après accord du vendeur] » au lieu d'un chiffre.

## Étape 7 : les photos

- **Le nouvel ordre** : en premier, la photo la plus lumineuse et la plus large (la pièce de vie, ou la façade et le jardin pour une maison) ; puis la pièce de vie, la cuisine, les chambres, la salle de bain, l'extérieur, la vue. Cite chaque photo par ce qu'elle montre.
- **Les photos à refaire**, chacune avec la raison et le geste : sombre (en plein jour, toutes les lumières allumées), de travers (horizontales droites), prise trop près (dans un angle de la pièce, à hauteur de poitrine), pièce encombrée (ranger, ouvrir les volets), floue ou avec reflets.
- **Les photos qui manquent** : une pièce sans photo, l'extérieur, la vue, le plan.
- **La photo de l'agent ou de l'équipe, et le logo de l'agence** : ne conseille jamais de les retirer. Ils rassurent l'acheteur et montrent qui vend : conseille seulement de les mettre en dernière position.
- **Pour le rapport de l'agent**, note chaque photo dans l'ordre de l'annonce : ce qu'elle montre, « à garder », « à refaire » ou « à déplacer », et le geste à faire.
- **Ne crée, ne modifie ni ne meuble jamais une photo**, même si on te le demande : une photo retouchée trompe l'acheteur et se retourne contre l'agent à la visite.

## Étape 8 : les deux documents

Deux PDF, aux nom et couleurs de l'agent :
- **« Point sur la vente », pour le vendeur**, à imprimer et poser sur la table. Le programme le met en page tout seul : la couverture ; le bien, avec sa durée en vente, ses visites, ses offres et son prix affiché ; **son prix face au marché** (son prix au m² à côté du prix du milieu des ventes signées et des biens en vente, combien de ventes se sont faites moins cher, combien de biens en face ont déjà baissé) ; les ventes signées ; la concurrence ; le marché du quartier ; **le crédit des acheteurs** (le taux moyen des crédits immobiliers sur 13 mois, et ce que coûte son bien par mois à un acheteur aujourd'hui) ; **ce qui plaît, ce qui freine**, avec ce qu'ont dit les visiteurs ; le quartier et la ville ; la liste de toutes les ventes du quartier ; la page contact. **Il ne contient aucune recommandation de prix** : ni fourchette, ni valeur, ni nouveau prix. Le vendeur voit les faits ; l'agent parle du prix.
- **« Rapport complet », pour l'agent seul**, à ne pas remettre au vendeur : le verdict, les chiffres (y compris la valeur du milieu et la fourchette), pourquoi la recherche a été élargie s'il y a lieu, puis tout ton travail : le prix, les points positifs et négatifs, l'annonce, les photos une par une, le message, le rendez-vous.

1. Écris `infos.json` :

```json
{"agent": {"nom": "Julie Martin", "agence": "Agence du Centre", "telephone": "06 12 34 56 78",
           "email": "julie.martin@agence.fr", "logo": "/chemin/du/logo.png", "photo": "/chemin/de/la/photo.jpg",
           "couleur": "#1F4D45", "titre": "Conseillère immobilier",
           "adresse_agence": "26 rue des Trois Cailloux, 80000 Amiens", "site": "www.agenceducentre.fr"},
 "document": "vente",
 "vendeur": "Madame Martin",
 "bien": {"adresse": "14 rue Ferrandière, 69002 Lyon", "chambres": 2, "etage": "3e étage", "dpe": "E",
          "atouts": ["Pièce de vie lumineuse"], "points": ["3e étage sans ascenseur"]},
 "concurrence_elargie": null,
 "estimation": {"afficher": false},
 "ventes_du_dossier": [],
 "en_vente": {"prix_affiche": 395000, "honoraires": "à la charge de l'acquéreur (4 %)",
              "en_ligne_depuis": "5 mois", "visites": 11, "offres": 0,
              "retours": ["Trop cher pour les travaux à faire", "La lumière plaît beaucoup"]}}
```

   - `document` : toujours `"vente"` dans cet outil : la couverture dit « Point sur la vente ».
   - `vendeur` : comme l'agent l'a écrit ; sinon `null`.
   - `atouts` et `points` : ce qui plaît et ce qui freine, en mots courts et neutres, tirés de l'annonce, des photos et des visites : le vendeur va les lire (« 3e étage sans ascenseur », jamais « vétuste »). 4 à 6 de chaque côté au plus.
   - `retours` : ce qu'ont dit les visiteurs, tel que l'agent te l'a rapporté, en phrases courtes et polies. Rien d'inventé : sans retours, `[]`.
   - `concurrence_elargie` : la phrase qui dit pourquoi la recherche Leboncoin a été élargie (étape 3 bis) ; sinon `null`.
   - `en_vente` : ce que tu sais de la mise en vente (prix affiché, honoraires, durée, visites, offres).
   - `estimation` : toujours `{"afficher": false}` ici : le nouveau prix se discute de vive voix.
   - `ventes_du_dossier` : vide, sauf si l'agent veut des ventes précises (date et prix exacts tirés de `analyse.json`).
   - `logo` et `photo` : les chemins des images envoyées par l'agent. Aucune photo du bien dans le dossier.
2. Lance :

```bash
python3 DOSSIER/scripts/dossier.py --analyse analyse.json --infos infos.json --sortie "Point sur la vente - Rue Ferrandiere.pdf" \
  --liste "Ventes du quartier - Rue Ferrandiere.csv"
```

   Une minute la première fois dans un quartier (plans, lieux, INSEE), quelques secondes ensuite. Mets le PDF, le fichier des ventes et `annonce-reecrite.txt` dans le dossier de travail de l'agent, et donne-lui les chemins. Code 1 : une information de la fiche manque, demande-la. Code 2 : aucune vente comparable, pas de dossier. Les lignes « Attention : » disent ce qui a été laissé de côté : répète-les en une phrase.
3. Écris `rapport.json`, avec tout ce que tu as rendu à l'agent à l'étape 5, en entier (la réponse dans la conversation reste courte ; le rapport, lui, est complet) :

```json
{"verdict": "Le prix bloque : 299 000 €, c'est 27 % au-dessus du prix du milieu des ventes signées autour.",
 "sections": [
  {"titre": "Le prix", "blocs": ["Un paragraphe.", {"puces": ["Rue de Chartres : 205 m², 210 000 € (1 020 €/m²), novembre 2024"]},
                                {"sous_titre": "Les repères pour choisir votre prix"},
                                {"puces": ["Prix du milieu des ventes signées : 236 000 € (1 090 €/m²)", "Seuil de recherche des acheteurs : 250 000 €"]},
                                "Le prix, c'est vous qui le fixez avec votre vendeur : une seule baisse franche vaut mieux que plusieurs petites."]},
  {"titre": "Points positifs et points négatifs", "blocs": [{"plus": ["Terrain de 1 080 m²"], "moins": ["Cuisine à refaire"]}]},
  {"titre": "L'annonce", "blocs": ["Ce qui ne va pas.", {"citation": "Le titre et le texte réécrits"}]},
  {"titre": "Les photos", "blocs": [{"tableau": {"colonnes": ["Photo", "Verdict", "Ce qu'il faut faire"],
                                              "lignes": [["1. Façade", "à garder", "Rien : lumineuse, bien cadrée"]]}}]},
  {"titre": "Le message à Madame Martin", "blocs": [{"citation": "Bonjour Madame Martin, …"}]},
  {"titre": "Le rendez-vous", "blocs": [{"puces": ["Les faits…", "Le dossier sur la table…"]}, "Si elle refuse : …"]},
  {"titre": "Avant le rendez-vous", "blocs": [{"puces": ["Rappeler 3 visiteurs…"]}]}]}
```

   Les points positifs et négatifs du rapport peuvent être plus francs que ceux du dossier, mais toujours tirés de l'annonce, des photos, des visites ou des chiffres. Puis lance :

```bash
python3 DOSSIER/scripts/rapport.py --analyse analyse.json --infos infos.json --rapport rapport.json \
  --sortie "Rapport complet - Rue Ferrandiere.pdf"
```

4. Donne les deux avec une phrase chacun : « Voici votre dossier : posez-le sur la table pendant le rendez-vous. Il montre les faits ; c'est vous qui parlez du prix. » et « Voici votre rapport complet : il est pour vous, ne le remettez pas au vendeur. » Joins le fichier des ventes du quartier (il s'ouvre avec Excel), pour le vendeur qui voudrait la liste complète.

## Ce qu'il ne faut pas faire
- Tirer la valeur du bien des annonces, ou citer un prix au m² de mémoire.
- Affirmer la cause d'une vente bloquée sans l'avoir vue : hors du prix, ce sont des observations à vérifier.
- Inventer un atout, une mention obligatoire ou une information absente de l'annonce.
- Créer, retoucher ou meubler une photo.
- Annoncer le nouveau prix par écrit au vendeur.
- Choisir le prix à la place de l'agent, dans la conversation comme dans le rapport : des repères, jamais « le prix à proposer : … € ». Dans la règle datée, le prix reste en pointillés.
- Promettre un délai de vente ou un nombre d'offres.
- Mettre un prix, une fourchette ou une valeur dans le dossier, ou le modifier à la main.
- Montrer le numéro exact des biens vendus, ou dire « dans votre immeuble ».
- Lire d'autres pages que l'annonce de l'agent et la recherche Leboncoin du programme, lire plus de 3 pages de recherche, ouvrir les annonces concurrentes une par une, ou passer une vérification anti-robot à la place de l'agent.
- Recopier dans le dossier les photos, les textes des annonces concurrentes ou les noms des agences concurrentes.
- Mettre la valeur ou la fourchette ailleurs que dans le rapport de l'agent.
- Conseiller de retirer la photo de l'agent, de l'équipe ou le logo de l'agence.
- Élargir la recherche Leboncoin au-delà de 10 km, ou sans le dire.
