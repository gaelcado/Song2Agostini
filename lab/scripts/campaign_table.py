"""Summarize a fixed campaign cohort without dropping failed or missing cases."""
import argparse
import json
import math
from pathlib import Path
import statistics


GROUPS = {'manual_development': ['md', 'ps', 'crazy', 'heathens'],
          'gmd_development': ['tech_01', 'tech_02', 'tech_03'],
          'new_development': ['user_06', 'user_07'],
          'reserved_control': ['user_08', 'user_09']}
MAIN_METRICS = {'raw_recall_50ms': ['detection_50ms', 'micro', 'recall'],
                'raw_f1_50ms': ['detection_50ms', 'micro', 'f1'],
                'written_bar_recall': ['written_bar_position', 'recall'],
                'written_bar_f1': ['written_bar_position', 'f1']}
ADDITIONAL_METRICS = {'raw_macro_f1_50ms': ['detection_50ms', 'macro_f1'],
                      'raw_f1_25ms': ['detection_25ms', 'micro', 'f1'],
                      'raw_macro_f1_25ms': ['detection_25ms', 'macro_f1']}
METRICS = {**MAIN_METRICS, **ADDITIONAL_METRICS}


def metric_state(results, case, metric):
    """Keep missing execution, failed execution, N/A and invalid numbers distinct."""
    if case not in results:
        return 'missing', None
    result = results[case]
    if not isinstance(result, dict) or not isinstance(result.get('status'), str):
        return 'invalid_result', None
    if result['status'] != 'ok':
        return ('invalid_result' if result['status'] == 'evaluated' else result['status']), None
    value = result
    for key in metric:
        value = value.get(key) if isinstance(value, dict) else None
    if value is None:
        return 'not_evaluable', None
    if type(value) not in (int, float) or not 0 <= value <= 1 or not math.isfinite(value):
        return 'invalid_metric', None
    return 'evaluated', value


def summarize(results, cases, metric):
    values=[];missing=[];states={}
    for case in cases:
        state, value = metric_state(results, case, metric)
        states[case] = state
        if state != 'evaluated':
            missing.append(case)
        else:values.append(value)
    return {'mean':statistics.mean(values) if cases and not missing else None,
            'evaluated':len(values),'expected':len(cases),'missing_or_not_evaluable':missing,
            'selection_eligible':False, 'case_states':states}


def describe_case(results, case):
    result = results.get(case)
    status = ('missing' if case not in results else result.get('status', 'invalid_result')
              if isinstance(result, dict) else 'invalid_result')
    return {'status':status,
            'metric_states':{name:metric_state(results, case, path)[0] for name,path in METRICS.items()},
            'selection_eligible':False}


def case_label(detail):
    status = detail['status']
    if status != 'ok':
        return str(status)
    states = set(detail['metric_states'].values())
    if 'invalid_metric' in states:
        return 'ok / métrique invalide'
    if 'not_evaluable' in states:
        return 'ok / métriques N/A'
    return 'ok'


def main():
    p=argparse.ArgumentParser();p.add_argument('root',type=Path);a=p.parse_args();root=a.root
    registry=json.loads((root/'candidates.json').read_text())
    candidates=[{'id':'C00','engine':'Produit actuel'}]+registry
    rows=[];lines=['# Comparaison provisoire — cohorte fixe','',
        'Références non validées humainement ; aucune sélection automatique. Les moyennes incomplètes restent N/A.', '',
        'La provenance GMD est contrôlée par un audit séparé ; cela ne constitue pas une validation humaine des références. Les F1 manuelles non évaluables restent N/A.', '',
        '| Méthode | Cohorte | Cas scorés | Rappel brut 50 ms | F1 brute 50 ms | Rappel mesure/temps | F1 mesure/temps |',
        '|---|---|---:|---:|---:|---:|---:|']
    def fmt(value):return 'N/A' if value is None else f'{value:.4f}'
    for candidate in candidates:
        directory=root/'results'/candidate['id'];results={f.stem:json.loads(f.read_text()) for f in directory.glob('*.json')}
        groups_out={}
        for name,cases in GROUPS.items():
            summaries={k:summarize(results,cases,path) for k,path in METRICS.items()};groups_out[name]=summaries
            valid=summaries['raw_recall_50ms'];vals=' | '.join(fmt(summaries[key]['mean']) for key in MAIN_METRICS)
            lines.append(f"| {candidate['id']} {candidate['engine']} | {name} | {valid['evaluated']}/{valid['expected']} | {vals} |")
        rows.append({'candidate':candidate['id'],'engine':candidate['engine'],'groups':groups_out,
                     'case_status':{c:describe_case(results,c)['status'] for cases in GROUPS.values() for c in cases},
                     'case_details':{c:describe_case(results,c) for cases in GROUPS.values() for c in cases},
                     'selection_eligible':False})
    lines.extend(['', '## F1 supplémentaires — cohortes complètes', '',
                  'Moyennes des métriques par morceau ; macro-F1 calculées par le vérificateur sur les classes présentes dans chaque référence. Une seule valeur manquante, invalide ou N/A rend la moyenne de cohorte N/A.', '',
                  '| Méthode | Cohorte | Macro-F1 brute 50 ms | Micro-F1 brute 25 ms | Macro-F1 brute 25 ms |',
                  '|---|---|---:|---:|---:|'])
    for row in rows:
        for name, summaries in row['groups'].items():
            values = ' | '.join(fmt(summaries[key]['mean']) for key in ADDITIONAL_METRICS)
            lines.append(f"| {row['candidate']} {row['engine']} | {name} | {values} |")
    lines.extend(['', '## États par cas et candidate', '',
                  '`missing` : aucun rapport ; `inference_failed` : inférence échouée ; `not_evaluable` : référence non évaluable. Les autres échecs conservent leur statut. `ok / métriques N/A` distingue un rapport réussi dont certaines métriques ne sont pas évaluables. Le JSON détaille cet état pour chaque métrique.', ''])
    for name,cases in GROUPS.items():
        lines.extend([f'### {name}', '', '| Méthode | ' + ' | '.join(cases) + ' |',
                      '|---|' + '---|' * len(cases)])
        for row in rows:
            states = ' | '.join(case_label(row['case_details'][case]) for case in cases)
            lines.append(f"| {row['candidate']} {row['engine']} | {states} |")
        lines.append('')
    (root/'comparison.json').write_text(json.dumps(rows,indent=2,allow_nan=False))
    (root/'COMPARISON.md').write_text('\n'.join(lines)+'\n')
    print(root/'COMPARISON.md')


if __name__=='__main__':main()
