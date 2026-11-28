"""Fresh natural pagination when adequate; fixed balanced repair for sparse pages."""
import copy
from functools import lru_cache
import math
from pathlib import Path
import shutil
import xml.etree.ElementTree as ET
from .files import digest, load, source_file, write
from . import rendering

VERSION = 'french-agostini-renderer-natural-or-balanced-v8-B'


def musical_signature(root):
    """Canonical full XML after removing only measure-level print instructions."""
    root = copy.deepcopy(root)
    for measure in root.findall('./part/measure'):
        for printing in measure.findall('print'):
            measure.remove(printing)
    for node in root.iter():
        node.text = node.text.strip() if node.text and node.text.strip() else None
        node.tail = None
    return ET.tostring(root, encoding='utf-8')


def visible_measures(root):
    if len(root.findall('part')) != 1:
        raise ValueError('Une seule partie est requise pour ce prototype')
    measures = root.findall('./part/measure')
    visible, index = [], 0
    while index < len(measures):
        visible.append(index)
        count = int(measures[index].findtext('attributes/measure-style/multiple-rest', '1'))
        if count < 1 or index + count > len(measures):
            raise ValueError('Plage de silence multiple invalide')
        index += count
    return visible


def physical_systems(mpos_root, visible):
    """MuseScore 4.6.5 mpos IDs are consecutive visible-measure indices."""
    elements = mpos_root.findall('./elements/element')
    if len(elements) != len(visible):
        raise ValueError('Mesures visibles mpos/MusicXML différentes ; aucune correspondance devinée')
    systems = []
    for expected, element in enumerate(elements):
        if int(element.get('id', '-1')) != expected:
            raise ValueError('Identifiants mpos non séquentiels')
        page = int(element.attrib['page'])
        x, y, width, height = (float(element.attrib[k]) for k in ('x', 'y', 'sx', 'sy'))
        if page < 0 or not all(math.isfinite(v) for v in (x, y, width, height)) or min(width, height) <= 0:
            raise ValueError('Géométrie mpos invalide')
        if systems and page == systems[-1]['page'] and abs(y - systems[-1]['y']) <= .05:
            if x <= systems[-1]['last_x']:
                raise ValueError('Ordre horizontal mpos invalide')
            systems[-1]['measures'].append(visible[expected])
            systems[-1]['last_x'] = x
            systems[-1]['height'] = max(systems[-1]['height'], height)
        else:
            if systems and (page < systems[-1]['page'] or page == systems[-1]['page'] and y <= systems[-1]['y']):
                raise ValueError('Ordre vertical mpos invalide')
            systems.append({'page': page, 'y': y, 'height': height,
                            'last_x': x, 'measures': [visible[expected]]})
    pages = sorted({system['page'] for system in systems})
    if pages != list(range(len(pages))):
        raise ValueError('Pages mpos non contiguës')
    return systems


def systems_per_page(systems):
    count = max((s['page'] for s in systems), default=-1) + 1
    return [sum(s['page'] == page for s in systems) for page in range(count)]


