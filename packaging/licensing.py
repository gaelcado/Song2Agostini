"""Licence notices and source pointers shared by the macOS and Windows runtime assemblies.

Song2Agostini packages are distributed free of charge, for non-commercial use: the ADTOF weights are CC BY-NC-SA 4.0.
Third-party binaries (MuseScore, FFmpeg, Qt) are unmodified upstream builds; their corresponding source is designated
by exact version below, as GPL/LGPL require. This file documents our reading of the licences, not legal advice.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

DISTRIBUTION_TERMS = ('Distribution gratuite, usage non commercial : les poids ADTOF sont sous licence '
                      'CC BY-NC-SA 4.0. Le code Song2Agostini est sous licence MIT ; chaque composant tiers garde '
                      'sa licence, dont le texte est joint.')


def adtof_notice():
    spec = json.loads((ROOT / 'configs/adtof-model.json').read_text(encoding='utf-8'))
    return ('ADTOF Frame_RNN — modèle de transcription de batterie.\n'
            'Poids entraînés : M. Zehren, M. Alunno, P. Bientinesi, « High-Quality and Reproducible Automatic Drum\n'
            'Transcription from Crowdsourced Data », Signals 4(4), 2023. https://github.com/MZehren/ADTOF\n'
            'Licence des poids : Creative Commons Attribution - Pas d’utilisation commerciale - Partage dans les mêmes\n'
            'conditions 4.0 (CC BY-NC-SA 4.0), https://creativecommons.org/licenses/by-nc-sa/4.0/\n'
            'Conversion PyTorch des poids : https://github.com/xavriley/ADTOF-pytorch (fichier non modifié, '
            f'SHA-256 {spec["sha256"]}).\n'
            'Code d’inférence : écrit pour Song2Agostini (scripts/adtof_frame_rnn.py), licence MIT. '
            'Aucun code du port n’est inclus.\n')


def source_readme(component, upstream, revision, note=''):
    return (f'Composant : {component}\nVersion : {revision}\nSource correspondante : {upstream}\n'
            + (note + '\n' if note else '')
            + 'Binaire officiel non modifié ; la source de cette version exacte est publiée par son éditeur à '
              'l’adresse ci-dessus.\n')
