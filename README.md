# La boîte à outils Gamax Academy

Des outils offerts aux agents immobiliers, à utiliser dans **Claude** (l'onglet « Code » de l'application Claude pour ordinateur, avec un abonnement Claude Pro).

## Outil 1 : Ne rentrez que des mandats exclusifs

Préparez votre rendez-vous d'estimation en deux minutes :

- les **ventes réellement signées** autour du bien (données publiques DVF, jusqu'au dernier semestre publié par l'État) ;
- les **biens en vente en face** sur Leboncoin : prix affichés, baisses de prix ;
- le prix à conseiller et les réponses au vendeur qui veut plus cher ;
- un **dossier PDF à votre nom**, à imprimer et à poser sur la table.

Claude ne devine rien : chaque chiffre vient d'une vente signée ou d'une annonce en ligne.

## Outil 2 : Vendez enfin les biens qui ne se vendent pas

Votre bien est en ligne depuis des semaines, il y a des visites, mais pas d'offre :

- Claude lit **votre annonce** et regarde **les biens en vente en face** sur Leboncoin ;
- il compare votre prix aux **ventes réellement signées** dans le quartier et vous dit franchement si c'est le prix qui bloque ;
- il **réécrit votre annonce**, vous dit quelles photos refaire et dans quel ordre les mettre ;
- il prépare le **SMS** pour obtenir le rendez-vous avec le vendeur et le **déroulé** de ce rendez-vous ;
- il fabrique un **dossier « Point sur la vente » à votre nom**, à poser sur la table.

## Installation

1. Installez l'application Claude pour ordinateur (claude.com/download) et connectez-vous avec votre compte Claude Pro.
2. Ouvrez l'onglet **Code** et choisissez un dossier où ranger vos dossiers d'estimation (par exemple « Estimations » dans vos Documents).
3. Tapez ces deux lignes, l'une après l'autre :

```
/plugin marketplace add maximerodriguez1/gamax-outils
/plugin install analyse-comparables@gamax-academy
```

   Pour l'outil 2, tapez aussi :

```
/plugin install bien-qui-ne-se-vend-pas@gamax-academy
```

4. Écrivez :
   - pour l'outil 1 : « Prépare mon rendez-vous d'estimation » ;
   - pour l'outil 2 : « Mon bien ne se vend pas », avec le lien de votre annonce Leboncoin.

   La première fois, Claude vous demande votre fiche (nom, agence, téléphone, logo, couleur), puis le bien.

Pour que Claude puisse regarder les annonces Leboncoin lui-même :
1. Installez l'extension **Claude dans Chrome** et connectez-vous avec votre compte Claude.
2. Ouvrez leboncoin.fr dans Chrome, cliquez sur l'icône en forme de **pièce de puzzle** en haut à droite, puis sur **Claude**, et choisissez **« Sur www.leboncoin.fr »**.

Sans l'extension, ou si Leboncoin bloque, Claude vous donne un lien : vous ouvrez la page, vous la copiez (Cmd+A puis Cmd+C) et vous la collez. Pour l'outil 2, vous pouvez aussi copier-coller le texte de votre annonce et glisser vos photos dans la conversation.

## Mettre à jour les outils

Quand une nouvelle version sort, tapez `/plugin marketplace update gamax-academy`, puis redémarrez l'application.

---

Offert par Gamax Academy · www.gamax.ai/outils
