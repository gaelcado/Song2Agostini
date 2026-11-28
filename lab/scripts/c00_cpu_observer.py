"""Execute the unchanged C00 CPU source, then observe its completed namespace."""
import json
import os
from pathlib import Path
import runpy
import sys
import time
from c00_parity_common import digest, private_output, require_guard, observe_namespace, write


def main():
    worker,audio,out,weights=map(Path,sys.argv[1:])
    require_guard();private_output(out)
    expected=os.environ['DRUM_LAB_C00_CPU_SOURCE_SHA256']
    if digest(worker)!=expected:raise ValueError('Original CPU worker differs from the freeze')
    if digest(weights)!=os.environ['DRUM_LAB_C00_CHECKPOINT_SHA256']:
        raise ValueError('C00 checkpoint differs from the freeze')
    started=time.monotonic();sys.argv=[str(worker),str(audio),str(out),str(weights)]
    namespace=runpy.run_path(str(worker),run_name='__main__')
    observed=observe_namespace(namespace,'cpu',worker)
    observed['observer_seconds_including_original_body']=time.monotonic()-started
    write(out/'execution-observation.json',observed)


if __name__=='__main__':main()
