# Développement sur server-cado

Le dossier de travail principal est désormais
`/home/gaelcado/projects/christophe-avon` sur `server-cado`.
Le checkout du Mac est conservé, avec ses originaux et ses environnements macOS.
Faire les prochains commits depuis le serveur ; récupérer ensuite les changements
avec Git sur le Mac avant d'y reprendre du travail.
L'identité de commit est configurée dans le dépôt serveur. L'authentification
GitHub du Mac n'est pas copiée : le serveur peut lire le dépôt public, mais
nécessite sa propre connexion GitHub pour pousser les prochains commits.

```sh
ssh server-cado
cd ~/projects/christophe-avon
.venv/bin/python -m pytest -q
bash scripts/dev-server-cado.sh serve --port 8765
```

Depuis un autre terminal du Mac :

```sh
ssh -N -L 8765:127.0.0.1:8765 server-cado
```

Ouvrir ensuite `http://127.0.0.1:8765`. Le serveur de l'application écoute
uniquement sur la boucle locale. Le script utilise directement `src/` : les
modifications Python et web sont prises en compte au prochain lancement.

## Runtime et fichiers privés

Python 3.11 est installé pour cet utilisateur, sans modification du Python
système. Les environnements Linux sont sous `work/linux-runtime/envs/` ;
`.venv` pointe vers l'environnement app. Le runtime Linux est distinct des
preuves d'installation historiques copiées depuis le Mac.

Les données, références, sorties, caches et médias du site ont été transférés
directement par SSH, hors Git. Les poids existants sont réutilisés ; aucun audio
n'est envoyé à un service de transcription. `public/audio/`, `public/images/`,
`files/` et `storage/` du site restent privés. Un clone public seul n'a donc pas
les médias nécessaires pour reproduire le site complet.

Les environnements macOS, bundles `dist/`, applications `.app` et images `.dmg`
ne sont pas copiés sur Linux. Les anciens rapports peuvent conserver des chemins
absolus du Mac comme provenance ; ils ne sont pas réécrits. Les liens symboliques
absolus internes au projet sont adaptés dans la copie serveur seulement.

Diagnostic du runtime :

```sh
.venv/bin/python scripts/bootstrap.py --check --runtime-root work/linux-runtime
```

Lors du transfert initial, le diagnostic était en échec faute de FFmpeg,
FFprobe et MuseScore. Ces outils ont été ajoutés localement le 23 octobre au
soir sous `work/linux-runtime/tools/` ; le diagnostic est désormais au vert.
La suite logicielle ne valide pas une transcription musicale. Voir le
[bilan de préparation de la recherche](preparation-recherche-2026-10-23.md)
pour les preuves de rendu Linux, le GPU et les ressources disponibles.

Le service Qwen a été arrêté temporairement avec l'accord de l'utilisateur pour
réserver la machine à Song2Agostini. Après les essais, sa remise en route se fait
avec `systemctl --user start qwen27b-fast64.service`. Les poids Strata ont été
supprimés sur demande explicite ; ils devront être retéléchargés pour réutiliser
ce modèle.

## Site Christophe Arent

Node 24 est déjà disponible sur le serveur. Les dépendances sont reconstruites
avec `npm ci` ; `npm run build` génère les pages. Le serveur de vente n'est pas
lancé en permanence et aucun webhook Stripe n'est activé pendant la migration.

```sh
cd ~/projects/christophe-avon/site-christophe-arent
npm ci
npm run build
```

## Préférence utilisateur pour les accès modèles — 23 octobre 2026

En cas de formulaire Hugging Face bloquant : utiliser Zeron MCP pour une session
sur le Mac utilisateur, modèle Claude Opus 5.5 medium, puis Computer use.
Champs indiqués par l’utilisateur : Company = `Not applicable`, Entity = `Other`.
L’acceptation des conditions des modèles pour cette recherche locale est autorisée.
Ne pas afficher ni transmettre les tokens dans le chat. Cette procédure dépend
des outils effectivement disponibles sur le Mac ; une capture seule ne permet
pas de piloter le navigateur.
