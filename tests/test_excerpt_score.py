import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lab/scripts'))
import excerpt_score  # noqa: E402


def _score(path):
    measures = ''.join(
        f'<measure number="{n}">' + ('<attributes><divisions>4</divisions><time><beats>4</beats><beat-type>4</beat-type></time>'
                                      '<clef><sign>percussion</sign></clef></attributes>' if n == 1 else '')
        + f'<note><unpitched><display-step>C</display-step><display-octave>{n}</display-octave></unpitched><duration>4</duration></note></measure>'
        for n in (1, 2, 5)  # measures 3-4 are a repeated block written once
    )
    path.write_text(f'<score-partwise><work><work-title>x</work-title></work><part-list/><part id="P1">{measures}</part></score-partwise>')


def test_excerpt_keeps_notes_and_attributes_and_maps_repeats(tmp_path):
    src = tmp_path / 's.musicxml'
    _score(src)
    notation = tmp_path / 'n.json'
    notation.write_text(json.dumps({'compression_segments': [{'start_measure': 1, 'block_measures': 1, 'times': 1},
                                                              {'start_measure': 2, 'block_measures': 1, 'times': 3},
                                                              {'start_measure': 5, 'block_measures': 1, 'times': 1}]}))
    tree, before, after = excerpt_score.excerpt(src, notation, [3, 4, 5], 'T')
    assert before == after
    measures = tree.getroot().findall('./part/measure')
    assert [m.get('number') for m in measures] == ['1', '2', '3']
    assert measures[0].find('attributes/time/beats').text == '4'  # attributes carried to the first excerpt measure
    assert tree.getroot().findtext('work/work-title') == 'T'


def test_missing_measure_raises(tmp_path):
    src = tmp_path / 's.musicxml'
    _score(src)
    try:
        excerpt_score.excerpt(src, None, [9], 'T')
    except KeyError:
        return
    raise AssertionError('KeyError expected')
