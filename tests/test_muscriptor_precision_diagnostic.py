"""Pure CPU checks for the proposed fixed-prefix numerical diagnostic."""
import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest


spec = importlib.util.spec_from_file_location(
    'muscriptor_precision_diagnostic',
    Path(__file__).parents[1] / 'lab/scripts/muscriptor_precision_diagnostic.py',
)
diagnostic = importlib.util.module_from_spec(spec)
spec.loader.exec_module(diagnostic)


def test_identical_logits_and_fixed_targets():
    logits = np.asarray([[1.0, 3.0, -1.0], [4.0, 0.0, 1.0]])
    result = diagnostic.logit_metrics(logits, logits, [1, 0])
    assert result['argmax_agreement'] == 1
    assert result['native_next_token_agreement_fp16'] == 1
    assert result['mean_kl_fp32_to_fp16'] == 0
    assert result['max_absolute_logit_difference'] == 0
    assert result['fp32_top_two_margin_min'] == 2


def test_argmax_difference_is_separate_from_native_target():
    result = diagnostic.logit_metrics([[0.0, 0.99, 1.0]], [[0.0, 1.0, 0.0]], [1])
    assert result['argmax_agreement'] == 0
    assert result['native_next_token_agreement_fp32'] == 1
    assert result['native_next_token_agreement_fp16'] == 0
    assert result['mismatched_positions'] == [0]
    assert result['mean_kl_fp32_to_fp16'] > 0


def test_nonfinite_logits_do_not_produce_spurious_agreement():
    result = diagnostic.logit_metrics([[0.0, float('nan')]], [[0.0, 1.0]], [1])
    assert result['nonfinite_fp16'] == 1
    assert result['finite_comparison_available'] is False
    assert 'argmax_agreement' not in result


def test_fixed_prefix_never_uses_next_chunk(tmp_path):
    source = tmp_path/'tokens.jsonl'
    items = [dict(type='ChunkBoundary', seek_time=0.0), dict(type='token', value=10),
             dict(type='token', value=11), dict(type='ChunkBoundary', seek_time=5.0),
             dict(type='token', value=99)]
    source.write_text('\n'.join(json.dumps(item) for item in items))
    assert diagnostic.first_chunk_prefix(source, 2) == [10, 11]
    with pytest.raises(ValueError, match='fewer tokens'):
        diagnostic.first_chunk_prefix(source, 3)
