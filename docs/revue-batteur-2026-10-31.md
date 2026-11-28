# Revue musicale du 31 octobre 2026

Le dossier local recommandé sur **server-cado** est
`work/verification/quality-20261030/revue-batteur-20261031-v2/`.
Ouvrir son `index.html`, puis remplir `fiche-reponses.csv` après écoute.
La première version est conservée comme historique ; utiliser la version v2.

Prévoir 25 à 35 minutes. Huit passages distincts de dix secondes couvrent :

- deux questions de swing/triolets ou de phase de grille ;
- deux désaccords de charleston/cymbales entre les sorties ;
- deux passages de grosse caisse/caisse claire ;
- deux contrôles électroniques jazz/rock pour les breaks et le placement.

Les clips proviennent des audios locaux ; les PDF multipages, MusicXML et MIDI
bruts/quantifiés sont copiés sans correction, avec empreintes vérifiées.
La sélection repose sur les désaccords des prédictions et les grilles audio,
jamais sur des notes attendues d'une feuille manuelle. Les mesures indiquées
sont celles du déroulé des reprises et peuvent différer des numéros imprimés.
Aucune référence manuelle ni aucun poids n'est inclus dans ce paquet.

Écouter d'abord sans regarder les partitions. Pour chaque passage, préciser
le placement perçu, les distinctions de kit réellement audibles, les coups
manquants ou ajoutés supposés, la jouabilité, le profil préféré et la confiance.
Laisser « indéterminé » lorsque nécessaire. Une préférence de lecture ne valide
pas toutes les notes. Ne pas déclarer un coup faux parce qu'il manque dans une
feuille simplifiée.

## Points à trancher

**Charleston et cymbales.** Écoute-t-on une ouverture, un coup au pied, une ride,
une cloche ou un crash ? YourMT3+ utilisé par M02 fusionne les pitches GM 42,
44 et 22 dans son vocabulaire d'entraînement : sa note de charleston fermé
ne permet donc pas de conclure à l'absence de pédale. Ne pas inventer cette
distinction à partir d'un seuil ou d'une habitude de jeu.

**Grosse caisse et caisse claire.** Le groove et les coups faibles sont-ils
présents et correctement placés ? Comparer les profils sans supposer que le
meilleur sur batterie électronique sera le meilleur sur un mix complet.

**Swing et triolets.** Distinguer swing audible, triolets ponctuels, mesure
composée, microplacement et grille décalée. Le diagnostic automatique de phase
ternaire n'est pas un score de swing validé. Le MIDI brut conserve le placement
original prédit, le MIDI quantifié montre les décisions d'écriture.

## Portée des preuves

La campagne du 30 octobre est décrite dans
`work/research/quality-20261030/REPORT.md`. Les résultats historiques par
instrument sont séparés par cohorte dans `verification-feedback/` de ce dossier.
Les chansons manuelles donnent un rappel sur les annotations explicites ;
précision/F1 restent non évaluables. Les contrôles électroniques sont déjà
exposés au projet et ne prouvent pas la généralisation à une batterie acoustique.

Les contrôles logiciels et empreintes prouvent la cohérence des fichiers, pas
leur fidélité musicale. La revue reste à réaliser par le batteur. Travail
exclusivement sur Linux/server-cado ; aucune variante Mac transférée ou validée.

## Version à envoyer au batteur (7 novembre 2026)

Pour un batteur peu technique, utiliser plutôt
`work/verification/revue-batteur-20261107/paquet/revue-batteur.html` : un seul
fichier de 3,6 Mo, à ouvrir par double-clic dans un navigateur (ordinateur ou
téléphone), sans installation ni connexion. Il contient les huit mêmes passages
de dix secondes avec l'audio intégré, **les seules mesures concernées** de
chaque partition (images), des versions anonymisées A/B/C dans un ordre
aléatoire, et des questions à cocher. Les réponses sont enregistrées sur
l'appareil du batteur ; il les renvoie par « Copier mes réponses » (texte à
coller dans un message) ou en téléchargeant un fichier.

- La correspondance A/B/C → profil (C00, C10, M02) est dans
  `work/verification/revue-batteur-20261107/PRIVE-cle-versions.json` (mode 600) :
  **ne pas l'envoyer**. Elle sert à décoder les réponses.
- Les extraits sont générés par `lab/scripts/build_drummer_review.py` et
  `lab/scripts/excerpt_score.py` : mêmes notes et silences que les mesures
  sources (vérifiés sur 22 extraits, `build-report.json`), mise en page élargie
  pour tenir sur une ligne ; aucune note ajoutée ou corrigée, aucune référence
  manuelle, aucun poids. L'ancien paquet technique reste disponible.
