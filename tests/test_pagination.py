"""Pure proposal-A tests. No MuseScore process or real reference is used."""
import copy
import json
import xml.etree.ElementTree as ET

import pytest


from drum_lab import pagination as layout


@pytest.mark.parametrize('observed', [[9,11,12,1], [9,11,11,11,11,2], [9,12,7], [10,12,12,12]])
def test_balance_preserves_physical_system_and_page_counts_without_final_widow(observed):
    counts = layout.balanced_counts(observed)
    assert len(counts) == len(observed) and sum(counts) == sum(observed)
    assert counts[0] <= observed[0] and min(counts) >= 3
    assert max(counts[1:]) - min(counts[1:]) <= 1


def test_balance_respects_first_page_title_capacity_and_short_documents():
    assert layout.balanced_counts([4,12,1])[0] <= 4
    assert min(layout.balanced_counts([4,12,1])) >= 3
    assert layout.balanced_counts([1]) == [1]
    assert layout.balanced_counts([1,1]) == [1,1]


def score(count=6):
    root = ET.Element('score-partwise'); part = ET.SubElement(root, 'part', id='P1')
    for index in range(count):
        measure = ET.SubElement(part, 'measure', number=str(index+1))
        ET.SubElement(measure, 'print', **({'new-page':'yes'} if index == count-1 else {'new-system':'yes'}))
        note = ET.SubElement(measure, 'note'); ET.SubElement(note, 'rest'); ET.SubElement(note, 'duration').text = '16'
    return root


def mpos(pages):
    root = ET.Element('score'); elements = ET.SubElement(root, 'elements')
    for index, page in enumerate(pages):
        position = sum(p == page for p in pages[:index])
        ET.SubElement(elements, 'element', id=str(index), page=str(page), x='10', y=str(position*100), sx='300', sy='30')
    return root


def test_multimeasure_rests_map_to_visible_mpos_ids_and_never_to_hidden_measures():
    root = score(5); first = root.find('./part/measure')
    attributes = ET.SubElement(first, 'attributes'); style = ET.SubElement(attributes, 'measure-style')
    ET.SubElement(style, 'multiple-rest').text = '3'
    visible = layout.visible_measures(root)
    assert visible == [0,3,4]
    systems = layout.physical_systems(mpos([0,0,1]), visible)
    assert [s['measures'] for s in systems] == [[0],[3],[4]]
    with pytest.raises(ValueError, match='différentes'):
        layout.physical_systems(mpos([0,1]), visible)


def test_same_page_y_is_one_system_and_invalid_geometry_or_order_is_rejected():
    positions = mpos([0,0,1]); items = positions.findall('./elements/element')
    items[1].set('y', '0'); items[1].set('x', '320')
    assert [s['measures'] for s in layout.physical_systems(positions, [0,1,2])] == [[0,1],[2]]
    for key, value in [('y','nan'), ('sy','0'), ('id','0'), ('x','5')]:
        bad = copy.deepcopy(positions); bad.findall('./elements/element')[1].set(key, value)
        with pytest.raises(ValueError):
            layout.physical_systems(bad, [0,1,2])


def test_locking_changes_only_print_instructions_and_preserves_input():
    original = score(); signature = layout.musical_signature(original)
    probe = layout.automatic_pages(original)
    assert not probe.findall('.//print[@new-page]')
    systems = layout.physical_systems(mpos([0,0,0,0,0,1]), list(range(6)))
    updated = layout.lock_physical_layout(probe, systems, [3,3])
    assert layout.musical_signature(updated) == signature
    assert layout.musical_signature(original) == signature
    assert original.find('./part/measure[@number="6"]/print').get('new-page') == 'yes'
    assert updated.find('./part/measure[@number="4"]/print').get('new-page') == 'yes'
    assert len(updated.findall('.//print[@new-page]')) == 1


@pytest.mark.parametrize('bad_final', [False, True])
def test_paginate_publishes_only_when_final_geometry_matches_plan(tmp_path, monkeypatch, bad_final):
    xml = tmp_path / 'score.musicxml'; ET.ElementTree(score()).write(xml)
    midi = tmp_path / 'quantized.mid'; midi.write_bytes(b'unchanged MIDI fixture')
    original_xml, original_midi = xml.read_bytes(), midi.read_bytes()
    calls = []
    def export(xml_path, folder, _engine, _env):
        calls.append(folder.name); folder.mkdir()
        root = ET.parse(xml_path).getroot()
        if folder.name == 'probe' or bad_final:
            pages = [0,0,0,0,0,1]
        else:
            page = 0; pages = []
            for measure in root.findall('./part/measure'):
                if measure.find('print').get('new-page') == 'yes': page += 1
                pages.append(page)
        pdf = folder / 'score.pdf'; pdf.write_bytes(b'%PDF-simulated')
        positions = folder / 'score.mpos'; ET.ElementTree(mpos(pages)).write(positions)
        return pdf, positions, {'command': ['not-executed'], 'attempts': 1}
    monkeypatch.setattr(layout, '_export_pair', export)
    if bad_final:
        with pytest.raises(RuntimeError, match='refusée'):
            layout.paginate(xml, tmp_path, '/fake/mscore', {})
        assert xml.read_bytes() == original_xml
        assert not (tmp_path / 'score.pdf').exists()
        assert json.loads((tmp_path / 'pagination/report.json').read_text())['status'] == 'failed'
    else:
        report = layout.paginate(xml, tmp_path, '/fake/mscore', {})
        assert report['status'] == 'passed' and all(report['checks'].values())
        assert report['actual_systems_per_page'] == [3,3]
        assert (tmp_path / 'score.pdf').is_file()
        assert layout.musical_signature(ET.parse(xml).getroot()) == layout.musical_signature(ET.fromstring(original_xml))
    assert calls == ['probe', 'final']
    assert midi.read_bytes() == original_midi
