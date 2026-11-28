# MuScriptor local — recherche du 23 octobre 2026

L'adaptateur `lab/scripts/muscriptor_research_worker.py` est réservé au
laboratoire. Il ne modifie pas le moteur du produit et n'accepte aucun chemin
de référence. Les modèles et audios restent locaux après téléchargement des
poids ; aucun serveur web MuScriptor n'est lancé.

Le code amont est épinglé au commit
`8a1ef88672cc23c26619adaff37ec48d82c0b906` du
[dépôt officiel](https://github.com/muscriptor/muscriptor). Le code déclare MIT ;
les cartes des poids déclarent CC BY-NC 4.0 et des conditions d'accès
complémentaires. L'accès Hub autorisé a été vérifié séparément. Aucune
redistribution des modèles n'est approuvée par cet essai.

Les révisions des modèles sont :

| Taille | Révision Hub |
|---|---|
| small | `8c127f603b807520fa465c838e9bfee8a91ada4e` |
| medium | `f32236969308476e01fd3aae67357de5feb05a2d` |
| large | `8809fdfbed2affa7ade94a7059e746e3880720e7` |

Les cartes, configurations et empreintes SHA-256 complètes sont conservées
dans `work/research/overnight-20261023/muscriptor-download-*.json`. La variante
small pèse 411 888 600 octets ; son SHA-256 est
`bbd482c786b895cf7d8f44185073d951adae2ebb8a66f82ca84cd1f84569549c`.

## Décodage figé des trois tailles

L'API directe reçoit le mix audio seul : mono 16 kHz, segments de cinq
secondes, décodage glouton, CFG=1, aucun conditionnement d'instrument,
beam=1, batch=1, prelude forcing actif, EOS strict. La seed vaut zéro.
Les poids sont chargés en float32 ; le code amont active l'autocast float16
sur le périphérique déclaré `cuda`, également employé par PyTorch ROCm.
Le conditionnement conserve ses calculs en float32.
L'environnement isolé est Python 3.11, PyTorch 2.8 ROCm 6.4, NumPy 2.4 ;
seul Linux avec une Radeon RX 6800 est effectivement essayé ici.

Chaque dossier contient le flux de tokens, les événements natifs et
`all-instruments.mid`. Le MIDI brut et `events.json` extraient exclusivement
les percussions GM vers cinq classes. Les notes hors durée et les pitches
non mappés sont comptabilisés. Les pitches 37/39 sont normalisés en 38 ;
aucune suppression de doublon ni quantification musicale n'est ajoutée.
MuScriptor ne prédit pas la vélocité : la valeur amont constante 100 reste
explicite. Le modèle est susceptible de prédire des attaques dans le padding
final ; le MIDI natif complet reste conservé même lorsque l'adaptateur les
exclut de la durée utile.

L'export natif reçoit explicitement un délai nul, sans correction par une
grille. Le contrôle privé `check-muscriptor-midi.py` compare les attaques du
flux natif au MIDI complet, puis le JSON au MIDI brut. Il inspecte aussi les
tempos et leurs ticks absolus. L'export amont écrit le même tempo constant
sur plusieurs pistes, ce qui déclenche un avertissement pretty_midi ; la
cohérence des valeurs et le temps absolu sont contrôlés séparément.

Deux tests synthétiques couvrent le mapping, les instruments mélodiques
exclus, les limites temporelles, les pitches inconnus et la préservation des
doublons. Ce sont des tests logiciels, sans jugement musical.

## Premiers calculs locaux

Les essais courts utilisent un extrait de 10,24 secondes ; le morceau de
développement complet dure 217,918 secondes. Temps ci-dessous : processus
worker, chargement du modèle inclus, hors téléchargement et rendu de partition.

| Taille et entrée | Temps | Attaques adaptées | Pic GPU PyTorch |
|---|---:|---:|---:|
| small, extrait | 22,12 s | 93 | 0,92 Go |
| small, morceau complet | 108,85 s | 1 112 | 0,94 Go |
| medium, extrait | 28,56 s | 101 | 2,46 Go |
| medium, morceau complet | 193,51 s | 1 106 | 2,46 Go |
| large, extrait | 52,80 s | 100 | 11,03 Go |
| large, morceau complet | 487,01 s | 894 | 11,03 Go |

Le pic correspond à `torch.cuda.max_memory_allocated()` ; il ne mesure pas
toutes les allocations du pilote ni le cache GPU réservé.

Les six contrôles de sérialisation passent : écart maximal flux natif →
MIDI complet 0,417 ms, JSON → MIDI brut 0,947 ms. L'extrait small contient
six attaques natives après sa durée utile, conservées dans le MIDI complet
et déclarées exclues dans l'adaptation ; l'extrait large en contient 36.
Aucun autre retrait n'est constaté dans ces six adaptations. Aucun segment
ne manque sa fin de séquence EOS. Les comptages ne permettent pas de classer
la qualité musicale. Les trois tailles ont donc été essayées sur le morceau
complet, avec les mêmes paramètres de décodage et sans ajustement sur ses
références.

## Extension batterie seule : deux échecs conservés

L'audio `tech_01` de 141,818 secondes a été soumis aux mêmes réglages, sans
conditionnement d'instrument. Small s'arrête après 33,06 secondes de calcul
au segment commençant à 40 s ; medium après 65,52 secondes au segment
commençant à 75 s. Dans les deux cas, 2 000 tokens sont atteints sans EOS :
le garde strict interrompt l'essai, les sorties sont marquées `failed`,
et aucun MIDI final ni score musical complet n'est produit. Aucun nouvel
essai à l'identique n'a été lancé.

Les événements partiels et les tokens restent inspectables dans
`detections/C09/tech_01` et `detections/C10/tech_01`, sous le dossier de
campagne. Ils ne constituent pas des transcriptions complètes. Les rapports
`failure-audio-token-diagnostics.json` inspectent le format, le niveau et
les répétitions des tokens. Le WAV est PCM16 stéréo 44,1 kHz ; la lecture
stdlib utilisée en amont et SoundFile produisent exactement les mêmes
échantillons, tous finis, sans annulation majeure lors du passage en mono.
Cette vérification exclut cette erreur de lecture, sans établir la cause
des échecs de génération ni une conclusion générale sur le modèle.

La politique stricte est explicite : le défaut amont autorise au contraire
les segments sans EOS et émet un avertissement. Ce comportement n'est pas
activé silencieusement après l'échec. Une modification de cette politique
ou un essai de précision numérique demanderait un essai distinct.

## Contrôle numérique sur préfixe fixe

`lab/scripts/muscriptor_precision_diagnostic.py` prépare une comparaison
FP16/FP32 sur le premier segment de cinq secondes de l'extrait déjà figé et
les 128 premiers tokens natifs de large. Les deux branches reçoivent les
mêmes conditions calculées en float32 et le même préfixe imposé. Aucun
token choisi par ce diagnostic n'est réinjecté ; ni `transcribe` ni
`generate` n'est appelé. Il ne produit pas de MIDI ni de nouvelle candidate.

Les contrôles portent sur les valeurs non finies, écarts de logits,
accords d'argmax, marges entre les deux meilleurs logits et divergence KL.
Les colonnes réservées masquées à l'infini sont exclues des statistiques.
La branche FP16 est aussi comparée aux tokens natifs pour vérifier que le
chemin diagnostique reproduit le contexte fixé. Une divergence près d'une
égalité de logits ne prouve pas une faute numérique, et une divergence
FP16/FP32 peut aussi refléter les noyaux SDPA choisis sur ROCm.

Quatre tests CPU vérifient les calculs, la détection des valeurs non finies
et l'impossibilité de prendre des tokens du segment suivant. Après la
préparation `--plan`, le contrôle autorisé a été exécuté sous le garde de
campagne, plafond 300 secondes, sans nouvelle transcription. Retour du
garde zéro ; 38,45 s de processus diagnostic, dont 6,06 s pour FP16 et
5,98 s pour FP32. Le coût comprend un chargement large ; il n'est pas un
benchmark de transcription. Le pic alloué PyTorch vaut 11,03 Go.

Sur 128 positions et 1 393 colonnes valides : aucune valeur non finie,
argmax identiques entre les deux branches et avec les tokens natifs sur
128/128 positions. Écart absolu maximal des logits 0,014795, moyen
0,001840 ; divergence KL moyenne FP32→FP16 3,62×10⁻⁷ ; marge minimale
entre les deux meilleurs logits FP32 0,22237. La précision de multiplication
float32 est `highest`, TF32 désactivé. Un second contrôle CPU des tableaux,
formes, argmax et empreintes a passé indépendamment du calcul GPU.

Les résultats, tableaux et source figée sont sous
`work/research/overnight-20261023/numeric/large-md-fixed-prefix/`.
Ce court préfixe ne montre pas d'instabilité FP16. Il ne couvre pas les
autres segments du morceau, ni les zones GMD où les modèles ont échoué ;
il n'établit donc pas la cause de leurs différences musicales.

## Rapport avec le papier

Le [papier officiel, version 2](https://arxiv.org/html/2607.08168v2) décrit
CFG=2 en section 3.2. Cependant, sa section 4.1 constate l'absence de gain
après RL et permet d'éviter le calcul additionnel ; son tableau 1 rapporte
Drums F1 50,2 à CFG=1 contre 49,6 à CFG=2 pour le modèle après RL. Ces valeurs
concernent les données des auteurs, pas nos audios. L'API et la CLI publiées
utilisent CFG=1 par défaut. Les essais locaux ne sont pas une reproduction
exacte du protocole de l'article.

Le conditionnement `instruments=['drums']` est une variante possible : le
code applique à la fois l'embedding de condition et un masque interdisant
les autres instruments. Pour isoler ce facteur, conserver CFG=1 est
préférable. Le code CFG=2 double le batch effectif conditionnel/inconditionnel
et son cache ; le surcoût réel local n'est pas encore mesuré. Les listes
d'instruments de vérité terrain utilisées dans l'ablation de l'article ne
sont pas des entrées disponibles à notre moteur.

Les comptages et contrôles d'intégrité ne constituent pas des mesures de
fidélité. Les comparaisons aux références appartiennent au vérificateur
séparé ; le PDF et le MusicXML éventuels restent des brouillons jusqu'à
leur contrôle.
