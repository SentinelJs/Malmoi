import math,json
from .normalize import dice,grams,initials,topics
from .context import alignment

WEIGHTS=dict(edit=20,ngram=24,tfidf=20,initial=9,words=10,semantic=7,confidence=5,quality=3,frequency=1,person=1)
# Optional plugin: supply callable(normalized_query, normalized_question) -> [0,1].
def semantic(a,b):
    return dice(topics(a),topics(b))

def distance(a,b):
    """Levenshtein similarity via bit-vector dynamic programming."""
    if a==b:
        return 1.
    if not a or not b:
        return 0.
    masks={}
    for i,x in enumerate(a):
        masks[x]=masks.get(x,0)|(1<<i)
    v,u,dist=-1,0,len(a)
    last=1<<(dist-1)
    for ch in b:
        e=masks.get(ch,0)
        x=e|u
        h=(((e&v)+v)^v)|e
        pos=u|~(h|v)
        neg=v&h
        dist+=int(bool(pos&last))-int(bool(neg&last))
        pos=(pos<<1)|1
        v=(neg<<1)|~(x|pos)
        u=pos&x
    return 1-dist/max(len(a),len(b))

def rank(r,norm,tf,history,repeats,options,weights,model=semantic):
    q=r['qn']
    x,y=norm.replace(' ','')[:320],q.replace(' ','')[:320]
    exact=norm.replace(' ','')==q.replace(' ','')
    ch,ci=initials(x),initials(y)
    initial=distance(ch,ci)
    edit=distance(x,y)
    ng=dice(grams(x),grams(y)) if min(len(x),len(y))>1 else dice(set(x),set(y))
    words=dice(set(norm.split()),set(q.split()))
    sem=max(0.,min(1.,float(model(norm,q))))
    shorthand=ch==x and ch==ci and len(ch)>1 and len(set(ch))>1 and any('ㄱ'<=c<='ㅎ' for c in ch)
    ctx=alignment(history,json.loads(r['context']))
    rep=max((.72**i for i,z in enumerate(repeats) if z==r['an']),default=0.)
    person=1. if options['mode']=='person' or '@'+r['ans'] in options['text'] else .45
    parts=dict(edit=edit,ngram=ng,tfidf=tf,initial=initial,words=words,semantic=sem,
               confidence=r['confidence'],quality=r['quality'],frequency=min(1,math.log2(r['freq']+1)/4),person=person)
    base=sum(parts[k]*w for k,w in weights.items())/max(1,sum(weights.values()))
    if shorthand:
        base=max(base,.71)
    if exact:
        base+=options['exact']*.12
    if options['mode']=='group' and person==1:
        base+=.08
    penalty=rep*options['repeat']*.48
    final=base+options['influence']*ctx*.48-penalty
    relevant=exact or shorthand or edit>=.53 or ng>=.38 or words>=.49 or (sem>=.66 and (edit>.24 or tf>.20))
    r.update(metrics={k:round(v,4) for k,v in parts.items()},match=exact,ctx=round(ctx,4),
             penalty=round(penalty,4),score=round(final,5),relevant=relevant,prob=0.)
    return r
