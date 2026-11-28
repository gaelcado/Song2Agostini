"""Same-directory engraving lifecycle, synthetic MIDI and renderer only."""
import json
from pathlib import Path

import pretty_midi
import pytest

from drum_lab import engraving, pagination
from render_fixture import fake_export


def contents(folder):
    return {str(path.relative_to(folder)): path.read_bytes()
            for path in folder.rglob('*') if path.is_file()}


@pytest.fixture
def rerender_case(tmp_path, monkeypatch):
    midi = pretty_midi.PrettyMIDI(initial_tempo=120)
    drum = pretty_midi.Instrument(0, is_drum=True)
    drum.notes = [pretty_midi.Note(90, pitch, start, start + .1)
                  for pitch, start in [(36, 0.), (42, .5), (38, 2.), (36, 4.)]]
    midi.instruments = [drum]
    source = tmp_path / 'raw.mid'
    midi.write(str(source))
    out = tmp_path / 'notation'
    state = {'calls': 0, 'fail_calls': set()}

    def render(command, env, folder):
        state['calls'] += 1
        number = state['calls']
        (folder / 'renderer.log').write_text(f'synthetic export {number}')
        if number in state['fail_calls']:
            (folder / 'score.pdf').write_bytes(b'%PDF-incomplete-diagnostic')
            raise RuntimeError(f'synthetic renderer failure {number}')
        fake_export(command)
        # Different bytes prove that each success uses a new renderer export.
        (folder / 'score.pdf').write_bytes(f'%PDF-fresh-export-{number}'.encode())
        return 1

    monkeypatch.setattr(engraving, 'renderer', lambda: '/fake/mscore')
    monkeypatch.setattr(pagination.rendering, 'render', render)

    def engrave():
        return engraving.engrave(source, {'bpm': 120, 'duration_seconds': 6}, out, compact=False)

    return out, source, state, engrave


def test_two_engraves_in_same_output_preserve_previous_attempt_and_publish_fresh(rerender_case):
    out, source, state, engrave = rerender_case
    original_midi = source.read_bytes()
    first = engrave()
    previous = contents(out / 'pagination')
    first_pdf = (out / 'score.pdf').read_bytes()
    second = engrave()

    archive = out / 'pagination-history/attempt-0001'
    assert contents(archive) == previous
    assert len(list((out / 'pagination-history').iterdir())) == 1
    assert state['calls'] == 2
    assert first['status'] == second['status'] == 'draft_rendered'
    assert (out / 'score.pdf').read_bytes() != first_pdf
    assert (out / 'score.pdf').read_bytes() == (out / 'pagination/probe/score.pdf').read_bytes()
    report = json.loads((out / 'pagination/report.json').read_text())
    assert report['status'] == 'passed'
    assert report['archived_previous_attempt'] == str(archive)
    assert second['pagination'] == report
    assert source.read_bytes() == original_midi


def test_retry_after_first_renderer_failure_preserves_failed_diagnostics(rerender_case):
    out, _, state, engrave = rerender_case
    state['fail_calls'].add(1)
    with pytest.raises(RuntimeError, match='synthetic renderer failure 1'):
        engrave()
    failed = contents(out / 'pagination')
    assert json.loads((out / 'pagination/report.json').read_text())['status'] == 'failed'
    assert not (out / 'score.pdf').exists()
    assert not (out / 'notation.json').exists()

    result = engrave()
    assert result['status'] == 'draft_rendered'
    assert contents(out / 'pagination-history/attempt-0001') == failed
    assert (out / 'pagination-history/attempt-0001/probe/score.pdf').read_bytes() == b'%PDF-incomplete-diagnostic'
    assert json.loads((out / 'pagination/report.json').read_text())['status'] == 'passed'


def test_failed_second_engrave_never_reuses_old_success_and_next_retry_is_fresh(rerender_case):
    out, _, state, engrave = rerender_case
    engrave()
    successful = contents(out / 'pagination')
    state['fail_calls'].add(2)
    with pytest.raises(RuntimeError, match='synthetic renderer failure 2'):
        engrave()
    failed = contents(out / 'pagination')
    assert not (out / 'score.pdf').exists()
    assert not (out / 'notation.json').exists()
    report = json.loads((out / 'pagination/report.json').read_text())
    assert report['status'] == 'failed'
    assert report['error']['type'] == 'RuntimeError'
    assert contents(out / 'pagination-history/attempt-0001') == successful

    engrave()
    assert state['calls'] == 3
    assert contents(out / 'pagination-history/attempt-0001') == successful
    assert contents(out / 'pagination-history/attempt-0002') == failed
    assert (out / 'score.pdf').read_bytes() == b'%PDF-fresh-export-3'
    assert json.loads((out / 'pagination/report.json').read_text())['status'] == 'passed'


def test_publication_failure_moves_new_partial_pdf_to_diagnostics_without_deletion(rerender_case, monkeypatch):
    out, _, _, engrave = rerender_case
    engrave()
    successful = contents(out / 'pagination')
    copy = pagination.shutil.copy2

    def fail_after_pdf(source, destination):
        if Path(destination) == out / 'score.mpos':
            raise OSError('synthetic final copy failure')
        return copy(source, destination)

    monkeypatch.setattr(pagination.shutil, 'copy2', fail_after_pdf)
    with pytest.raises(OSError, match='synthetic final copy failure'):
        engrave()
    assert not (out / 'score.pdf').exists()
    assert not (out / 'notation.json').exists()
    assert (out / 'pagination/failed-publication/score.pdf').read_bytes() == b'%PDF-fresh-export-2'
    assert contents(out / 'pagination-history/attempt-0001') == successful
    assert json.loads((out / 'pagination/report.json').read_text())['status'] == 'failed'
