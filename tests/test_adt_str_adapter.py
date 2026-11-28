"""Verify the experimental vocabulary boundary without weights or private audio."""
import importlib.util
from pathlib import Path

spec=importlib.util.spec_from_file_location('adt_str_worker',Path(__file__).parents[1]/'lab/scripts/adt_str_worker.py')
worker=importlib.util.module_from_spec(spec);spec.loader.exec_module(worker)


def test_custom_crash_ride_and_open_hat_are_not_treated_as_gm():
    notes,bad=worker.decode_tokens([2,4,346,480,104,348,490,204,344,500,3])
    assert notes==[(0.,49,80),(1.,51,90),(2.,46,100)]
    assert bad==0


def test_malformed_token_does_not_shift_following_note_fields():
    notes,bad=worker.decode_tokens([2,4,999,480,104,338,490,3,204,346,500])
    assert notes==[(1.,38,90)]
    assert bad==3


def test_padded_chunk_out_of_range_token_is_not_an_onset():
    notes,bad=worker.decode_tokens([2,280,346,480,3])
    assert notes==[] and bad==3
