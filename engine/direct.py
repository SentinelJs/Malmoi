from math import exp
from .turns import question,shift
from .normalize import topics

def links(session,cfg,progress=lambda i:None):
    for i in range(1,len(session)):
        if i and i%200==0:
            progress(i)
        a,b=session[i-1:i+1]
        gap=b.gap(a)
        if a.speaker==b.speaker or gap>cfg['delay']:
            continue
        score=.48+.34*exp(-gap/240)+.09*question(a.text)+.08*bool(topics(a.norm)&topics(b.norm))
        if shift(a.norm,b.norm):
            score-=.35
        if i>1 and session[i-2].speaker==b.speaker:
            score+=.03
        if score>=cfg['threshold']:
            b.parent=a
            yield a,b,min(.99,score),session[max(0,i-1-cfg['context']):i-1]