- L'envoi du fichier est une décision de l'utilisateur : il contient dix
  secondes de plusieurs morceaux du commerce par passage ; aucun envoi
  automatique n'a été fait.
- Testé : syntaxe du script de la page et intégrité des extraits (logiciel).
  Non testé dans un vrai navigateur ni sur téléphone.

### Version hébergée (7 novembre 2026, accord de l'utilisateur)

La page `revue-batteur.html` (désormais 3 ou 4 versions par passage dont **F1**, la
fusion M02 + charleston/cymbales M02∪D02 de `work/research/fidelity-20261107/`) est
servie par `lab/scripts/serve_drummer_review.py` (service utilisateur
`revue-batteur`, 127.0.0.1:8765) et publiée par Tailscale Funnel sur le **port
10000**, sous un chemin secret `/r/<jeton>/`. Le port 443 (autre service) et le
port 8443 (tailnet) n'ont pas été touchés. Le lien complet est dans
`work/verification/revue-batteur-20261107/PRIVE-lien.txt` (mode 600) ; ne pas le
coller dans un chat ou un journal. Les réponses arrivent dans
`work/verification/revue-batteur-20261107/retours/*.json` (mode 600) ; la
correspondance versions → profils est dans `PRIVE-cle-versions.json`.

Tout est public pour qui a le lien (10 s d'extraits du commerce et partitions
brouillons). À couper dès les retours reçus :

    sudo tailscale funnel --https=10000 off
    systemctl --user stop revue-batteur

Testé : page et envoi de réponses via l'URL publique (HTTP 200, chemin sans
jeton 404, réponse de test supprimée) ; tests unitaires du serveur. Non testé :
rendu dans un vrai navigateur ou sur téléphone.

**Mise à jour du 7 novembre (choix de l'utilisateur) :** lien court
`https://<hôte-tailscale>:10000/` protégé par un mot de passe simple
vérifié côté serveur (insensible à la casse, cookie de 14 jours, 10 essais ratés
par minute au maximum). Le mot de passe est dans `PRIVE-motdepasse.txt` (mode 600).
L'ancien lien à jeton ne fonctionne plus. Protection volontairement légère : un
mot de passe court se devine ; l'accès reste public pour qui le trouve. Même
procédure de coupure qu'au-dessus.

**Mise en page du 7 novembre (page plus courte) :** un écran par passage avec
progression (pastilles numérotées, cliquables), lecteur audio qui reste visible
pendant la comparaison, boutons Précédent/Suivant, reprise là où il s'est arrêté,
partitions plus compactes (légende des signes affichée une seule fois, image
agrandissable au toucher), écran final avec l'état des 8 passages et l'envoi.
Page de 2,3 Mo au lieu de 4,5 Mo. Les étiquettes A/B/C/D et la clé privée sont
inchangées. Testé avec jsdom (navigation, enregistrement, reprise, envoi :
`lab/scripts/check_drummer_page.js`) ; l'apparence réelle n'a pas été vue dans un
navigateur (aucun sur le serveur).

## Retours du batteur (reçus le 16 novembre 2026)

Un seul batteur, une seule session, réponses incomplètes ; fichier brut dans
`work/verification/revue-batteur-20261107/retours/` (mode 600), décodé avec
`PRIVE-cle-versions.json`. Aucun avis sur le rythme (droit/swing/triolets) sauf
P05 (« autre / je ne sais pas ») : l'axe swing reste **non évalué**.

| Passage | Version préférée | Remarques décodées |
|---|---|---|
| P01 Deluxe Michael 80–90 s | **F1** (confiance moyenne) | coups en trop sur les 4 versions ; M02 aussi « rythme mal placé » ; commentaire : coups de grosse caisse en trop |
| P02 Perfect Strangers 210–220 s | **C10** (MuScriptor) | C00 : coups manquants ; M02 et F1 : rythme mal placé |
| P03 Perfect Strangers 50–60 s | **C10** | F1 : rythme mal placé ; C10 : rien à signaler |
| P04 Heathens | aucune | les 4 versions « non jouable » |
| P05 Deluxe Michael 150–160 s | aucune | F1 et C10 « non jouable » |
| P06–P08 | aucune | presque pas de détail (C00 « rythme mal placé » en P06) |

Remarque générale : « On s'approche sur les premières partitions, les autres sont
à revoir entièrement. » Lecture prudente : aucune version ne gagne partout, F1
n'est préférée que dans 1 passage sur 3 où une préférence est donnée, et les
passages 4 à 8 sont jugés insuffisants sans détail. Les cases vides ne signifient
pas « correct ».

Observations sur les sorties (prédictions seules, sans référence) : dans P01, les
quatre versions contiennent les mêmes 18 grosses caisses (±40 ms), dont trois
paires espacées de 0,15–0,17 s ; les coups en trop signalés sont donc communs à
tous les profils, ce qui désigne l'étape amont partagée (séparation Demucs de C00,
utilisée aussi par M02/F1) plutôt qu'un modèle de détection. Hypothèse non
vérifiée. Les versions fondées sur la grille de M02 (M02, F1) sont signalées
« rythme mal placé » dans 4 des 5 cas annotés des passages P01–P03, contre 0
pour C10 ; échantillon trop petit pour conclure. La précision des chansons reste
non mesurable par les références simplifiées : ces retours sont le seul signal
de faux positifs.

