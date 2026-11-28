"""Linux research command guard: persistent deadline, disk floor, one job, cgroup timeout.

Initialize once with STATE init --hours 5, then STATE run --timeout 1800 -- COMMAND.
Every download/inference/install in the campaign must use this entry point.
"""
import argparse
import fcntl
import json
import math
import shutil
import subprocess
import time
import uuid
from pathlib import Path


def allowed_seconds(state, now, free_bytes, requested):
    if free_bytes < state['minimum_free_bytes']:
        raise ValueError('Moins de 20 Gio libres : arrêt des travaux lourds')
    remaining = math.floor(state['deadline_epoch'] - now)
    if remaining < 1 or requested < 1:
        raise ValueError('Budget de temps épuisé')
    return min(remaining, requested)


def run(state_path, command, timeout):
    state_path = Path(state_path).resolve()
    with state_path.with_suffix('.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        state = json.loads(state_path.read_text())
        seconds = allowed_seconds(state, time.time(), shutil.disk_usage(state_path.parent).free, timeout)
        unit = 'song2agostini-research-' + uuid.uuid4().hex[:12]
        directory = state_path.parent / 'jobs' / unit
        directory.mkdir(parents=True)
        record = dict(command=command, unit=unit, started_epoch=time.time(), timeout_seconds=seconds)
        (directory / 'record.json').write_text(json.dumps(record, indent=2))
        args = ['systemd-run', '--user', '--wait', '--pipe', '--collect', '--unit=' + unit,
                '--working-directory=' + str(Path.cwd()),
                '--property=RuntimeMaxSec=' + str(seconds), '--property=TimeoutStopSec=5',
                '--property=KillMode=control-group', '--property=MemoryMax=12G',
                '--property=MemorySwapMax=2G', '--property=OOMPolicy=stop', '--', *command]
        with (directory / 'output.log').open('w') as output:
            process = subprocess.Popen(args, stdout=output, stderr=subprocess.STDOUT)
            stop_reason = None
            try:
                while process.poll() is None:
                    if shutil.disk_usage(state_path.parent).free < state['minimum_free_bytes']:
                        stop_reason = 'disk_floor'
                        subprocess.run(['systemctl', '--user', 'stop', unit], timeout=15, check=False)
                        break
                    time.sleep(.5)
                code = process.wait(timeout=20)
            finally:
                if process.poll() is None:
                    subprocess.run(['systemctl', '--user', 'stop', unit], timeout=15, check=False)
                    process.wait(timeout=20)
        record.update(returncode=code, finished_epoch=time.time(), stop_reason=stop_reason)
        (directory / 'record.json').write_text(json.dumps(record, indent=2))
        print(json.dumps(dict(log=str(directory / 'output.log'), **record)))
        return code or (1 if stop_reason else 0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('state', type=Path)
    sub = parser.add_subparsers(dest='action', required=True)
    init = sub.add_parser('init'); init.add_argument('--hours', type=float, default=5)
    job = sub.add_parser('run'); job.add_argument('--timeout', type=int, default=1800)
    job.add_argument('command', nargs=argparse.REMAINDER)
    a = parser.parse_args()
    if a.action == 'init':
        if not 0 < a.hours <= 5:
            parser.error('Durée autorisée : au plus cinq heures')
        a.state.parent.mkdir(parents=True, exist_ok=True)
        now = time.time()
        with a.state.open('x') as output:
            json.dump(dict(started_epoch=now, deadline_epoch=now+a.hours*3600,
                           minimum_free_bytes=20*1024**3, maximum_candidates=12), output, indent=2)
    else:
        command = a.command[1:] if a.command[:1] == ['--'] else a.command
        if not command:
            parser.error('Commande requise')
        raise SystemExit(run(a.state, command, a.timeout))


if __name__ == '__main__':
    main()
