"""Portable inverted file. Binary term frequency, smoothed IDF."""
from math import log
from collections import Counter
from .normalize import features

def index(c,d,t,norm):
    c.executemany('INSERT OR IGNORE INTO search_index VALUES(?,?,?)',((d,k,t) for k in features(norm)))

def rebuild(c,d):
    c.execute('DELETE FROM search_index WHERE dataset=?',(d,))
    for t,s in c.execute('SELECT id,qn FROM talksets WHERE dataset=?',(d,)):
        index(c,d,t,s)

def retrieve(c,d,norm,speaker):
    """Compatibility entry point for a single room."""
    return list(retrieve_many(c,[d],norm,speaker))

def retrieve_many(c,datasets,norm,speaker):
    """Use one IDF scale, but reserve posting and candidate capacity for each room."""
    where=' AND ans=?' if speaker else ''
    tail=(speaker,) if speaker else ()
    hits={d:Counter() for d in datasets}
    total=sum(c.execute('SELECT coalesce((SELECT total FROM corpus_size WHERE dataset=?),0)',
                        (d,)).fetchone()[0] for d in hits)
    denom=0.
    factors={'i':.45,'b':1.6,'c':.36,'w':1.9,'t':.7,'h':.85}
    for term in sorted(features(norm),key=lambda s:('whtbic'.index(s[0]),s))[:100]:
        postings={}
        for d in hits:
            rows=c.execute("""SELECT p.talk FROM search_index p JOIN talksets t ON p.talk=t.id
                WHERE p.dataset=? AND p.term=? AND t.dataset=p.dataset AND t.enabled=1"""+
                where+' ORDER BY p.talk DESC LIMIT 600',(d,term)+tail)
            postings[d]=[r[0] for r in rows]
        df=sum(map(len,postings.values()))
        weight=factors[term[0]]*(1+log((1+total)/(1+df)))
        denom+=weight
        for d,ids in postings.items():
            for t in ids:
                hits[d][t]+=weight
    for d,counts in hits.items():
        exact=c.execute('SELECT id FROM talksets WHERE dataset=? AND enabled=1 AND qn=?'+
                        where+' ORDER BY id DESC LIMIT 180',(d,norm)+tail)
        ids={r[0] for r in exact}|{t for t,_ in counts.most_common(140)}
        if not ids:
            continue
        rows=c.execute('SELECT * FROM talksets WHERE dataset=? AND enabled=1'+where+
                       ' AND id IN ('+','.join('?'*len(ids))+')',(d,)+tail+tuple(ids))
        for row in rows:
            yield dict(row),counts[row['id']]/max(denom,.01)
