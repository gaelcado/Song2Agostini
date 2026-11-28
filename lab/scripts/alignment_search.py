"""Vectorized exhaustive anchor search; same grid and tie order as scalar verifier."""
import numpy as np


def search_anchor(window, scorer, beat0, search_until, keys, weights):
    starts=np.arange(0,search_until,.01)
    if not len(starts) or not window:raise ValueError('Fenêtre d’alignement vide')
    best=(-1,None,None)
    for beat in beat0*np.linspace(.93,1.07,29):
        scores=np.zeros(len(starts));times=starts.copy()
        for bar in window:
            bar_scores=np.zeros(len(starts))
            for key,positions in bar['hits'].items():
                cls=keys[key]
                t=times[:,None]+(np.asarray(positions)-1)*beat
                bar_scores+=weights[cls]*np.sum(np.minimum(scorer.value(cls,t),2.),axis=-1)
            scores+=bar_scores
            times+=bar['num']*beat
        index=int(np.argmax(scores))
        if scores[index]>best[0]:best=(float(scores[index]),starts[index],beat)
    return best
