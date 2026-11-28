# Composants tiers et conditions de distribution

La licence MIT du dépôt couvre le code propre à Song2Agostini, y compris le code d’inférence ADTOF
(`scripts/adtof_frame_rnn.py`). Elle ne remplace pas les licences des modèles et outils tiers. Aucun enregistrement ni
partition de référence n’est publié. Ce qui suit est notre lecture des licences, pas un avis juridique.

**Applications Mac et Windows : distribution gratuite, usage non commercial.** Elles embarquent les poids ADTOF, sous
licence CC BY-NC-SA 4.0. On peut donc les partager et les publier, mais pas les vendre ni les intégrer à une offre
payante.

| Composant | Usage | Licence et conditions |
|---|---|---|
| [ADTOF](https://github.com/MZehren/ADTOF) (Zehren, Alunno, Bientinesi) | Poids du détecteur de coups | CC BY-NC-SA 4.0 : attribution, pas d’usage commercial, partage dans les mêmes conditions. Conversion PyTorch des poids prise telle quelle chez [ADTOF-pytorch](https://github.com/xavriley/ADTOF-pytorch) (fichier non modifié, SHA-256 dans `configs/adtof-model.json`). Aucun code de ce port n’est utilisé ni distribué. |
| [Demucs](https://github.com/adefossez/demucs/blob/main/LICENSE) | Isolation de la batterie | Code MIT ; déclaration MIT générale du dépôt pour les poids. |
| [Beat This](https://github.com/CPJKU/beat_this#license) | Temps et premiers temps | Code et poids MIT. |
| [MuseScore 4.6.5](https://github.com/MuseScore/MuseScore/blob/v4.6.5/LICENSE.txt) | Rendu PDF | GPL-3.0. Binaire officiel non modifié ; source de la version exacte désignée dans le paquet (`source-provenance/musescore`). |
| [FFmpeg](https://ffmpeg.org/legal.html) | Lecture audio | GPL-3.0 (builds Homebrew sur Mac, gyan.dev sur Windows). Sources de FFmpeg et des bibliothèques GPL/LGPL incluses désignées dans `licenses/ffmpeg/NOTICE.txt`. |
| [Qt for Python / PySide6](https://doc.qt.io/qtforpython-6/licenses.html) | Fenêtre native | LGPL-3.0 ; bibliothèques non modifiées et chargées dynamiquement, donc remplaçables. QtWebEngine inclut ses propres notices. |

Chaque paquet contient les textes de licence (`runtime/licenses/`), les adresses des sources (`runtime/source-provenance/`)
et un manifeste `distribution-manifest.json` avec les empreintes de chaque composant.

L’installation depuis les sources télécharge chaque composant chez son éditeur, aux versions et empreintes figées dans
`configs/`.

## Modèles expérimentaux locaux — campagne du 23 octobre 2026

Ces composants sont étudiés hors du produit distribué. Code amont, poids et
archives restent sous `work/`, exclus de Git ; les adaptateurs du laboratoire
ne les embarquent pas. Les empreintes et révisions sont conservées dans le
dossier privé de campagne.

| Composant | État des déclarations consultées |
|---|---|
| [ADT_STR](https://github.com/pier-maker92/ADT_STR) | Code CC BY-SA 4.0. Le Hub `Pierfrancesco/adt-str` ne déclare pas de champ licence au contrôle ; ne pas déduire une autorisation distincte de redistribution des poids. |
| [HTDemucs FT](https://github.com/adefossez/demucs) | Checkpoint batterie officiel ; mêmes réserves code/poids que Demucs ci-dessus. |
| [LarsNet](https://github.com/polimi-ispl/larsnet) | Les auteurs déclarent les checkpoints CC BY-NC 4.0. |
| [MuScriptor](https://github.com/muscriptor/muscriptor) | Code MIT ; modèles sous conditions d'accès Hub et licence non commerciale. Accord utilisateur acquis pour la recherche locale. Accès initialement refusé, puis accordé aux trois tailles après validation des formulaires Hugging Face le 23 octobre 2026 ; poids conservés localement. |
| [YourMT3+ — espace de l'auteur](https://huggingface.co/spaces/mimbres/YourMT3) | Carte de l'espace : Apache-2.0. Ne pas traiter cette métadonnée seule comme un audit des droits de chaque checkpoint et de ses données d'entraînement. |
| [MSST / SCNet XL IHF / BS Roformer multistem](https://github.com/ZFTurbo/Music-Source-Separation-Training) | Code du dépôt MIT. Checkpoints téléchargés depuis ses releases officielles ; aucune autorisation distincte de redistribution des poids affirmée ici. Sources, révision et empreintes conservées dans le manifeste privé. |
