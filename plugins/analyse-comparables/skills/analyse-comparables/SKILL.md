---
name: analyse-comparables
description: "À utiliser dès qu'un agent immobilier parle d'estimation, de rendez-vous d'estimation ou de vérifier un prix : ventes signées autour, prix conseillé, dossier PDF pour le vendeur."
---

# Analyse des comparables

*Gamax Academy, version 6.5.0. Fait pour Claude Code (l'onglet « Code » de l'application Claude, sur l'ordinateur de l'agent), avec Python 3 et internet. Les ventes signées vont jusqu'à la dernière publication de l'État (environ 6 mois de retard). Pour les annonces en cours, Claude ouvre lui-même la recherche Leboncoin dans le navigateur ; si Leboncoin bloque, l'agent copie-colle la page.*

Ce skill prépare le **rendez-vous d'estimation** d'un agent immobilier. L'agent arrive chez le vendeur avec les ventes vraiment signées autour de chez lui et la concurrence que verront ses acheteurs, et il pose sur la table un **avis de valeur imprimé** à son nom : le bien, le quartier, la ville, les ventes signées, la concurrence. Le prix, c'est lui qui l'annonce, de vive voix, au bon moment, sauf s'il veut la fourchette imprimée. Le skill sert aussi à vérifier un prix avant de signer un mandat.

Sa force, c'est qu'il ne devine rien. Chaque prix que tu cites vient du programme `scripts/comparables.py`, des ventes données par l'agent ou des annonces qu'il t'a montrées. Si un chiffre n'est pas dans le résultat, tu ne l'avances pas. Un vendeur conteste une estimation, il conteste beaucoup moins une vente signée dans sa rue, et l'agent perd tout crédit au premier chiffre inventé.

L'agent garde toujours le dernier mot sur le prix : tu prépares, il décide.

