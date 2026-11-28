"""Minimal renderer-contract fixture for PDF plus visible-measure positions.

This simulates a six-system page capacity; it does not model MuseScore engraving
or constitute a visual benchmark. Production layout is checked on real PDFs.
"""
import json
from pathlib import Path
from types import SimpleNamespace
import xml.etree.ElementTree as ET


def fake_export(command, **_kwargs):
    if '-j' not in command:
        Path(command[command.index('-o') + 1]).write_bytes(b'%PDF-test')
        return SimpleNamespace(returncode=0)
    jobs = json.loads(Path(command[command.index('-j') + 1]).read_text())
    for job in jobs:
        measures = ET.parse(job['in']).findall('./part/measure')
        positions = ET.Element('score'); elements = ET.SubElement(positions, 'elements')
        index = ident = page = system = column = 0
        while index < len(measures):
            measure = measures[index]; printing = measure.find('print')
            if ident and printing is not None and (printing.get('new-system') == 'yes' or printing.get('new-page') == 'yes'):
                if printing.get('new-page') == 'yes' or system + 1 >= (5 if page == 0 else 6):
                    page += 1; system = 0
                else:
                    system += 1
                column = 0
            ET.SubElement(elements, 'element', id=str(ident), page=str(page),
                          x=str(50 + column*200), y=str(100 + system*100), sx='150', sy='30')
            index += int(measure.findtext('attributes/measure-style/multiple-rest', '1'))
            column += 1; ident += 1
        for filename in job['out']:
            path = Path(filename)
            if path.suffix == '.pdf':
                path.write_bytes(b'%PDF-test')
            elif path.suffix == '.mpos':
                ET.ElementTree(positions).write(path)
            else:
                raise ValueError('Unexpected simulated export format')
    return SimpleNamespace(returncode=0)
