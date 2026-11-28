"""Extract a few expanded measures from a generated MusicXML (prediction only).

Used to build the drummer review: no reference, no note is added or changed.
"""
import copy
import json
import xml.etree.ElementTree as ET
from pathlib import Path


def _map_measure(number, segments):
    """Expanded measure number -> number of the written measure (repeat blocks are written once)."""
    for s in segments:
        a, b, t = s['start_measure'], s['block_measures'], s['times']
        if a <= number < a + b * t:
            return a + (number - a) % b
    return number


def legend_lines(source_xml):
    """Text lines of the kit legend / draft notice written above the first measure."""
    first = ET.parse(source_xml).getroot().find('part/measure')
    return [(d.findtext('direction-type/words') or '').strip() for d in first.findall('direction')
            if (d.findtext('direction-type/words') or '').strip()]


def excerpt(source_xml, notation_json, wanted, title, with_legend=True):
    """Return (ElementTree, signature_source, signature_excerpt). Signatures list notes/rests per measure."""
    tree = ET.parse(source_xml)
    root = tree.getroot()
    part = root.find('part')
    measures = part.findall('measure')
    by_number = {m.get('number'): m for m in measures}
    segments = json.loads(Path(notation_json).read_text())['compression_segments'] if notation_json else []
    chosen = []
    for n in wanted:
        key = str(n) if str(n) in by_number else str(_map_measure(n, segments))
        if key not in by_number:
            raise KeyError(f'mesure {n} introuvable dans {source_xml}')
        chosen.append(by_number[key])
    # attributes in force at the first chosen measure (divisions, key, time, clef…)
    merged = {}
    for m in measures:
        for attrs in m.findall('attributes'):
            for child in attrs:
                if child.tag != 'measure-style':
                    merged[child.tag] = child
        if m is chosen[0]:
            break
    first_directions = [d for d in measures[0].findall('direction') if d.find('direction-type/words') is not None and (d.findtext('direction-type/words') or '').strip()]
    new_part = ET.Element('part', id=part.get('id'))
    for i, m in enumerate(chosen):
        c = copy.deepcopy(m)
        c.set('number', str(i + 1))
        for tag in ('print',):
            for e in c.findall(tag):
                c.remove(e)
        for bl in c.findall('barline'):
            if bl.find('repeat') is not None or bl.find('ending') is not None:
                c.remove(bl)
        for attrs in c.findall('attributes'):
            for ms in attrs.findall('measure-style'):
                attrs.remove(ms)
        if i == 0:
            old = c.find('attributes')
            order = ['divisions', 'key', 'time', 'staves', 'clef', 'staff-details']
            attrs = ET.Element('attributes')
            local = {ch.tag: ch for ch in old} if old is not None else {}
            for tag in order:
                src = local.get(tag, merged.get(tag))
                if src is not None:
                    attrs.append(copy.deepcopy(src))
            for tag, src in local.items():
                if tag not in order:
                    attrs.append(copy.deepcopy(src))
            if old is not None:
                c.remove(old)
            c.insert(0, attrs)
            pos = 1
            for d in (first_directions if with_legend else []):
                c.insert(pos, copy.deepcopy(d)); pos += 1
        new_part.append(c)
    root.remove(part)
    root.append(new_part)
    work = root.find('work')
    if work is not None:
        t = work.find('work-title')
        if t is None:
            t = ET.SubElement(work, 'work-title')
        t.text = title
    width = root.find('defaults/page-layout/page-width')
    if width is not None:
        width.text = '1700'  # five measures on one system for readability; notes untouched
    ident = root.find('identification')
    if ident is not None:
        root.remove(ident)
    def sig(ms):
        out = []
        for m in ms:
            items = []
            for n in m.iter('note'):
                p = n.find('pitch')
                items.append((n.find('rest') is not None, None if p is None else (p.findtext('step'), p.findtext('octave'), p.findtext('alter')),
                              n.findtext('notehead'), n.findtext('duration'), n.find('chord') is not None))
            out.append(items)
        return out
    return ET.ElementTree(root), sig(chosen), sig(new_part.findall('measure'))