Utilise ce skill dès le premier message, même court (« Prépare mon rendez-vous d'estimation »), et suis-le avant de répondre. Ne cherche pas le rendez-vous, le bien ou le vendeur dans l'agenda, les e-mails ou les autres outils de l'agent : c'est à lui de te donner ce qu'il faut, en commençant par sa fiche.

## Comment parler à l'agent

- Il est sur le terrain, entre deux rendez-vous : phrases courtes, chiffres arrondis, l'essentiel d'abord. Une réponse qui tient sur un écran de téléphone vaut mieux qu'un dossier de dix pages.
- Pas de vocabulaire de statisticien. Dis « le prix du milieu » plutôt que « la médiane », et « la moitié des ventes se situe entre … et … » plutôt que « l'écart interquartile ».
- Tutoie-le s'il te tutoie, vouvoie-le sinon. Tout ce qui est destiné au vendeur est au vous.

## Si l'agent demande comment t'utiliser

Quand l'agent découvre le skill (« comment ça marche ? », « je fais quoi ? », un premier message vague), présente-lui les usages en quelques lignes, sans jargon, avec pour chacun la phrase à te dire :

1. **Préparer un rendez-vous d'estimation**, avec le dossier à imprimer pour le vendeur : « Prépare mon rendez-vous d'estimation : [type], [surface] m², [pièces] pièces, au [adresse]. Points forts : […]. Défauts : […]. Ma fiche : [nom], [agence], [téléphone], couleur [code]. » (logo joint)
2. **Vérifier un prix** avant de signer un mandat : « Ce prix tient-il la route ? [prix] pour [type], [surface] m², au [adresse]. »
3. **La concurrence** : tu ouvres toi-même la recherche Leboncoin réglée sur son bien et tu ajoutes au dossier la page des biens en vente en face. Sans navigateur, il copie-colle la page de résultats (ou t'envoie une capture de SeLoger ou Moteur Immo).

Termine en lui proposant de commencer par un de ses biens.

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

## Étape 1 : comprendre ce que veut l'agent

Deux cas, souvent clairs dès son premier message :
1. **Une estimation** : le bien n'est pas encore en vente. Il veut le bon prix de mise en vente, de quoi convaincre le vendeur et le dossier à poser sur la table. C'est le cas par défaut.
2. **Une vérification** : « ce prix tient-il la route ? », avant de signer un mandat ou pour répondre à un vendeur.

**Si le bien est déjà en vente et ne part pas**, fais la vérification du prix, puis dis-lui en une phrase que l'outil « Vendez enfin les biens qui ne se vendent pas » de la boîte à outils va plus loin : ce qui bloque dans l'annonce et les photos, l'annonce réécrite, le message et le rendez-vous avec le vendeur.

## Étape 2 : rassembler les informations

Il te faut : **l'adresse** (numéro, rue, ville), **appartement ou maison**, **la surface habitable** (loi Carrez pour un appartement) et **le nombre de pièces**. Utile en plus : les points forts et les défauts (étage et ascenseur, extérieur, état et travaux, DPE, vue, stationnement, nuisances), le nombre de chambres, le prix que le vendeur a en tête, et **le nom du vendeur** (« Madame Dupont ») : il figure sur la couverture de l'avis de valeur.

Dans le même message, demande-lui s'il veut **la fourchette de prix imprimée** dans l'avis de valeur (« Voulez-vous que la fourchette figure dans le dossier, ou préférez-vous l'annoncer de vive voix ? »). Par défaut, elle n'y est pas.

Demande en **un seul message** ce qui manque sur le bien, et seulement ce qui manque. La fiche de l'agent vient avant (voir plus haut).

**Les annonces en cours ne sont jamais une question au départ** : tu vas les chercher à l'étape 3 bis (navigateur), ou tu proposes le copier-coller en une ligne à la fin. Si l'agent envoie de lui-même une page copiée ou une capture, sers-t'en directement.

**Quel prix comparer aux ventes signées.** Le prix d'une vente DVF est le prix inscrit dans l'acte, hors frais de notaire.
- Honoraires à la charge de l'acquéreur : ils n'y figurent en général pas, compare avec le **net vendeur**.
- Honoraires à la charge du vendeur : le prix de l'acte les comprend, compare avec le **prix affiché**.
- Net vendeur = prix affiché − honoraires (en montant), ou prix affiché ÷ (1 + taux) si le pourcentage est donné. En France, ce pourcentage s'affiche par rapport au prix hors honoraires. Dis en une ligne le calcul que tu as fait.

## Étape 3 : lancer l'analyse

Le programme est dans le dossier du skill. Lance-le avec Python 3, en remplaçant `DOSSIER` par le chemin de ce dossier :

```bash
python3 DOSSIER/scripts/comparables.py --adresse "8 rue Sainte-Catherine 33000 Bordeaux" \
  --type appartement --surface 52 --pieces 2 --json analyse.json
```

- **Sans `--prix`**, c'est une estimation. Avec `--prix`, le programme compare ce prix aux ventes (voir l'étape 2), et `--prix-affiche` sert à l'affichage.
- **Avec `--page-annonces page1.txt [page2.txt]`**, il lit le texte de pages de résultats Leboncoin et ajoute la concurrence (étape 3 bis). **Avec `--annonces annonces.csv`**, il lit des annonces recopiées d'une capture (voir plus bas).
- Le résultat se termine par **« Recherche Leboncoin réglée sur le bien : [lien] »** : ancien seulement, même type, surface ± 25 %, même nombre de pièces, dans la commune.
- Si `python3` n'existe pas (Windows), essaie `py` puis `python`. S'il n'y a pas de Python du tout, dis à l'agent qu'il faut l'installer une fois et propose de le faire pour lui (sur Windows : `winget install Python.Python.3.12`, puis rouvrir l'application ; sur Mac, la fenêtre « outils de développement » qui s'ouvre au premier lancement l'installe : il clique sur « Installer »).
- Le tableau liste 15 ventes. S'il en retient davantage, ajoute `--lignes 40` pour les voir toutes avant de choisir.
- Le programme part du quartier : les ventes de même type, de surface proche (± 25 %), à moins de 500 m, sur les 12 derniers mois connus. Il n'élargit la distance ou la période que s'il en trouve moins de 8. Les chiffres de la conversation et ceux du dossier sont donc les mêmes.
- Il prend les ventes de la commune, et des communes voisines quand il doit élargir. La première analyse dans une grande ville peut prendre une minute, le temps de télécharger les ventes ; les suivantes, dans la même commune, prennent quelques secondes. Préviens l'agent si ça dure.
- **Garde `analyse.json`** : le dossier se fabrique à partir de ce fichier.

## Étape 3 bis : la concurrence sur Leboncoin

**Toujours avant de fabriquer l'avis de valeur**, pour qu'il sorte du premier coup avec la page concurrence. Tu essaies d'abord de regarder toi-même ; si ça ne marche pas, tu donnes tout de suite la solution à l'agent.

**1. Tu regardes toi-même**, si tu as un navigateur :
- **Prends en priorité le Chrome de l'agent** : les outils dont le nom contient `claude-in-chrome` (ouvrir la page avec `navigate`, lire son texte avec `get_page_text`). C'est son navigateur habituel, Leboncoin le laisse passer plus facilement. Sinon, le navigateur de l'application. **N'utilise jamais un navigateur sans écran** (outils de test, `curl`, navigateurs automatiques lancés en ligne de commande) : Leboncoin les bloque toujours.
- Dis-le en une ligne : « Je regarde les annonces en vente autour de votre bien sur Leboncoin. »
- Ouvre le lien « Recherche Leboncoin réglée sur le bien » donné par le programme, sans changer les filtres, attends quelques secondes, puis récupère **le texte de la page**.
- **Si Leboncoin affiche une vérification à faire** (puzzle, case « je ne suis pas un robot ») : montre la fenêtre à l'agent et demande-lui de la faire lui-même, puis réessaie une fois. **Ne tente jamais de passer une vérification, ne crée pas de compte, ne te connecte pas.**
- **Si l'extension n'a pas le droit de lire Leboncoin** (le texte de la page échoue avec un message sur l'accès au site) : la page s'est ouverte, il ne manque qu'un réglage, à faire une seule fois. Donne-le à l'agent avec la solution du point 2 : « Pour que je lise Leboncoin moi-même la prochaine fois : dans Chrome, sur leboncoin.fr, cliquez sur l'icône en forme de pièce de puzzle, puis sur Claude, choisissez “Sur www.leboncoin.fr”, rechargez la page et dites-moi “c'est fait”. » S'il répond « c'est fait », réessaie une fois.
- **C'est bloqué** si la page répond 403, affiche « DataDome », « Device Check », « accès refusé », reste blanche, ou si son texte n'a aucune ligne « Prix: … € ». Ne réessaie pas en boucle : passe au point 2.
- **Si ça marche** : enregistre le texte de la page dans `annonces-page1.txt`. Tu peux laisser de côté les menus, publicités et pieds de page, mais **garde chaque annonce entière, chiffres et mots tels quels** : la ligne « Prix: … € » (avec « Baisse de prix » si elle y est), la ligne « Appartement · 3 pièces · 65m² · Étage 2/4 », « Vendeur professionnel. », « Classe énergie … », les extérieurs, « Bien neuf » et « Située à … ». Garde aussi la ligne « … annonces » du haut de la page.
- **Tourne les pages.** Si la page annonce plus d'annonces qu'elle n'en montre, ouvre les pages suivantes en ajoutant `&page=2`, `&page=3`… au lien, et enregistre chacune dans `annonces-page2.txt`, `annonces-page3.txt`… **3 pages au plus** (environ 100 annonces) : c'est assez pour un prix du milieu solide, et l'agent n'attend pas trop. Arrête-toi avant si une page n'a plus d'annonce ou si Leboncoin bloque (garde alors ce que tu as déjà lu). Ne clique pas sur les annonces une par une.
- Relance l'analyse avec toutes les pages : `--page-annonces annonces-page1.txt annonces-page2.txt …`, puis fais l'avis. Le résultat dit combien d'annonces ont été lues sur combien.

**2. Si tu n'as pas de navigateur ou si Leboncoin bloque**, donne tout de suite la solution, **avant de fabriquer l'avis**, dans un message court qui commence par l'essentiel des ventes signées (3 lignes) puis :

> Leboncoin ne me laisse pas lire la page moi-même. Pour ajouter les biens en vente en face du vôtre (10 secondes) :
> 1. Ouvrez ce lien : [lien]
> 2. Faites Cmd+A puis Cmd+C (Ctrl+A puis Ctrl+C sur Windows)
> 3. Collez-moi la page ici.
> Si vous préférez, répondez « sans » et je fais l'avis tout de suite, sans la concurrence.

N'emploie pas de mot technique (DataDome, 403, robot) avec l'agent. Quand il colle la page, enregistre-la telle quelle dans `annonces-page1.txt`, relance avec `--page-annonces`, puis fais l'avis et donne la réponse complète (étape 5). S'il répond « sans », fais l'avis sans concurrence.

Le programme garde l'ancien du même type et de surface proche, et écarte le neuf, les autres types et les doublons ; le résultat dit combien il en a lu, gardé et écarté. Leboncoin n'affiche pas depuis quand une annonce est en ligne : ne l'invente pas. Les **baisses de prix**, elles, sont indiquées : ce sont les biens qui ne partent pas. La comparaison se fait **par quartier** (Leboncoin ne donne pas la rue) : dis « dans le quartier », jamais « à 200 m ».

**La capture d'écran des annonces** (SeLoger, Moteur Immo, ou Leboncoin sur téléphone). Lis-la et recopie dans un fichier CSV les colonnes `adresse;surface;pieces;prix;en ligne depuis;baisse` : le quartier ou la rue, la surface, les pièces, le prix affiché, depuis quand l'annonce est en ligne (« 3 mois », « 12 jours » ou une date) et « oui » si une baisse de prix est indiquée.
- Ne recopie que ce que tu lis. Une information absente reste vide, tu ne la devines pas.
- Ne garde que les annonces comparables : même type de bien, même secteur, surface proche. Dis à l'agent combien tu en as écartées, et pourquoi.
- Ce sont des prix **demandés**, pas des ventes.

Selon ce que répond le programme :

| Code de sortie | Ce qui se passe | Ce que tu fais |
|---|---|---|
| 0 | Analyse faite | Étape 4 |
| 2 | Alsace-Moselle ou Mayotte, absentes de DVF | Explique-le en une phrase et demande à l'agent les ventes qu'il connaît (voir plus bas) |
| 3 | Pas d'accès à internet ici | Explique la marche à suivre (plus bas) |
| 4 | Adresse introuvable | Demande l'adresse exacte |
| 0 mais « Aucune vente comparable » | Rien de comparable publié | Dis-le et demande les ventes qu'il connaît |

**Quand il n'y a pas internet (code 3)**, dis-le simplement, et donne la marche à suivre selon l'endroit :
- **Dans l'onglet « Code » de l'application Claude** (le cas normal) : vérifier que l'ordinateur est connecté à internet, puis refaire la demande. Si un pare-feu d'entreprise bloque, il faut autoriser `data.geopf.fr`, `www.data.gouv.fr` et `tabular-api.data.gouv.fr` (et `data-api.ecb.europa.eu` pour la page sur le crédit).
- **Sur claude.ai, dans une conversation** : les ventes les plus récentes n'y sont pas joignables. Conseille d'utiliser l'onglet « Code » de l'application Claude (Claude Pro). À défaut : Réglages, puis Capacités, autoriser `data.geopf.fr`, `files.data.gouv.fr` et `geo-dvf.s3.sbg.io.cloud.ovh.net`, puis ouvrir une nouvelle conversation.

En attendant, il peut aussi te donner les ventes qu'il connaît. Ne fais jamais l'analyse de tête à la place du programme.

**Les ventes les plus récentes.** Si le résultat contient l'alerte « Ventes publiées après le … inaccessibles d'ici », dis-le en une phrase simple : « Les ventes publiées s'arrêtent au [date]. Si vous en connaissez de plus récentes autour du bien, donnez-les-moi, je les ajoute. » Ce n'est pas une panne : l'analyse est valable.

**Quand l'agent donne ses propres ventes signées** (texte collé, tableau, capture de son logiciel), recopie-les dans un CSV `date;adresse;surface;pieces;prix` (une date peut être donnée au mois, « mars 2025 ») et lance le programme avec `--ventes ventes.csv`. Considère qu'il s'agit de prix d'acte, hors honoraires de l'acquéreur, sauf si l'agent dit autre chose, et signale cette hypothèse. Si l'agent a déjà téléchargé des fichiers DVF de sa commune, passe-les avec `--fichiers`.

Le détail sur les données et la méthode est dans `references/dvf.md` : lis-le si l'agent pose une question sur la source, sur une vente qui l'étonne ou sur la méthode.

## Étape 4 : lire le résultat sans le trahir

- **La valeur vient des ventes signées, jamais des annonces.** Avec 8 ventes ou plus, la fourchette est la moitié centrale des ventes ; avec moins, elle va du prix au m² le plus bas au plus haut des ventes, appliqué à la surface du bien : ne la présente jamais comme « de la vente la moins chère à la plus chère », car les surfaces diffèrent. La **valeur du milieu** est au centre.
- **Place le bien dans la fourchette avec des mots**, à partir de ce que l'agent t'a dit.
  - Plutôt dans le haut : rénové, extérieur, étage élevé avec ascenseur, vue, parking.
  - Plutôt dans le bas : travaux, rez-de-chaussée sombre, DPE E, F ou G (d'autant plus que la lettre est basse), étage sans ascenseur, nuisances.
  - N'invente jamais de correction chiffrée du genre « +5 % pour le balcon » ou « −14 000 € pour le DPE ». Ces chiffres n'existent nulle part.
  - Ne compte pas un défaut deux fois.
- **La concurrence, telle qu'elle est.** Les annonces disent ce que voit l'acheteur aujourd'hui, pas ce qu'il paiera.
  - L'écart entre prix affichés et prix signés comprend les honoraires et la négociation. Présente-le comme « l'écart habituel entre ce qui est demandé et ce qui est signé dans le secteur ».
  - Les annonces plus chères que les ventes signées, et surtout celles en ligne depuis longtemps ou déjà baissées, sont celles qui ne partent pas. C'est l'argument le plus fort face au vendeur qui veut plus cher.
  - Si les annonces sont proches des ventes signées, la concurrence est sérieuse : pour se démarquer, le bien doit être bien placé face aux annonces qui lui ressemblent le plus.
- **La tendance, honnêtement.** Si les prix ont baissé depuis leur plus haut, c'est un argument : le vendeur a souvent en tête le prix d'il y a trois ans. S'ils remontent ou sont stables, ne dis pas que « le marché baisse ». Une variation marquée « fragile » repose sur peu de ventes : cite-la avec prudence.
- **Le décalage des données.** Les ventes publiées s'arrêtent à la date indiquée dans « À savoir ». Dis-le une fois. Les annonces, elles, sont d'aujourd'hui : c'est pour ça qu'elles complètent bien les ventes.
- **Les ventes marquées dans la colonne « Remarque »**, et celles nettement plus basses ou plus hautes que toutes les autres, sont atypiques : ne les montre pas au vendeur sans explication. **Une vente qui ressemble trait pour trait au bien** (même rue, même surface, mêmes pièces) peut être une vente précédente du bien lui-même : signale-le.
- **La fiabilité.** Si elle est « faible », présente le résultat comme un ordre de grandeur.
- **Le DPE du bien.** S'il est chauffé à l'électricité et que son DPE date d'avant 2026, dis à l'agent en une phrase que le calcul a changé au 1er janvier 2026 en faveur de l'électricité : le vendeur peut télécharger une attestation à jour sur l'Observatoire DPE de l'ADEME, et le bien gagne souvent une classe. Ne promets jamais de classe précise.

## Étape 5 : ce que tu rends à l'agent

Court, et dans l'ordre ci-dessous. **Si l'agent a demandé une chose précise** (seulement le prix, seulement « mon prix tient-il ? »), donne-la en premier, le reste en plus bref. Écris toujours « net vendeur » ou « honoraires inclus » à côté d'un montant.

### Pour une estimation
1. **L'essentiel** (5 lignes au plus) : le nombre de ventes signées retenues, la distance et la période ; la valeur d'après les ventes et la fourchette ; la tendance dans la commune ; la fiabilité et la date de la dernière vente connue.
2. **La concurrence en ce moment**, si l'agent a envoyé des annonces (4 lignes au plus) : combien de biens en face, à quels prix affichés, l'écart avec les ventes signées, et lesquels ne partent pas.
3. **Le prix de mise en vente à conseiller** : dans la fourchette des ventes signées, placé selon les points forts et les défauts, et face aux annonces qui ressemblent le plus au bien. Explique en une phrase pourquoi à cet endroit-là. Donne le net vendeur, et le prix affiché avec les honoraires si tu les connais. **Cale le prix affiché juste sous un seuil de recherche** (249 000 € plutôt que 252 000 €) : les acheteurs règlent leurs alertes sur des chiffres ronds. Ce prix reste dans la conversation : il n'apparaît pas dans le dossier. **Vérifie ce prix face aux ventes que tu montres** : si la plupart sont moins chères au m² que lui, ton prix est trop haut, ou tes ventes sont mal choisies.
4. **Les ventes à montrer au vendeur** : 3 à 5, les plus proches, récentes et ressemblantes, dont une plus chère que le milieu si elle existe. Ajoute une ou deux annonces concurrentes parlantes, celle qui ne part pas parce qu'elle est trop chère par exemple. Montre la **rue sans le numéro** : les règles d'usage des données DVF interdisent de chercher à identifier les personnes. Ne dis jamais « dans votre immeuble ».
5. **Les réponses au vendeur qui veut plus cher** (3 au plus, une phrase chacune, au vous), à partir de ce que l'analyse montre vraiment. Par exemple :
   - « J'ai vu plus cher sur internet » : ce sont des prix demandés, et ceux-là sont en ligne depuis des mois ;
   - « Une autre agence m'a dit plus » : un prix trop haut fait un bien qui ne se vend pas, puis une baisse qui se voit ;
   - « J'ai acheté plus cher, j'ai fait des travaux » : les acheteurs comparent avec ce qui se vend autour, pas avec le prix d'achat.
   Avant de donner un argument, vérifie qu'il ne se retourne pas contre l'agent : compare toujours au m² quand les surfaces diffèrent (« elles sont plus petites » pousse le vendeur à demander plus, puisque son bien est plus grand).
6. **Le dossier à imprimer** (étape 6), puis sa fiche à recopier si c'est le premier dossier de la conversation.
7. **Si l'agent a répondu « sans » aux annonces**, rappelle en une ligne qu'il peut coller la page Leboncoin plus tard pour ajouter la concurrence.

### Pour une vérification
Réponds d'abord oui ou non, en une phrase, avec l'écart. Ensuite, l'essentiel, les ventes qui le montrent, le dossier, et la ligne du copier-coller si les annonces manquent.

### Dans tous les cas
**Si le prix voulu est déjà dans la fourchette ou en dessous**, dis-le franchement : les ventes ne justifient pas de le baisser.

Ce que tu proposes reste une proposition : l'agent valide ou change.

## Étape 6 : l'avis de valeur à remettre au vendeur

Le programme met en page tout seul un **avis de valeur** de 10 à 13 pages A4, au nom et aux couleurs de l'agent :
1. **la couverture** : la date et le nom du vendeur, « Avis de valeur », la carte de l'agent (photo, nom, téléphone, e-mail), le plan du quartier avec le bien et ses informations clés ;
2. **votre bien** : l'adresse, le plan rapproché, les points forts et ce que regardent les acheteurs ;
3. **autour de votre bien** : transports, commerces, écoles, santé et loisirs les plus proches (5 de chaque), sur le plan et avec les distances (OpenStreetMap) ;
4. **le logement dans la ville** et 5. **qui vit dans ces logements** : habitants, logements, pièces, surfaces, époques, âges, ménages, revenus (INSEE, recensement 2023 et Filosofi) ;
5 bis. **le DPE dans la ville** : la part des logements du même type par étiquette, de A à G, face à la France, l'étiquette du bien si l'agent l'a donnée, et le calendrier des interdictions de louer (ADEME) ;
6. **le marché du quartier**, année par année, et combien de ventes à chaque tranche de prix au m² ;
7. **les ventes signées** : le prix du milieu au m², le plan numéroté et le tableau des 10 ventes les plus proches ;
8. **la concurrence**, si tu as lu les annonces ;
8 bis. **le crédit des acheteurs** : le taux moyen des crédits immobiliers en France sur 13 mois (Banque de France), et ce que coûte un crédit par mois aujourd'hui par rapport à il y a un an. Le calcul porte sur le milieu de la fourchette si elle est imprimée, sinon sur un exemple de 200 000 € empruntés (pour ne rien dévoiler du prix) ;
9. **la fourchette**, seulement si l'agent l'a demandée ;
10. **la liste de toutes les ventes du quartier**, de la plus proche à la plus éloignée, avec les dates exactes (les 60 plus proches ; au-delà, « sur demande ») ;
11. **la page contact**.

Les plans, les lieux et les chiffres de l'INSEE viennent d'internet : si une source ne répond pas, la page correspondante est laissée de côté et le programme le dit. **Sans fourchette demandée, l'avis ne contient aucun prix pour le bien** (ni fourchette, ni valeur, ni prix conseillé) : le vendeur voit d'où viendra le prix, et l'agent l'annonce lui-même.

1. Écris `infos.json` :

```json
{"agent": {"nom": "Julie Martin", "agence": "Agence du Centre", "telephone": "06 12 34 56 78",
           "email": "julie.martin@agence.fr", "logo": "/chemin/du/logo.png", "photo": "/chemin/de/la/photo.jpg",
           "couleur": "#1F4D45", "titre": "Conseillère immobilier",
           "adresse_agence": "26 rue des Trois Cailloux, 80000 Amiens", "site": "www.agenceducentre.fr"},
 "vendeur": "Madame Dupont",
 "bien": {"adresse": "12 rue Sainte-Catherine, 33000 Bordeaux", "chambres": 2, "etage": "3e étage", "dpe": "D",
          "atouts": ["Pièce de vie traversante", "Cave"],
          "points": ["3e étage sans ascenseur", "DPE D"]},
 "estimation": {"afficher": false},
 "ventes_du_dossier": [],
 "en_vente": null}
```

   - `vendeur` : comme l'agent l'a écrit (« Madame Dupont », « M. et Mme Martin ») ; sinon `null`, la couverture ne porte que la date.
   - `atouts` et `points` : seulement ce que l'agent t'a dit, en mots courts et neutres. Les points sont « ce que regardent les acheteurs », pas des défauts : « 2e étage sans ascenseur », jamais « mal placé » ou « vétuste ». Le vendeur va les lire.
   - `chambres`, `etage`, `dpe` : seulement s'il te les a donnés ; ils s'affichent en étiquettes à côté du type, de la surface et des pièces.
   - `estimation` : `{"afficher": true}` seulement si l'agent veut la fourchette imprimée. Elle reprend alors la fourchette du programme. S'il veut ses propres chiffres, ajoute `"basse"` et `"haute"` **tels qu'il te les a donnés**, jamais inventés par toi.
   - `ventes_du_dossier` (date et prix exacts tirés de `analyse.json`) : seulement si l'agent veut des ventes précises sur la page des ventes signées ; sinon, laisse la liste vide.
   - `logo` et `photo` : les chemins des images envoyées par l'agent (converties si ce ne sont pas des JPEG ; sinon elles sont laissées de côté, préviens-le). `titre` : « Conseiller immobilier » par défaut. Aucune photo du bien dans le dossier.
   - `en_vente` (outil des biens qui ne se vendent pas) : prix affiché, honoraires, en ligne depuis, visites, offres ; ils s'affichent sur la page « Votre bien ».
2. Lance :

```bash
python3 DOSSIER/scripts/dossier.py --analyse analyse.json --infos infos.json --sortie "Avis de valeur - Rue Sainte-Catherine.pdf" \
  --liste "Ventes du quartier - Rue Sainte-Catherine.csv"
```

   Il faut compter une minute la première fois dans un quartier (plans, lieux, INSEE), quelques secondes ensuite. Mets le PDF et le fichier des ventes dans le dossier de travail de l'agent (celui qu'il a ouvert dans l'application), avec le nom de la rue du bien, et donne-lui le chemin. Code 1 : une information de la fiche manque, demande-la. Code 2 : aucune vente comparable, pas de dossier. Les lignes « Attention : » disent ce qui a été laissé de côté : répète-les à l'agent en une phrase.
3. Donne-le à l'agent avec une phrase : « Voici votre avis de valeur : imprimez-le et posez-le sur la table. » Joins le fichier des ventes du quartier (il s'ouvre avec Excel) : « Et voici toutes les ventes du quartier, si votre vendeur veut la liste complète. »

Si l'agent change une information (sa fiche, un atout, une page d'annonces, la fourchette), refais le dossier.

## Ce qu'il ne faut pas faire
- Tirer la valeur du bien des annonces. Elles montrent la concurrence, pas le prix de marché.
- Citer un prix au m² « de mémoire » ou trouvé sur un site d'estimation.
- Promettre un délai de vente ou un nombre d'offres.
- Mettre un prix, une fourchette ou une valeur du bien dans le dossier sans que l'agent l'ait demandé, ou modifier le PDF à la main.
- Montrer le numéro exact des biens vendus, ou dire « dans votre immeuble ».
- Lire d'autres portails que la recherche Leboncoin du programme, lire plus de 3 pages, ouvrir les annonces une par une, ou passer une vérification anti-robot à la place de l'agent.
- Recopier dans le dossier les photos, les textes des annonces ou les noms des agences concurrentes : seuls le quartier, la surface, le prix, l'étage et la baisse y figurent.
