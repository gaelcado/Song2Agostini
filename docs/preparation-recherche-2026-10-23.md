# Préparation de la recherche locale — 23 octobre 2026

Cette passe prépare une campagne ; elle ne constitue pas une nouvelle boucle
d'amélioration musicale. Les preuves techniques et les inventaires privés sont
sous `work/readiness-20261023/` et `work/intake/gmail-2026-10-17/`.

## Point de départ

Le produit utilise Demucs HTDemucs, ADTOF (cinq classes), Beat This! et la
quantification/gravure propre au projet, avec PDF multipage, MusicXML et MIDI.
La dernière amélioration adoptée concerne les mesures de longueur variable et
leur phase, pas un nouveau détecteur de coups.

D'après `docs/boucle-automatique.md`, le F1 « mesure + temps » moyen sur les
quatre morceaux réels de développement est passé de 0,607 à 0,822 ; celui du
contrôle Bacalao, après gel, de 0,310 à 0,689. Ce ne sont pas des pourcentages
de fidélité garantie. Les saisies des partitions réelles restent non validées
humainement. La comparaison mix/batterie isolée et leur moyenne ne justifiait
pas encore un changement de produit.

## Nouveaux fichiers

Quatre messages de Christophe du 17 octobre ont été récupérés via Gmail au
format MIME brut, puis décodés localement. Huit pièces jointes originales,
20 368 791 octets au total, sont conservées avec SHA-256 :

| Identifiant | Morceau | Durée audio |
|---|---|---:|
| user_06 | Blues Mood | 200,62 s |
| user_07 | Songología | 190,15 s |
| user_08 | Sting — If I Ever Lose My Faith in You | 270,05 s |
| user_09 | Metallica — No Leaf Clover | 343,67 s |

Les fichiers sont sous `data/raw/audio/gmail-2026-10-17/` et
`data/raw/scores/gmail-2026-10-17/`. Les quatre MP3 stéréo 44,1 kHz ont passé
FFprobe. La saisie symbolique, la couverture et l'alignement des nouveaux PDF
restent à établir côté vérification ; aucune note de référence n'est consultée
pour produire la transcription.

Le manifeste audio seul est
`work/intake/gmail-2026-10-17/research-manifest.json`. Les associations avec les
partitions et leur statut sont dans le `validation-manifest.json` voisin,
réservé au vérificateur. Les manifestes antérieurs sont conservés.

Répartition proposée avant évaluation : user_06/user_07 en développement ;
user_08/user_09 réservés à un contrôle après gel. Les anciens morceaux déjà
consultés servent à la régression et ne deviennent pas de nouveaux tests
indépendants.

## Machine et espace

Ubuntu x86_64, Ryzen 5 2600 (6 cœurs/12 threads), 16 Go de RAM et Radeon RX 6800
avec environ 16 Gio de VRAM. `rocminfo` identifie bien `gfx1030`. Les moteurs
du produit utilisent encore les environnements PyTorch CPU de la migration.

Sur autorisation explicite de l'utilisateur, `qwen27b-fast64.service` a été
arrêté temporairement : environ 13 Gio de RAM disponibles et 25 Mo de VRAM
occupés au contrôle, avant les essais de transcription. Remise en route :

```sh
systemctl --user start qwen27b-fast64.service
```

Toujours sur autorisation explicite, les deux fichiers GGUF et `pack/dense.bin`
de `/srv/llm/models/strata-iq3-s` ont été supprimés : 85 155 697 856 octets.
Manifestes, tokenizer et configuration sont conservés ; les anciens marqueurs
de disponibilité sont renommés pour ne pas prétendre que les poids sont encore
présents. Journal : `work/readiness-20261023/strata-removal.json`.

L'espace libre passe d'environ 20 à 100 Gio avant installation GPU. Le plan
PyTorch 2.8.0/torchaudio 2.8.0 ROCm 6.4 pour Python 3.11 représente 3,88 Go
de téléchargements et 13,25 Go extraits, mesurés sur les archives officielles.
L'environnement séparé est `work/linux-runtime/envs/research-rocm` ; il ne
remplace pas les environnements CPU du produit.

Installation GPU terminée, cohérence des dépendances vérifiée. Le test réel
PyTorch/ROCm passe sur le GPU : multiplication matricielle, convolution et LSTM
comparées au CPU (erreurs maximales respectives 4,20e-5, 4,77e-7 et 8,20e-8).
Preuve : `gpu-smoke.json`, durée 8,45 s. Ce test valide les opérations utiles aux
moteurs, pas encore leur adaptation ni une transcription complète sur GPU.
L'espace libre après installation, téléchargement ADT_STR et essais est
d'environ 86 Gio.

## Outils natifs Linux

