"""Anchor optimization must preserve exhaustive search, including ties."""
import importlib.util
from pathlib import Path
import numpy as np
import pytest


def module(name):
    spec=importlib.util.spec_from_file_location(name,Path(__file__).parents[1]/'lab/scripts'/(name+'.py'))
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m


@pytest.mark.parametrize('silent',[True,False])
def test_vector_anchor_matches_scalar_exhaustive_search(silent):
    checker=module('score_check');fast=module('alignment_search')
    rng=np.random.default_rng(16);times=np.arange(0,20,.01)
    env={name:np.zeros(len(times)) if silent else rng.random(len(times)) for name in ('low','mid','high')}
    scorer=checker.Scorer(times,env)
    window=[{'num':4,'hits':{'bd':[1.,3.],'sd':[2.,4.],'hh':[1.,1.5,2.,2.5,3.,3.5,4.,4.5]}},
            {'num':3,'hits':{'bd':[1.],'sd':[2.5],'tt':[2.,3.]}}]
    best=(-1,None,None)
    for beat in .5*np.linspace(.93,1.07,29):
        for start in np.arange(0,.25,.01):
            score=0.;t=start
            for bar in window:
                score+=scorer.bar(bar,t,beat);t+=bar['num']*beat
            if score>best[0]:best=(score,start,beat)
    actual=fast.search_anchor(window,scorer,.5,.25,checker.REF_KEYS,checker.CLASS_WEIGHT)
    assert actual==best
