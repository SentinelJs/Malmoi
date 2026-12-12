from math import exp
from random import choices

def sample(ranks,cfg):
    pool=[]
    seen=set()
    for r in ranks:
        if not r['relevant'] or r['score']<cfg['minimum'] or r['an'] in seen:
            continue
        if pool and r['score']<pool[0]['score']-.30:
            break
        if cfg['exact']>=.99 and pool and pool[0]['match'] and not r['match']:
            continue
        pool.append(r)
        seen.add(r['an'])
        if len(pool)>=cfg['top']:
            break
    if not pool:
        return []
    def draw(items,field):
        weights=[exp((r['score']-items[0]['score'])/cfg['temperature']) for r in items]
        for r,w in zip(items,weights):
            r[field]=round(w/sum(weights),6)
        return choices(items,weights)[0]
    first=draw(pool,'prob')
    result=[first]
    if cfg['mode']=='group':
        others=[r for r in pool if r['ans']!=first['ans'] and r['score']>=pool[0]['score']-.12]
        if others:
            result.append(draw(others,'second_prob'))
    return result
