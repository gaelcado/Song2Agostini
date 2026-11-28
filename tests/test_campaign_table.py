"""Campaign reporting preserves cohort denominators and explains unusable cases."""
import importlib.util
import json
from pathlib import Path
import sys

import pytest


spec = importlib.util.spec_from_file_location(
    'campaign_table', Path(__file__).parents[1] / 'lab/scripts/campaign_table.py')
table = importlib.util.module_from_spec(spec)
spec.loader.exec_module(table)


def result(micro50=.8, macro50=.7, micro25=.6, macro25=.5):
    return {'status': 'ok', 'selection_eligible': True,
            'detection_50ms': {'micro': {'f1': micro50, 'recall': .9}, 'macro_f1': macro50},
            'detection_25ms': {'micro': {'f1': micro25}, 'macro_f1': macro25},
            'written_bar_position': {'recall': .6, 'f1': .5}}


def test_micro_and_macro_remain_separate_per_piece_cohort_means():
    data = {'a': result(micro25=.4, macro25=.2, macro50=.3),
            'b': result(micro25=.6, macro25=.4, macro50=.9)}
    expected = {'raw_f1_25ms': .5, 'raw_macro_f1_25ms': .3, 'raw_macro_f1_50ms': .6}
    for metric, value in expected.items():
        summary = table.summarize(data, ['a', 'b'], table.ADDITIONAL_METRICS[metric])
        assert summary['mean'] == pytest.approx(value)
        assert summary['evaluated'] == summary['expected'] == 2
        assert summary['selection_eligible'] is False


@pytest.mark.parametrize('value', [None, float('nan'), float('inf'), -float('inf'), -.1, 1.1, True, '0.5', 10**1000])
def test_unusable_value_never_enters_a_truncated_or_zero_filled_mean(value):
    data = {'a': result(macro50=.8), 'b': result(macro50=value)}
    summary = table.summarize(data, ['a', 'b'], table.METRICS['raw_macro_f1_50ms'])
    assert summary['mean'] is None
    assert summary['evaluated'] == 1 and summary['expected'] == 2
    assert summary['missing_or_not_evaluable'] == ['b']
    assert summary['case_states']['b'] == ('not_evaluable' if value is None else 'invalid_metric')


def test_missing_inference_failure_and_reference_na_have_distinct_states():
    failed = dict(result(), status='inference_failed')
    data = {'failed': failed, 'reference_na': {'status': 'not_evaluable'},
            'recall_only': result(macro50=None)}
    summary = table.summarize(data, ['missing', *data], table.METRICS['raw_macro_f1_50ms'])
    assert summary['mean'] is None and summary['evaluated'] == 0 and summary['expected'] == 4
    assert summary['case_states'] == {'missing': 'missing', 'failed': 'inference_failed',
                                     'reference_na': 'not_evaluable', 'recall_only': 'not_evaluable'}
    assert table.describe_case(data, 'failed')['status'] == 'inference_failed'
    assert table.describe_case(data, 'missing')['status'] == 'missing'
    detail = table.describe_case(data, 'recall_only')
    assert detail['status'] == 'ok'
    assert detail['metric_states']['raw_recall_50ms'] == 'evaluated'
    assert detail['metric_states']['raw_macro_f1_50ms'] == 'not_evaluable'


@pytest.mark.parametrize('data', [None, [], {}, {'status': None}, {'status': 'evaluated'}])
def test_malformed_result_is_not_accepted(data):
    summary = table.summarize({'a': data}, ['a'], ['metric'])
    assert summary['mean'] is None and summary['case_states']['a'] == 'invalid_result'


def test_empty_cohort_is_na_and_valid_zero_is_preserved():
    assert table.summarize({}, [], ['metric'])['mean'] is None
    summary = table.summarize({'a': result(macro25=0.)}, ['a'], table.METRICS['raw_macro_f1_25ms'])
    assert summary['mean'] == 0. and summary['evaluated'] == 1


def test_generated_json_preserves_old_fields_and_adds_new_aggregates(tmp_path, monkeypatch):
    (tmp_path / 'candidates.json').write_text(json.dumps([{'id': 'C01', 'engine': 'Synthetic'}]))
    for candidate in ('C00', 'C01'):
        folder = tmp_path / 'results' / candidate; folder.mkdir(parents=True)
        for cases in table.GROUPS.values():
            for case in cases:
                if candidate == 'C01' and case == 'tech_03':
                    continue
                row = {'status': 'inference_failed'} if candidate == 'C01' and case == 'md' else result()
                (folder / (case + '.json')).write_text(json.dumps(row))
    monkeypatch.setattr(sys, 'argv', ['campaign_table.py', str(tmp_path)])
    table.main()
    baseline, candidate = json.loads((tmp_path / 'comparison.json').read_text())
    assert baseline['groups']['gmd_development']['raw_f1_50ms']['mean'] == .8
    assert baseline['groups']['gmd_development']['raw_macro_f1_50ms']['mean'] == .7
    assert baseline['groups']['gmd_development']['raw_f1_25ms']['mean'] == .6
    assert baseline['groups']['gmd_development']['raw_macro_f1_25ms']['mean'] == .5
    assert candidate['groups']['gmd_development']['raw_f1_25ms']['mean'] is None
    assert candidate['case_status']['md'] == 'inference_failed'
    assert candidate['case_details']['tech_03']['status'] == 'missing'
    assert all(row['selection_eligible'] is False for row in (baseline, candidate))
