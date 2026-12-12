import math,time
from .normalize import normalize,dice,grams,topics

def recent(history):
    now=time.time()
    rows=[]
    for i,x in enumerate(reversed(history[-6:])):
        stamp=x.get('time')
        try:
            age=0. if stamp is None else now-float(stamp)
        except (TypeError,ValueError,OverflowError):
            continue
        if math.isfinite(age) and age<1800:
            rows.append((str(x['text'])[:1000],math.exp(-max(0,age)/600)*.74**i))
    return rows

def alignment(history,context):
    if not history or not context:
        return 0.
    score=0.
    for i,(s,weight) in enumerate(history):
        a=normalize(s)
        best=0.
        for j,t in enumerate(reversed(context[-6:])):
            b=normalize(t)
            if not a or not b:
                continue
            match=1. if a==b else .70*dice(grams(a),grams(b))+.30*dice(topics(a),topics(b))
            best=max(best,match*.76**abs(i-j))
        score+=weight*best
    return score/sum(.74**i for i in range(len(history)))