Décision : aucune promotion. F1 n'est pas validée par le batteur.
Le Funnel du port 10000 a été coupé le 21 novembre ; le service `revue-batteur`
est resté arrêté depuis un redémarrage de la machine.

## Page de correction (21 novembre 2026)

Après le plafonnement des scores (phases 3 à 8), la mesure qui manque est une
**vérité humaine exhaustive sur de vrais mix**. La page
`work/verification/correction-batteur-20261121/paquet/correction-batteur.html`
(1,7 Mo, un seul fichier) remplace la comparaison de partitions par une
correction « séquenceur de pas » : pour chaque mesure (23 mesures sur 8 extraits,
2 à 4 par extrait), le batteur écoute (boucle, ralenti, batterie isolée), voit les
coups proposés (cases bleues), ajoute les coups manquants (vert) ou retire les
coups en trop (rouge), choisit droit (16 pas) ou ternaire (12 pas), marque les
instruments « incertains » et coche « mesure vérifiée ». Seules les mesures
vérifiées comptent comme vérité ; le reste est non évalué.

- **Pré-remplissage fixé avant toute réponse :** un coup est proposé si au moins
  deux familles de modèles indépendantes l'ont détecté (ADTOF, YourMT3+, Dettato,
  STRUM, MuScriptor). Aucun nom de source n'est affiché (vérifié dans le HTML).
  Risque d'ancrage assumé : il corrige plus qu'il ne compose.
- **Résolution :** les temps sont arrondis à la double croche (ou au pas de
  triolet) ; mesures entières seulement, issues de la grille partagée F1/M02
  (`grid.json`). Les mesures partielles aux bords de la fenêtre sont exclues.
- **Données :** `COUPS-CONTESTES.json` de `work/research/zoomout-20261121/`, audios
  originaux des quatre chansons, extraits de 10 s pour les deux cas électroniques ;
  stem de batterie Demucs (C00) pour P02, P03, P04 et P06 seulement.
- **Sortie :** JSON (pas par pas, coups finaux, coups proposés, mesures vérifiées).
  Le rapport de construction et la liste des mesures sont dans
  `build-report.json` et `PRIVE-candidats.json`.
- **Hébergement :** non publié. Pour le servir comme la revue précédente (mot de
  passe côté serveur, réponses dans un dossier séparé) :
  `systemd-run --user --unit=correction-batteur --collect -p MemoryMax=512M
  .venv/bin/python lab/scripts/serve_drummer_review.py --page <page> --answers
  work/verification/correction-batteur-20261121/retours --token-file
  work/verification/correction-batteur-20261121/PRIVE-token.txt --password-file
  <fichier mot de passe> --port 8765` puis, avec l'accord de l'utilisateur,
  `sudo tailscale funnel --bg --https=10000 http://127.0.0.1:8765` ; couper avec
  `sudo tailscale funnel --https=10000 off` et `systemctl --user stop correction-batteur`.
- **Testé :** logique de la page avec jsdom (`lab/scripts/check_correction_page.js` :
  ajout, retrait, annulation, mode ternaire, mesure vérifiée, export, envoi).
  Non testé dans un vrai navigateur, ni la lecture audio, ni la lisibilité sur
  téléphone.

## Séance du 21 novembre (deux pages, un seul lien)

Le même serveur (mot de passe côté serveur) sert deux pages : la **correction**
à `/` et la **comparaison** à `/comparaison` (C00, C10, F1 et TOM ; M02 et SYN
retirées, TOM = grosse caisse de SYN + toms d'ACT + reste de F1). Clés de
stockage navigateur distinctes, pour ne pas relire les réponses de la première
revue. `lab/scripts/score_correction.py` note les profils contre les mesures
vérifiées (pas par pas, voies « incertain » exclues) et
`work/verification/seance-batteur-20261121/GUIDE-SEANCE.md` donne l'ordre, les questions
à voix haute et le plan de la séance finale. Les corrections du batteur sont une
référence : elles restent côté vérification (agrégats seulement pour la recherche).
