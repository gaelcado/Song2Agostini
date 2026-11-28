"""Synthetic strict-parity checks, with no audio/model/reference benchmark."""
import importlib.util
from pathlib import Path

import mido
import numpy as np
import pytest


spec=importlib.util.spec_from_file_location('c00_parity_common',Path(__file__).parents[1]/'lab/scripts/c00_parity_common.py')
parity=importlib.util.module_from_spec(spec);spec.loader.exec_module(parity)


def event(time=.1,pitch=38,velocity=100):
    return dict(time=time,pitch=pitch,velocity=velocity,**{'class':'snare'})


def metadata():
    return dict(audio_sha256='audio',weights_sha256='weights',decoded_pcm_sha256='decoded',decoded_bytes=80,
                channels=2,samples=10,samplerate=44100,source_names=['drums','bass','other','vocals'],
                model_class='HTDemucs',model_segment={'text':'7.8','numerator':39,'denominator':5},
                seed=0,cpu_threads=4,shifts=0,split=True,overlap=.25,transition_power=1.,num_workers=0,
                segment_override=None,parameter_dtypes=['torch.float32'],input_device='cpu',output_device='cpu',
                input_dtype='torch.float32',output_dtype='torch.float32',model_eval=True,
                peak_rescaled=False,autocast_enabled=False,mean=0.,std=.1,device='cpu',torch_version='2.11.0+cpu')


def test_ten_millisecond_event_shift_is_rejected():
    result=parity.compare_events({'events':[event()]},{'events':[event(time=.11)]})
    assert result['passed'] is False
    assert result['exact_times'] is True


def test_velocity_and_duplicate_hits_are_not_discarded():
    assert not parity.compare_events({'events':[event()]},{'events':[event(velocity=99)]})['passed']
    assert not parity.compare_events({'events':[event(),event()]},{'events':[event()]})['passed']


@pytest.mark.parametrize('bad',[event(time=float('nan')),event(time=True),dict(time=.1,pitch=38,**{'class':'unknown'})])
def test_invalid_events_fail_closed(bad):
    with pytest.raises(ValueError):parity.compare_events({'events':[bad]},{'events':[bad]})


def test_json_without_velocity_requires_midi_comparison():
    value=event();value.pop('velocity')
    result=parity.compare_events({'events':[value]},{'events':[value]})
    assert result['passed'] and result['midi_velocity_comparison_required']


def test_metadata_permits_declared_device_runtime_change_but_not_checkpoint_change():
    a=metadata();b={**a,'device':'cuda','torch_version':'2.8.0+rocm6.4'}
    assert parity.compare_metadata(a,b)['passed']
    assert parity.compare_metadata(a,b)['runtime_difference_recorded']
    b['weights_sha256']='other'
    assert parity.compare_metadata(a,b)['different_fields']==['weights_sha256']


def test_missing_input_provenance_or_changed_overlap_fails():
    a=metadata();b=metadata();b.pop('decoded_pcm_sha256')
    assert parity.compare_metadata(a,b)['missing_fields']==['decoded_pcm_sha256']
    b=metadata();b['overlap']=.5
    assert parity.compare_metadata(a,b)['different_fields']==['overlap']


def test_numeric_shape_nonfinite_and_frozen_absolute_limit():
    a=np.asarray([1.],dtype=np.float32)
    assert not parity.compare_arrays(a,np.asarray([1.,2.]),max_absolute=1e-4)['passed']
    assert not parity.compare_arrays(a,np.asarray([np.nan]),max_absolute=1e-4)['passed']
    # A relative tolerance cannot silently relax the separately frozen maximum.
    assert not parity.compare_arrays(a,np.asarray([1.000002]),max_absolute=1e-6,element_rtol=1e-5)['passed']


def test_bitwise_pcm_equality_is_distinct_from_equal_sample_values():
    result=parity.compare_arrays(np.asarray([0.],dtype=np.float32),np.asarray([-0.],dtype=np.float32),max_absolute=1e-4,relative_l2=1e-4)
    assert result['passed'] and result['sample_values_exactly_equal']
    assert not result['bitwise_sample_equal']


def write_midi(path,velocity=100,start=10,name='drums'):
    midi=mido.MidiFile();track=mido.MidiTrack();midi.tracks.append(track)
    track.extend([mido.MetaMessage('track_name',name=name),mido.MetaMessage('set_tempo',tempo=500000),
                  mido.Message('note_on',channel=9,note=38,velocity=velocity,time=start),
                  mido.Message('note_off',channel=9,note=38,time=20)])
    midi.save(path)


def test_midi_velocity_and_ticks_are_exact_while_track_name_is_cosmetic(tmp_path):
    a,b=tmp_path/'a.mid',tmp_path/'b.mid'
    write_midi(a);write_midi(b,name='another display label')
    assert parity.midi_signature(a)==parity.midi_signature(b)
    write_midi(b,velocity=99)
    assert parity.midi_signature(a)!=parity.midi_signature(b)
    write_midi(b,start=11)
    assert parity.midi_signature(a)!=parity.midi_signature(b)


def test_private_outputs_cannot_touch_global_cache_or_replace_attempts(tmp_path,monkeypatch):
    base=tmp_path/'work/research/campaign/platform/parity'
    monkeypatch.setenv('DRUM_LAB_C00_PARITY_BASE',str(base))
    with pytest.raises(ValueError):parity.private_output(tmp_path/'work/cache/separation')
    directory=base/'old';directory.mkdir(parents=True)
    with pytest.raises(FileExistsError):parity.private_output(directory)
