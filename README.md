# Song2Agostini

**Un morceau en entrée, une partition de batterie en sortie.**

Vous donnez un enregistrement (MP3, WAV ou FLAC) et Song2Agostini écrit la partie de batterie : une partition PDF
prête à imprimer, un fichier MusicXML à corriger dans MuseScore et un fichier MIDI. L'écriture suit les habitudes
françaises des méthodes Agostini : les cymbales en haut, la grosse caisse et la caisse claire en dessous, les notes
regroupées par temps.

Tout se passe sur votre ordinateur. Aucun morceau n'est envoyé sur internet.

## Ce qu'il faut savoir avant de commencer

- **C'est un brouillon.** L'ordinateur se trompe encore, surtout sur la caisse claire jouée doucement, le charleston
  et les rythmes compliqués. Faites relire la partition par un batteur avant de la donner à un élève.
- **Il faut un peu de patience.** Un morceau de 3 à 4 minutes prend quelques minutes de calcul.
- **Ordinateurs prévus :** Mac avec puce Apple (M1 ou plus récent) et PC Windows 10 ou 11 (64 bits).
- Le projet n'est pas affilié aux éditions Agostini.

## L'installer

**Le plus simple : téléchargez l'application.** Sur la page
[Téléchargements](https://github.com/gaelcado/Song2Agostini/releases/latest), prenez le fichier qui correspond à votre
ordinateur :
- Mac : `Song2Agostini-macos-arm64.dmg` ;
- Windows : `Song2Agostini-windows-x64.zip`.

Ouvrez ensuite le `LISEZ-MOI.txt` qui l'accompagne : il explique l'installation en trois étapes. Rien d'autre n'est à
installer.

**Ou demandez à votre agent** (Claude, Codex, ChatGPT ou un autre assistant qui peut agir sur votre ordinateur).
Copiez-lui ce message :

> Installe Song2Agostini sur cet ordinateur : https://github.com/gaelcado/Song2Agostini
> Suis le fichier INSTALL.md du dépôt jusqu'au bout, vérifie que tout est prêt, puis crée-moi un raccourci pour ouvrir
> l'application. N'envoie aucun audio à un service externe. Dis-moi clairement si une étape est impossible ici.

Prévoyez environ 5 Go d'espace libre et de 10 à 30 minutes selon la connexion.

## L'utiliser

1. Ouvrez Song2Agostini.
2. Glissez un morceau dans la fenêtre, ou cliquez pour le choisir.
3. Cliquez sur **Générer la partition** et attendez la fin du calcul.
4. Lisez la partition, puis cliquez sur **Télécharger le PDF**. **Autres formats** donne le MusicXML et le MIDI.
   **Ouvrir dans MuseScore** ouvre la partition pour la corriger, si MuseScore est installé.

---

## Détails techniques

Cette partie s'adresse surtout à l'agent qui installe l'application.

- **Installation :** [INSTALL.md](INSTALL.md) est la procédure à suivre. Elle utilise Python 3.11 dans des
  environnements isolés, avec FFmpeg et MuseScore. Le détail est dans
  [l'installation technique](docs/installation-technique.md).
- **Fonctionnement :** séparation de la batterie (Demucs), détection des coups (ADTOF), pulsation et mesures (Beat This),
  écriture MusicXML, puis PDF par MuseScore. Le code de l'application est dans `src/drum_lab/`.
- **Applications autonomes Mac et Windows :** elles se construisent avec `packaging/` ([docs/packaging.md](docs/packaging.md),
  [docs/livraison-windows.md](docs/livraison-windows.md)). Elles embarquent les moteurs, les modèles, FFmpeg et MuseScore.
- **Recherche :** les expériences sont dans [lab/](lab/README.md), et l'état des travaux dans [STATUS.md](STATUS.md) et
  [docs/STATUS.md](docs/STATUS.md). Les partitions de référence servent uniquement à la vérification : elles ne sont
  jamais données au moteur.
- **Licences :** le code de ce projet est sous licence MIT, y compris le code d'inférence ADTOF. Les poids du modèle
  ADTOF (Zehren et al.) sont sous licence CC BY-NC-SA 4.0 : l'application est gratuite et réservée à un usage non
  commercial. Les autres composants gardent leurs licences ([THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)). Les
  enregistrements, les références et les résultats ne sont pas dans le dépôt.
