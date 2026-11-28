"""Private verifier: freeze alignment once, then score immutable candidate runs.

Only --public output may be returned to the research process. This tool never
creates a validated human reference and cannot promote an experimental model.
"""
import argparse
from pathlib import Path
import time
from drum_lab.files import digest,load,write
from drum_lab.final_verification import verify_final
import drum_lab.evaluation as event_evaluation
import drum_lab.final_verification as final_verification
import alignment_search
import score_check
import midi_check


PUBLIC_PROTOCOL_FIELDS = ('reference_protocol_version', 'metric_protocol_version',
                          'metadata_reader_policy', 'bar_ownership_policy',
                          'metadata_normalization_applied_uniformly')


def public_projection(report):
    """Expose aggregate metrics and declared protocol labels only."""
    public = {key: report[key] for key in ('detection_50ms', 'detection_25ms',
              'written_70ms', 'written_bar_position', 'barlines_100ms',
              'bars_identical', 'reference_status', 'selection_eligible')}
    public.update({key: report[key] for key in PUBLIC_PROTOCOL_FIELDS if key in report})
    return public


def source_hashes():
    return {'campaign_verify': digest(__file__), **{name: digest(module.__file__) for name, module in {
        'score_check': score_check,
        'midi_check': midi_check, 'alignment_search': alignment_search,
        'midi_metadata': midi_check.metadata_reader,
        'event_evaluation': event_evaluation, 'final_verification': final_verification}.items()}}


def validate_scored_paths(run, production):
    """The files scored must be the exact artifacts checked for integrity."""
    for key, name in {'musicxml': 'score.musicxml', 'raw_midi': 'raw.mid',
                      'midi': 'quantized.mid', 'pdf': 'score.pdf'}.items():
        if Path(production['artifacts'][key]).resolve() != (run / name).resolve():
            raise ValueError('Artefact vérifié différent du fichier évalué')


def main():
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest='action',required=True)
    freeze=sub.add_parser('freeze');freeze.add_argument('--reference',required=True)
    freeze.add_argument('--audio',required=True);freeze.add_argument('--kind',choices=['manual','midi0','midi'],required=True)
    freeze.add_argument('--out',required=True)
    score=sub.add_parser('score');score.add_argument('--frozen',required=True)
    score.add_argument('--run',required=True);score.add_argument('--out',required=True);score.add_argument('--public',required=True)
    a=p.parse_args()
    started=time.monotonic();sources=source_hashes()
    if a.action=='freeze':
        if Path(a.out).exists():raise ValueError('Référence déjà figée ; remplacement interdit')
        inputs={'audio_sha256':digest(a.audio),'reference_sha256':digest(a.reference)}
        if a.kind=='manual':frozen=score_check.prepare_reference(a.reference,a.audio)
        else:frozen=midi_check.prepare_reference(a.reference,a.audio,offset='0' if a.kind=='midi0' else 'auto')
        if inputs!={'audio_sha256':digest(a.audio),'reference_sha256':digest(a.reference)} or sources!=source_hashes():
            raise ValueError('Entrée ou code modifié pendant préparation')
        frozen.update(**inputs,preparer_sources_sha256=sources,
                      preparation_seconds=time.monotonic()-started,
                      preparer_sha256=digest(score_check.__file__ if a.kind=='manual' else midi_check.__file__))
        write(a.out,frozen)
        print('Alignement figé indépendamment des prédictions ; référence non validée humainement.')
        return
    frozen_sha256=digest(a.frozen)
    frozen=load(a.frozen);run=Path(a.run);production=load(run/'production.json')
    validate_scored_paths(run, production)
    if production['audio_sha256']!=frozen['audio_sha256']:raise ValueError('Audio différent de la référence figée')
    paths=[run/n for n in ('events.json','raw.mid','quantized.mid','score.musicxml','score.pdf','production.json')]
    before={str(path):digest(path) for path in paths}
    integrity=verify_final(run)
    if integrity['integrity']!='passed':raise ValueError('Intégrité de la candidate échouée')
    report=score_check.compare(frozen['events'],frozen['bars'],run,frozen['lo'],frozen['hi'],
                               excluded=frozen['excluded'],absence_evaluable=frozen['absence_evaluable'])
    if before!={str(path):digest(path) for path in paths}:raise ValueError('Candidate modifiée pendant vérification')
    if frozen_sha256!=digest(a.frozen) or sources!=source_hashes():
        raise ValueError('Référence figée ou code modifié pendant vérification')
    report.update(frozen['metadata'],frozen_sha256=frozen_sha256,run_sha256=before,
                  evaluator_sources_sha256=sources,verification_seconds=time.monotonic()-started)
    write(a.out,report)
    public=public_projection(report)
    public.update(status='ok',integrity='passed',frozen_sha256=frozen_sha256,
                  evaluator_sources_sha256=sources,verification_seconds=report['verification_seconds'],
                  run=str(run),evaluation_status='provisional_not_human_validated')
    write(a.public,public);print('Vérification terminée ; agrégats publiés, détails privés.')


if __name__=='__main__':main()
