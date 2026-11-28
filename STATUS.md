# Où en est Song2Agostini ?

L'application produit à partir d'un morceau une partition de batterie : un PDF, un MusicXML et des MIDI. Tout le calcul
se fait sur l'ordinateur.

**La sortie reste un brouillon.** Sa fidélité n'a pas de pourcentage validé. Un batteur l'a relue le 16 novembre 2026 :
les premiers passages étaient proches, les autres étaient à revoir entièrement. C00 reste le profil livré. Les profils
expérimentaux des recherches de novembre (F1, SYN, TOM) n'ont pas été retenus.

## Livraison du 28 novembre 2026

- **Mac (puce Apple) :** `Song2Agostini-macos-arm64.dmg`, 1,37 Go, moteurs, modèles, FFmpeg et MuseScore inclus.
  L'application seule, sans les outils du système, a transformé un morceau réel en PDF, MusicXML et MIDI en 99 s. Non
  notarisée : à la première ouverture, il faut cliquer sur « Ouvrir quand même » dans Réglages Système (voir le LISEZ-MOI).
- **Windows 10/11 (64 bits) :** `Song2Agostini-windows-x64.zip`, même contenu. Vérifié dans une VM Windows 11 depuis le
  zip extrait. Non signé : SmartScreen demande « Exécuter quand même ». Windows 10 et un vrai PC n'ont pas été testés.
- **ADTOF :** l'inférence est maintenant notre propre code (MIT). Elle donne des résultats identiques bit à bit à
  l'ancien port sur six audios réels, et la partition de test est identique (MusicXML et MIDI).
- **Licence des paquets :** distribution gratuite, usage non commercial, à cause des poids ADTOF (CC BY-NC-SA 4.0).
- **Depuis les sources :** un agent installe l'application en suivant [INSTALL.md](INSTALL.md).

Les 401 tests logiciels passent sous Linux. Ces tests ne mesurent pas la qualité musicale. Preuves techniques :
[état du laboratoire](docs/STATUS.md), [applications natives](docs/packaging.md),
[livraison Windows](docs/livraison-windows.md) et [compatibilité](docs/platform-support.md).
