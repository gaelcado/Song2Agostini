"""Pure B strategy/invariance tests with a fake exporter; no renderer."""
from pathlib import Path
import json
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

from drum_lab import pagination
from drum_lab.pagination import natural_is_adequate, paginate as paginate_b


class PaginationBTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.out = Path(self.temp.name)
        self.xml = self.out / 'score.musicxml'
        (self.out / 'quantized.mid').write_bytes(b'unchanged synthetic midi')

    def fixture(self, counts, final=None, mutate=None):
        root = ET.Element('score-partwise')
        part = ET.SubElement(root, 'part', id='P1')
        for i in range(sum(counts)):
            measure = ET.SubElement(part, 'measure', number=str(i + 1))
            ET.SubElement(measure, 'print', {'new-page': 'yes'})
            ET.SubElement(ET.SubElement(measure, 'note'), 'rest')
        ET.ElementTree(root).write(self.xml)
        original = self.xml.read_bytes()
        calls = []

        def export(xml, folder, engine, env):
            folder.mkdir()
            planned = counts if not calls else final
            if planned is None:
                raise AssertionError('Second export interdit sur naturel adéquat')
            calls.append(folder)
            pdf, mpos = folder / 'score.pdf', folder / 'score.mpos'
            pdf.write_bytes(b'fresh-pdf-' + str(len(calls)).encode())
            root = ET.Element('score')
            elements = ET.SubElement(root, 'elements')
            index = 0
            for page, size in enumerate(planned):
                for line in range(size):
                    ET.SubElement(elements, 'element', id=str(index), page=str(page),
                                  x='10', y=str(20 + 50 * line), sx='100', sy='10')
                    index += 1
            ET.ElementTree(root).write(mpos)
            if mutate:
                mutate(xml, folder)
            return pdf, mpos, {'attempts': 1, 'command': ['fake-export', str(xml)]}

        return export, calls, original

    def test_criterion_uses_existing_minimum_for_short_scores(self):
        for counts in ([1], [9], [2, 1], [2, 2], [3, 4], [9, 11, 12, 12, 11]):
            self.assertTrue(natural_is_adequate(counts))
        for counts in ([3, 1], [9, 11, 12, 1], [9, 11, 11, 11, 11, 2]):
            self.assertFalse(natural_is_adequate(counts))

    def test_invalid_counts_are_refused(self):
        for counts in ([], [0], [True], [1.0], [-1]):
            with self.assertRaises(ValueError):
                natural_is_adequate(counts)

    def test_adequate_uneven_natural_keeps_exact_three_fresh_artifacts(self):
        export, calls, _ = self.fixture([3, 4])
        with patch.object(pagination, '_export_pair', side_effect=export), patch.object(
                pagination, 'balanced_counts', side_effect=AssertionError('Pas d’équilibrage')):
            result = paginate_b(self.xml, self.out, 'fake', {})
        self.assertEqual(len(calls), 1)
        self.assertFalse(result['relayout_attempted'])
        self.assertFalse(result['fallback_used'])
        for name in ('score.pdf', 'score.mpos'):
            self.assertEqual((self.out / name).read_bytes(), (calls[0] / name).read_bytes())
        self.assertEqual(self.xml.read_bytes(), (self.out / 'pagination/probe.musicxml').read_bytes())
        self.assertTrue(all(result['checks'].values()))

    def test_sparse_pages_use_unchanged_A_plan(self):
        export, calls, _ = self.fixture([5, 1], [3, 3])
        original_balancer = pagination.balanced_counts
        with patch.object(pagination, '_export_pair', side_effect=export), patch.object(
                pagination, 'balanced_counts', wraps=original_balancer) as balanced:
            result = paginate_b(self.xml, self.out, 'fake', {})
        balanced.assert_called_once_with([5, 1])
        self.assertEqual(len(calls), 2)
        self.assertEqual(result['actual_systems_per_page'], [3, 3])
        self.assertTrue(result['relayout_attempted'])
        self.assertTrue(all(result['checks'].values()))

    def test_failed_balance_never_publishes_or_retains_probe_as_fallback(self):
        export, calls, original = self.fixture([5, 1], [5, 1])
        with patch.object(pagination, '_export_pair', side_effect=export):
            with self.assertRaises(RuntimeError):
                paginate_b(self.xml, self.out, 'fake', {})
        self.assertEqual(len(calls), 2)
        self.assertFalse((self.out / 'score.pdf').exists())
        self.assertEqual(self.xml.read_bytes(), original)

    def test_probe_musical_violation_stops_before_balance_or_publication(self):
        def mutate(xml, folder):
            tree = ET.parse(xml)
            ET.SubElement(tree.find('./part/measure/note'), 'duration').text = '999'
            tree.write(xml)
        export, calls, original = self.fixture([5, 1], [3, 3], mutate)
        with patch.object(pagination, '_export_pair', side_effect=export), patch.object(
                pagination, 'balanced_counts', side_effect=AssertionError('Aucun plan après violation')):
            with self.assertRaises(RuntimeError):
                paginate_b(self.xml, self.out, 'fake', {})
        self.assertEqual(len(calls), 1)
        self.assertFalse((self.out / 'score.pdf').exists())
        self.assertEqual(self.xml.read_bytes(), original)

    def test_probe_midi_violation_also_blocks_adequate_natural(self):
        def mutate(xml, folder):
            (self.out / 'quantized.mid').write_bytes(b'changed')
        export, calls, original = self.fixture([3, 4], mutate=mutate)
        with patch.object(pagination, '_export_pair', side_effect=export):
            with self.assertRaises(RuntimeError):
                paginate_b(self.xml, self.out, 'fake', {})
        self.assertEqual(len(calls), 1)
        self.assertFalse((self.out / 'score.pdf').exists())
        self.assertEqual(self.xml.read_bytes(), original)

    def test_copy_failure_cannot_leave_a_success_report(self):
        export, calls, _ = self.fixture([3, 4])
        with patch.object(pagination, '_export_pair', side_effect=export), patch(
                'drum_lab.pagination.shutil.copy2', side_effect=OSError('copy refused')):
            with self.assertRaises(OSError):
                paginate_b(self.xml, self.out, 'fake', {})
        self.assertNotEqual(json.loads((self.out / 'pagination/report.json').read_text())['status'], 'passed')


if __name__ == '__main__':
    unittest.main()