FFmpeg et FFprobe 6.1.1 proviennent des paquets Ubuntu téléchargés et extraits
localement, sans installation système. MuseScore Studio 4.6.5 provient de
l'AppImage officielle, vérifiée contre son SHA-256 de release puis extraite.
Les exécutables de lancement et leurs bibliothèques sont sous
`work/linux-runtime/tools/`. Le lanceur MuseScore impose `QT_QPA_PLATFORM=offscreen`
et `MU_QT_QPA_PLATFORM=offscreen` : sans cette dernière variable, MuseScore 4.6.5
force xcb sur Linux. Ne pas lui passer `-platform offscreen` : son analyseur CLI
interprète les lettres comme des options courtes et corrompt la commande d'export.

Le doctor est `ready: true` : imports, dépendances, trois poids historiques et
outils natifs présents. Les 258 tests logiciels passent en 8,57 s. Les rapports
et empreintes des téléchargements natifs sont conservés. Ces contrôles ne
mesurent pas la qualité musicale.

Le parcours produit sur Deluxe Michael a ensuite réussi : PDF de trois pages
A4, MusicXML et MIDI brut/quantifié, dans
`work/readiness-20261023/smoke-product-final/`. Le PDF est parsé et ses trois
pages contiennent du texte. `audio-to-pdf.json` et `output-validation.json`
conservent le résultat et les empreintes. La reprise après correction du lanceur
prend 18,66 s avec les caches d'inférence Linux ; ce n'est pas une mesure à froid.
La première passe de 181,41 s, arrêtée au rendu, reste conservée. Aucune nouvelle
évaluation musicale ni validation de fenêtre desktop n'est déduite de ce test.

## Approches à comparer

La disponibilité d'un papier ou d'un dépôt ne démontre pas un gain sur notre
corpus. Les métriques de séparation audio ne se substituent pas aux métriques
de transcription et de partition. Vérifier séparément code, poids, licence,
compatibilité et inférence locale avant d'inscrire une méthode au classement.

| Approche | Intérêt | État vérifié / prochain contrôle |
|---|---|---|
| ADTOF sur mix, sur batterie isolée, fusion | Baseline et complémentarité des détections | Déjà explorés ; conserver les activations en cache et les résultats antérieurs |
| HTDemucs FT Drums, puis BS/MelBand RoFormer ou SCNet adaptés à la batterie | Séparation plus propre avant le même détecteur | Poids FT Drums publics identifiés ; sélectionner des checkpoints batterie précis, pas seulement une famille d'architectures |
| ADT_STR (2026) | Autre détecteur Transformer, indépendant d'ADTOF | Dépôt public, Python 3.11 accepté par pyproject ; trois checkpoints publics d'environ 289 Mo chacun ; tau-0.8 et sa configuration téléchargés et vérifiés, inférence à intégrer/tester |
| ADTOF Plus / séparation des éléments du kit | Crash/ride, ouverture du charleston, vélocités | Code identifié ; lien Jarredou cité par l'article en 404 lors du contrôle, poids exacts à retrouver avant de promettre cet essai |
| LarsNet | Séparer grosse caisse, caisse claire, toms, charleston et cymbales | L'amont annonce des poids de 562 Mo, CC BY-NC 4.0 ; pas encore installés |
| MuScriptor small/medium/large | Transcription multi-instrument indépendante, comparaison de la piste batterie | Poids annoncés de 0,412/1,228/5,466 Go ; accès soumis à acceptation Hugging Face, connexion locale confirmée ; accès encore refusé par le Hub au dernier contrôle |
| YourMT3+ | Autre famille de transcription multi-instrument | Code et publication identifiés ; poids, environnement et coût à contrôler |
| Beat This! autres seeds, puis autre suivi rythmique | Robustesse des premiers temps et signatures | final0 déjà utilisé ; final1/final2 publics, environ 78 Mo chacun ; priorité après la détection des coups |
| DrumScript, transitoires, swing/triolets | Baseline DSP et post-traitements audio ciblés | Plusieurs essais historiques ; gains non établis, distinguer moteurs indépendants et variantes de règles |

Sources primaires consultées le 23 octobre 2026 :

