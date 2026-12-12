import json
from datetime import datetime
from . import db,index
from .normalize import normalize
from .clean import sanitize

def add(c,d,kind,q,a,qs,ans,ctx,confidence,quality,delay=None,sid=None,source=None,stamp=None,origin='자동'):
    qn,an=normalize(q),normalize(a)
    if not qn or not an:
        raise ValueError('검색 가능한 질문과 답변을 입력해 주세요.')
    key=(d,qn,an,qs,ans)
    r=c.execute('SELECT id FROM talksets WHERE dataset=? AND qn=? AND an=? AND qs=? AND ans=?',key).fetchone()
    if r:
        c.execute('UPDATE talksets SET freq=freq+1,confidence=max(confidence,?) WHERE id=?',(confidence,r[0]))
        return r[0],False
    t=c.execute('''INSERT INTO talksets(dataset,kind,q,qn,a,an,qs,ans,context,delay,session,confidence,quality,source,stamp,origin)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',(d,kind,q,qn,a,an,qs,ans,db.dump(ctx),delay,sid,confidence,quality,source,stamp,origin)).lastrowid
    return t,True

def save_pair(c,d,kind,link):
    q,a,score,prev=link
    ctx=[p.text for p in prev]
    quality=.85 if len(a.norm)>1 and len(a.text)<300 else .62
    t,new=add(c,d,kind,q.text,a.text,q.speaker,a.speaker,ctx,score,quality,int(a.gap(q)),q.sid,q.rows[0].mid,a.rows[0].stamp)
    c.execute('INSERT INTO relationships(talk,qturn,aturn,confidence,context) VALUES(?,?,?,?,?)',(t,q.tid,a.tid,score,db.dump(ctx)))
    return new

def manual(c,p):
    from .pipeline import defaults
    d=int(p['dataset'])
    kind=db.room(c,d)['kind']
    cfg=dict(defaults,privacy=p.get('privacy','mask'))
    if cfg['privacy'] not in ('mask','exclude','keep'):
        raise ValueError('개인정보 설정을 확인하세요.')
    q,a=[sanitize(p[k],cfg)[0] for k in ('q','a')]
    qs=p.get('qs','사용자').strip() or '사용자'
    ans=p['ans'].strip()
    ctx=[sanitize(s,cfg)[0] for s in p.get('context','').splitlines()[-10:]]
    if not ans or not normalize(q) or not normalize(a):
        raise ValueError('질문, 답변, 응답자 또는 개인정보 설정을 확인하세요.')
    t=int(p.get('id',0))
    if t:
        if not c.execute('SELECT 1 FROM talksets WHERE id=? AND dataset=?',(t,d)).fetchone():
            raise ValueError('항목을 찾을 수 없습니다.')
        c.execute("""UPDATE talksets SET q=?,qn=?,a=?,an=?,qs=?,ans=?,context=?,origin='수정',confidence=1 WHERE id=?""",
                  (q,normalize(q),a,normalize(a),qs,ans,db.dump(ctx),t))
        c.execute('DELETE FROM search_index WHERE talk=?',(t,))
    else:
        t,new=add(c,d,kind,q,a,qs,ans,ctx,1.,.95,stamp=datetime.now().isoformat(' ',timespec='seconds'),origin='직접')
        if not new:
            c.execute('UPDATE talksets SET enabled=1 WHERE id=?',(t,))
    db.participant(c,d,ans)
    index.index(c,d,t,normalize(q))
    return {'id':t}

def review(c,p):
    d=int(p['dataset'])
    args=(d,float(p.get('confidence',1)),p.get('query','').strip())
    where=' FROM talksets WHERE dataset=? AND confidence<=? AND (instr(lower(q||char(10)||a||char(10)||ans||char(10)||qs),lower(?))>0)'
    total=c.execute('SELECT count(*)'+where,args).fetchone()[0]
    rows=c.execute('SELECT *'+where+' ORDER BY id DESC LIMIT 25 OFFSET ?',args+(int(p.get('offset',0)),))
    return dict(total=total,rows=[dict(x) for x in rows])

def sources(c,t):
    return [dict(r) for r in c.execute('''SELECT i.filename,m.line,m.speaker,m.raw,m.stamp,r.id relation,
            CASE WHEN m.turn=r.qturn THEN '질문' ELSE '답변' END role
            FROM relationships r JOIN messages m ON m.turn IN (r.qturn,r.aturn) JOIN imports i ON i.id=m.batch
            WHERE r.talk=? ORDER BY r.id,m.line LIMIT 150''',(t,))]
