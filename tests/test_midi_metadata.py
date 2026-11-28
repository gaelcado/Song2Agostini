"""Synthetic format tests: no reference, prediction or audio file is read."""
import copy
import unittest

import mido
import pretty_midi

import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    'midi_metadata_under_test', Path(__file__).parents[1] / 'lab/scripts/midi_metadata.py')
subject = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(subject)


def fixture():
    source = mido.MidiFile(type=1, ticks_per_beat=480)
    source.tracks = [mido.MidiTrack([mido.MetaMessage('track_name', name='meta'),
                                  mido.MetaMessage('end_of_track', time=1920)]),
                     mido.MidiTrack([mido.MetaMessage('set_tempo', tempo=600000),
                                     mido.MetaMessage('time_signature', numerator=3, denominator=4),
                                     mido.Message('note_on', channel=9, note=36, velocity=80, time=240),
                                     mido.Message('control_change', channel=9, control=7, value=90, time=240),
                                     mido.Message('note_off', channel=9, note=36, velocity=0, time=240),
                                     mido.MetaMessage('set_tempo', tempo=300000, time=240),
                                     mido.MetaMessage('time_signature', numerator=5, denominator=8, time=480),
                                     mido.Message('note_on', channel=9, note=38, velocity=90),
                                     mido.Message('note_off', channel=9, note=38, time=240),
                                     mido.MetaMessage('end_of_track', time=240)])]
    return source


class CanonicalTests(unittest.TestCase):
    def test_tempo_and_signature_changes_keep_ticks_notes_and_original(self):
        source = fixture(); before = copy.deepcopy(source)
        result = subject.canonicalize_metadata(source)
        self.assertEqual(subject.musical_identity(before), subject.musical_identity(source))
        self.assertEqual(subject.metadata_identity(before), subject.metadata_identity(source))
        self.assertEqual(subject.musical_identity(source), subject.musical_identity(result))
        self.assertEqual(subject.metadata_identity(source), subject.metadata_identity(result))
        self.assertFalse(any(m.type in subject.KINDS for m in result.tracks[1]))
        parsed = pretty_midi.PrettyMIDI(mido_object=copy.deepcopy(result))
        self.assertAlmostEqual(parsed.tick_to_time(480), .6)
        self.assertAlmostEqual(parsed.tick_to_time(1440), 1.5)
        self.assertEqual([(s.numerator, s.denominator) for s in parsed.time_signature_changes], [(3, 4), (5, 8)])

    def test_identical_duplicates_retained_and_idempotent(self):
        source = fixture(); source.tracks[0].insert(1, mido.MetaMessage('set_tempo', tempo=600000))
        result = subject.canonicalize_metadata(source)
        self.assertEqual(subject.metadata_identity(result), subject.metadata_identity(source))
        twice = subject.canonicalize_metadata(result)
        self.assertEqual(subject.metadata_identity(twice), subject.metadata_identity(result))
        self.assertEqual(subject.musical_identity(twice), subject.musical_identity(result))

    def test_conflicting_tempos_rejected(self):
        source = fixture(); source.tracks[0].insert(0, mido.MetaMessage('set_tempo', tempo=500000))
        with self.assertRaisesRegex(ValueError, 'Conflicting'):
            subject.canonicalize_metadata(source)

    def test_conflicting_signatures_including_click_metadata_rejected(self):
        for extra in (mido.MetaMessage('time_signature', numerator=4, denominator=4),
                      mido.MetaMessage('time_signature', numerator=3, denominator=4, clocks_per_click=12)):
            with self.subTest(extra=extra):
                source = fixture(); source.tracks[0].insert(0, extra)
                with self.assertRaisesRegex(ValueError, 'Conflicting'):
                    subject.canonicalize_metadata(source)

    def test_roundtrip_preserves_all_ticks_channels_and_metadata(self):
        source = fixture(); canonical = subject.canonicalize_metadata(source)
        restored = subject.roundtrip_in_memory(canonical)
        self.assertEqual(subject.musical_identity(source), subject.musical_identity(restored))
        self.assertEqual(subject.metadata_identity(source), subject.metadata_identity(restored))
        self.assertEqual(restored.ticks_per_beat, source.ticks_per_beat)
        self.assertEqual(restored.type, source.type)

    def test_track_zero_late_metadata_does_not_move_musical_events(self):
        source = fixture(); source.tracks[0][-1].time = 0
        result = subject.canonicalize_metadata(source)
        self.assertEqual(subject.musical_identity(source), subject.musical_identity(result))
        self.assertEqual(max(t for t, _ in subject.absolute(result.tracks[0])), 1440)

    def test_type_two_refused(self):
        source = fixture(); source.type = 2
        with self.assertRaises(ValueError):
            subject.canonicalize_metadata(source)

    def test_no_tempo_preserves_default_120_bpm(self):
        source = mido.MidiFile(type=1, ticks_per_beat=480)
        source.tracks = [mido.MidiTrack(), mido.MidiTrack([
            mido.Message('note_on', channel=9, note=36, velocity=80),
            mido.Message('note_off', channel=9, note=36, time=480),
            mido.Message('note_on', channel=9, note=38, velocity=80, time=480),
            mido.Message('note_off', channel=9, note=38, time=480)])]
        canonical = subject.canonicalize_metadata(source)
        parsed = pretty_midi.PrettyMIDI(mido_object=copy.deepcopy(canonical))
        self.assertEqual(parsed.get_tempo_changes()[1].tolist(), [120.])
        self.assertEqual([n.start for n in parsed.instruments[0].notes], [0., 1.])
        self.assertEqual([n.end for n in parsed.instruments[0].notes], [.5, 1.5])
        self.assertEqual(subject.metadata_identity(canonical), [])

    def test_late_off_track_tempo_retains_default_prefix_and_boundary_note(self):
        source = mido.MidiFile(type=1, ticks_per_beat=480)
        source.tracks = [mido.MidiTrack(), mido.MidiTrack([
            mido.Message('note_on', channel=9, note=36, velocity=80),
            mido.Message('note_off', channel=9, note=36, time=240),
            mido.MetaMessage('set_tempo', tempo=600000, time=240),
            mido.Message('note_on', channel=9, note=38, velocity=80),
            mido.Message('note_off', channel=9, note=38, time=240),
            mido.Message('note_on', channel=9, note=42, velocity=80, time=240),
            mido.Message('note_off', channel=9, note=42, time=240)])]
        canonical = subject.canonicalize_metadata(source)
        parsed = pretty_midi.PrettyMIDI(mido_object=copy.deepcopy(canonical))
        # One initial quarter at default .5s, then one quarter at .6s.
        self.assertEqual([n.start for n in parsed.instruments[0].notes], [0., .5, 1.1])
        self.assertAlmostEqual(parsed.tick_to_time(480), .5)
        self.assertAlmostEqual(parsed.tick_to_time(960), 1.1)
        self.assertEqual(subject.musical_identity(canonical), subject.musical_identity(source))


if __name__ == '__main__':
    unittest.main()
