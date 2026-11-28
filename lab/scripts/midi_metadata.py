"""Read MIDI tempo and meter across tracks without rewriting source files.

SMF type 0/1 global tempo and meter may occur on another track in historical
exports. Move these messages to track zero at their unchanged absolute ticks.
Reject ambiguity rather than selecting a track or a later message as winner.
"""
import copy
import io

import mido
import pretty_midi

KINDS = frozenset(('set_tempo', 'time_signature'))


def payload(message):
    return tuple(sorted((key, value) for key, value in message.dict().items() if key != 'time'))


def absolute(track):
    tick = 0
    for message in track:
        tick += message.time
        yield tick, message


def musical_identity(midi):
    """Every non-global message retains its track, tick, order and payload.

    End-of-track is a structural terminator. Its position on track zero can
    grow to contain late global metadata, without moving any musical event.
    """
    return [[(tick, payload(message)) for tick, message in absolute(track)
             if message.type not in KINDS and message.type != 'end_of_track']
            for track in midi.tracks]


def metadata_identity(midi):
    return sorted((tick, payload(message)) for track in midi.tracks
                  for tick, message in absolute(track) if message.type in KINDS)


def canonicalize_metadata(source):
    if source.type not in (0, 1) or not source.tracks or source.ticks_per_beat <= 0:
        raise ValueError('Unsupported MIDI type, tracks or tick resolution')
    grouped = {}
    moved = []
    tracks = []
    for index, track in enumerate(source.tracks):
        retained = []
        end_tick = 0
        for order, (tick, message) in enumerate(absolute(track)):
            if tick < 0 or int(tick) != tick:
                raise ValueError('Invalid absolute MIDI tick')
            end_tick = max(end_tick, tick)
            if message.type in KINDS:
                key = tick, message.type
                value = payload(message)
                if key in grouped and grouped[key] != value:
                    raise ValueError('Conflicting global MIDI metadata at the same tick')
                grouped[key] = value
                moved.append((tick, index, order, message.copy(time=0)))
            elif message.type != 'end_of_track':
                retained.append((tick, index, order, message.copy(time=0)))
        tracks.append((retained, end_tick))
    result = copy.deepcopy(source)
    result.tracks = []
    for index, (retained, end_tick) in enumerate(tracks):
        items = retained + (moved if index == 0 else [])
        items.sort(key=lambda item: item[:3])
        output = mido.MidiTrack()
        previous = 0
        for tick, _, _, message in items:
            output.append(message.copy(time=tick - previous))
            previous = tick
        output.append(mido.MetaMessage('end_of_track', time=max(previous, end_tick) - previous))
        result.tracks.append(output)
    if musical_identity(source) != musical_identity(result) or metadata_identity(source) != metadata_identity(result):
        raise ValueError('Canonicalization changed an event, track, tick or metadata multiplicity')
    return result


def read_midi(path):
    canonical = canonicalize_metadata(mido.MidiFile(path))
    # PrettyMIDI mutates a passed mido object from delta to absolute ticks.
    return pretty_midi.PrettyMIDI(mido_object=copy.deepcopy(canonical))


def roundtrip_in_memory(midi):
    stream = io.BytesIO()
    midi.save(file=stream)
    stream.seek(0)
    return mido.MidiFile(file=stream)