def balanced_counts(observed):
    """Keep renderer page count; balance actual systems within observed capacity.

    This count model is proposal A only. Geometry and plan are checked again
    after rendering; a geometry-dependent failure never triggers a search loop.
    """
    if not observed or any(type(v) is not int or v < 1 for v in observed):
        raise ValueError('Comptages de systèmes invalides')
    if len(observed) == 1:
        return list(observed)
    pages, total = len(observed), sum(observed)
    minimum = min(3, total // pages)
    # In a two-page score the second page may be only the widow itself. Its
    # observed count is not a capacity; the title-bearing first page supplies
    # a usable lower bound for later pages too.
    capacities = [observed[0]] + [max(observed)] * (pages - 1)
    target = total / pages

    @lru_cache(None)
    def solve(page, remaining):
        if page == pages:
            return (0., ()) if remaining == 0 else None
        best = None
        for count in range(minimum, min(capacities[page], remaining) + 1):
            rest = solve(page + 1, remaining - count)
            if rest is None:
                continue
            value = ((count - target) ** 2 + rest[0], (count,) + rest[1])
            if best is None or value < best:
                best = value
        return best

    solution = solve(0, total)
    if solution is None:
        raise ValueError('Aucun équilibre admissible dans les capacités observées')
    return list(solution[1])


def automatic_pages(root):
    result = copy.deepcopy(root)
    for printing in result.findall('./part/measure/print'):
        if printing.attrib.pop('new-page', None) == 'yes':
            printing.set('new-system', 'yes')
    return result


def lock_physical_layout(root, systems, counts):
    if sum(counts) != len(systems):
        raise ValueError('Plan de pages incompatible avec les systèmes physiques')
    result = copy.deepcopy(root)
    measures = result.findall('./part/measure')
    for printing in result.findall('./part/measure/print'):
        printing.attrib.pop('new-page', None)
        printing.attrib.pop('new-system', None)
    boundaries, cursor = set(), 0
    for count in counts[:-1]:
        cursor += count
        boundaries.add(cursor)
    for index, system in enumerate(systems):
        measure = measures[system['measures'][0]]
        printing = measure.find('print')
        if printing is None:
            printing = ET.Element('print')
            measure.insert(0, printing)
        if index:
            printing.set('new-system', 'yes')
        if index in boundaries:
            printing.set('new-page', 'yes')
    if musical_signature(result) != musical_signature(root):
        raise ValueError('Contenu musical modifié pendant verrouillage')
    return result


def _export_pair(xml_path, folder, engine, env):
    folder.mkdir()
    pdf, mpos = folder / 'score.pdf', folder / 'score.mpos'
    job = folder / 'job.json'
    write(job, [{'in': str(xml_path.resolve()), 'out': [str(pdf.resolve()), str(mpos.resolve())]}])
    command = [engine, '-r', '72', '-j', str(job.resolve())]
    attempts = rendering.render(command, env, folder)
    if not pdf.is_file() or not mpos.is_file():
        raise RuntimeError('MuseScore ne fournit pas PDF et mpos')
    return pdf, mpos, {'command': command, 'attempts': attempts}



def natural_is_adequate(counts):
    if not counts or any(type(n) is not int or n < 1 for n in counts):
        raise ValueError('Comptages de systèmes invalides')
    return len(counts) == 1 or min(counts) >= min(3, sum(counts) // len(counts))


def _fresh_attempt(out):
    """Keep each previous attempt intact; never render into its diagnostics."""
    work = out / 'pagination'
    previous = None
    if work.exists():
        history = out / 'pagination-history'
        history.mkdir(exist_ok=True)
        index = 1
        previous = history / f'attempt-{index:04d}'
        while previous.exists():
            index += 1
            previous = history / f'attempt-{index:04d}'
        work.rename(previous)
    work.mkdir()
    return work, previous


def paginate(xml_path, out, engine, env):
    out = Path(out)
    work, previous = _fresh_attempt(out)
    context = {'version': VERSION, 'module_sha256': digest(source_file(__file__)),
               'archived_previous_attempt': str(previous) if previous else None,
               'reference_used': False}
    write(work / 'report.json', {'status': 'running', **context})
    try:
        report = _paginate(xml_path, out, engine, env, work)
    except BaseException as error:
        # Only the fresh attempt can supply diagnostics or published artifacts.
        report = load(work / 'report.json')
        report.update(context, status='failed', error={'type': type(error).__name__, 'message': str(error)})
        write(work / 'report.json', report)
        if (out / 'score.pdf').exists():
            failed = work / 'failed-publication'
            failed.mkdir()
            (out / 'score.pdf').rename(failed / 'score.pdf')
        raise
    report.update(context)
    write(work / 'report.json', report)
    return report


def _paginate(xml_path, out, engine, env, work):
    xml_path, out = Path(xml_path), Path(out)
    initial_xml_hash = digest(xml_path)
    initial_midi_hash = digest(out / 'quantized.mid')
    initial = ET.parse(xml_path).getroot()
    music = musical_signature(initial)
    visible = visible_measures(initial)
    probe = automatic_pages(initial)
    probe_xml = work / 'probe.musicxml'
    ET.indent(probe)
    ET.ElementTree(probe).write(probe_xml, encoding='utf-8', xml_declaration=True)
    probe_pdf, probe_mpos, probe_export = _export_pair(probe_xml, work / 'probe', engine, env)
    systems = physical_systems(ET.parse(probe_mpos).getroot(), visible)
    observed = systems_per_page(systems)
    write(work / 'physical-systems-probe.json', systems)
    prechecks = {
        'probe_musical_xml_identical': musical_signature(ET.parse(probe_xml).getroot()) == music,
        'probe_quantized_midi_bytes_identical': digest(out / 'quantized.mid') == initial_midi_hash,
        'input_xml_unchanged_during_probe': digest(xml_path) == initial_xml_hash}
    write(work / 'probe-invariants.json', prechecks)
    if not all(prechecks.values()):
        raise RuntimeError('Invariance probe refusée ; aucune répartition ni publication')
    retained = natural_is_adequate(observed)
    jobs = [probe_export]
    if retained:
        # Preserve the exact three freshly exported artifacts; no second import.
        candidate_xml, candidate_pdf, candidate_mpos = probe_xml, probe_pdf, probe_mpos
        final_systems, actual, counts = systems, observed, observed
    else:
        # The tested A algorithm is reused unchanged, before any final export.
        counts = balanced_counts(observed)
        candidate = lock_physical_layout(probe, systems, counts)
        candidate_xml = work / 'candidate.musicxml'
        ET.indent(candidate)
        ET.ElementTree(candidate).write(candidate_xml, encoding='utf-8', xml_declaration=True)
        candidate_pdf, candidate_mpos, final_export = _export_pair(
            candidate_xml, work / 'final', engine, env)
        jobs.append(final_export)
        final_systems = physical_systems(ET.parse(candidate_mpos).getroot(), visible)
        actual = systems_per_page(final_systems)
    checks = {
        **prechecks,
        'musical_xml_identical': musical_signature(ET.parse(candidate_xml).getroot()) == music,
        'physical_system_measure_groups_identical': [s['measures'] for s in systems] == [s['measures'] for s in final_systems],
        'page_counts_match_plan': actual == counts,
        'no_sparse_page_when_possible': min(actual) >= min(3, len(systems) // len(actual)),
        'quantized_midi_bytes_identical': digest(out / 'quantized.mid') == initial_midi_hash,
        'input_xml_unchanged_during_render': digest(xml_path) == initial_xml_hash}
    report = {'status': 'validated_pending_publication' if all(checks.values()) else 'failed', 'version': VERSION,
              'strategy': 'retain_fresh_natural' if retained else 'fixed_A_balance_for_sparse_pages',
              'natural_adequacy_minimum_systems': min(3, len(systems) // len(observed)),
              'checks': checks, 'probe_systems_per_page': observed,
              'planned_systems_per_page': counts, 'actual_systems_per_page': actual,
              'physical_system_count': len(systems), 'renderer_jobs': jobs,
              'relayout_attempted': not retained, 'fallback_used': False,
              'source_xml_sha256': initial_xml_hash, 'source_midi_sha256': initial_midi_hash,
              'module_sha256': digest(source_file(__file__)), 'reference_used': False}
    write(work / 'physical-systems-final.json', final_systems)
    write(work / 'report.json', report)
    if not all(checks.values()):
        raise RuntimeError('Pagination B ou invariance refusée ; aucun fallback')
    source_hashes = {name: digest(path) for name, path in
                     [('score.musicxml', candidate_xml), ('score.pdf', candidate_pdf), ('score.mpos', candidate_mpos)]}
    for name, path in [('score.musicxml', candidate_xml), ('score.pdf', candidate_pdf), ('score.mpos', candidate_mpos)]:
        shutil.copy2(path, out / name)
    published = {name: digest(out / name) for name in source_hashes}
    report['checks']['published_artifacts_match_selected_fresh_export'] = published == source_hashes
    if retained:
        report['checks']['published_xml_pdf_mpos_exact_fresh_probe'] = published == {
            name: digest(path) for name, path in
            [('score.musicxml', probe_xml), ('score.pdf', probe_pdf), ('score.mpos', probe_mpos)]}
    report['status'] = 'passed' if all(report['checks'].values()) else 'failed'
    report['outputs_sha256'] = published
    write(work / 'report.json', report)
    if report['status'] != 'passed':
        raise RuntimeError('Publication B différente de l’export frais ; aucun succès')
    return report