- [ADT_STR : article](https://arxiv.org/abs/2601.09520), [code](https://github.com/pier-maker92/ADT_STR), [poids](https://huggingface.co/Pierfrancesco/adt-str).
- [ADTOF Plus : code](https://github.com/xavriley/adtof_plus_drum_transcription), [article](https://arxiv.org/abs/2509.24853).
- [Séparation : modèles préentraînés MSST](https://github.com/ZFTurbo/Music-Source-Separation-Training/blob/main/docs/pretrained_models.md).
- [LarsNet](https://github.com/polimi-ispl/larsnet).
- [MuScriptor : code et accès local](https://github.com/muscriptor/muscriptor), [conditions des poids small](https://huggingface.co/MuScriptor/muscriptor-small), [résultats des auteurs](https://kyutai.org/blog/2026-07-10-muscriptor/).
- [YourMT3+](https://github.com/mimbres/YourMT3), [publication](https://ieeexplore.ieee.org/document/10734819/).
- [Beat This!](https://github.com/CPJKU/beat_this).

Plusieurs poids sont accessibles pour la recherche locale sous des licences
non commerciales. Leur disponibilité ne vaut pas autorisation de redistribution
ou d'intégration commerciale ; conserver `THIRD_PARTY_NOTICES.md` comme cadre.

## Proposition de campagne bornée

1. Vérifier les inférences CPU/GPU et le parcours audio→PDF ; mesurer le temps
   par minute audio avant de choisir le volume de travail.
2. Figer le protocole, les cas de développement/contrôle, la baseline et au plus
   douze configurations candidates pour cette nouvelle campagne. Conserver les
   compteurs et résultats des campagnes précédentes.
3. Préparer les nouvelles références uniquement côté vérification ; garder les
   zones ambiguës non évaluables et la saisie non validée humainement explicite.
4. Tester d'abord les nouvelles familles de détection/séparation. Réutiliser les
   caches pour les seuils et limiter les combinaisons aux méthodes prometteuses.
   Qualifier les installations sur des extraits courts, puis comparer les
   méthodes retenues sur les morceaux complets ; les extraits ne prouvent pas
   la qualité sur un morceau entier.
5. Comparer F1 des coups, F1 mesure+temps, barres, lisibilité du PDF et coût ;
   geler les paramètres avant le contrôle réservé. Publier aussi les échecs.
6. Budget accepté : cinq heures à partir du lancement, une inférence lourde
   à la fois, arrêt des nouveaux téléchargements/runs sous 20 Gio libres,
   arrêt après deux échecs techniques identiques d'une piste. Chaque essai a
   un timeout et conserve commande, versions, hashes, durée et sorties figées.

La recherche et la vérification peuvent avancer avec les entrées disponibles.
La validation humaine des nouvelles saisies et certaines conventions de notation
restent des limites du jugement musical. Pour MuScriptor, l'utilisateur doit
accepter les conditions du modèle et authentifier Hugging Face sur le serveur ;
ne pas transmettre de jeton dans le chat. Les audios restent locaux.

La CLI Hugging Face est installée dans l'environnement de recherche. Après
acceptation sur les pages des variantes souhaitées :

```sh
cd /home/gaelcado/projects/christophe-avon
work/linux-runtime/envs/research-rocm/bin/hf auth login
```

Les poids ADT_STR sont sous `work/models/adt-str/setting-tau-0.8/`, révision Hub
`a33c5c6b191a4ca1e0f6dc22140947485eb36ce8` ; empreintes dans
`work/readiness-20261023/adt-str-download.json`. Ne pas interpréter leur
téléchargement comme un succès d'inférence ou un gain musical.


## Contrôle préalable renforcé

Le 23 octobre au soir : 274 tests logiciels réussis (9,22 s), contrôle réel
`verify_final` réussi sur la sortie Linux (trois pages, 1 162 coups MIDI),
lecture indépendante des 86 mesures MusicXML réussie. Les 1 151 attaques écrites
correspondent aux collisions regroupées et déclarées par la gravure ; ce n'est
pas une preuve de fidélité. Vérification JSON/MIDI renforcée sur instruments et
instants, au-delà du simple nombre de coups.

Les scripts historiques de comparaison ont été corrigés : précision/F1 N/A pour
les références manuelles simplifiées, N/A conservés dans les tableaux, cohorte
complète obligatoire, échecs visibles, intégrité obligatoire avant comparaison,
erreurs détaillées réservées au vérificateur. Une référence non validée ne
permet aucune promotion automatique du produit. Les anciens scores restent
historiques et ne sont pas directement comparables à ce protocole corrigé.

`lab/scripts/campaign_guard.py` borne les commandes lourdes : échéance persistante
non renouvelable, une tâche à la fois, seuil de 20 Gio libres, mémoire 12 Gio,
arrêt du groupe de processus par systemd. Un vrai processus de 20 s a été arrêté
après 2,14 s avec un budget de 2 s ; une commande normale passe. Tous les
 téléchargements, installations et inférences de la campagne utilisent ce garde.
La phase de recherche conserve au plus douze configurations candidates, avec
journal explicite et arrêt d'une piste après deux échecs identiques.

L'utilisateur a accepté les conditions MuScriptor dans la conversation ; le Hub
renvoie encore GatedRepoError pour les trois variantes. La validation effective
des formulaires sur Hugging Face reste nécessaire ; elle ne bloque pas ADT_STR
ni les modèles publics. Aucun jeton n'est enregistré dans les rapports.
