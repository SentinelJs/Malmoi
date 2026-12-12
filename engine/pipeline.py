import hashlib
from collections import Counter
from datetime import date
from . import db,parser,clean,turns,sessions,direct,group,talksets,index
from .normalize import normalize

defaults=dict(kind='auto',include=[],exclude=[],start='',end='',merge=45,session=1800,window=12,
              delay=600,threshold=.56,context=4,minlen=1,maxlen=1000,url=False,emoji=False,
              privacy='mask',swear=True)
limits=dict(merge=(0,3600),session=(1,86400),window=(1,60),delay=(1,86400),threshold=(0,1),
            context=(0,10),minlen=(1,5000),maxlen=(1,5000))

def settings(options):
    cfg={k:options.get(k,v) for k,v in defaults.items()}
    for k,(lo,hi) in limits.items():
        if not lo<=cfg[k]<=hi or (k!='threshold' and type(cfg[k])!=int):
            raise ValueError('설정 범위 확인 • '+k)
    if cfg['privacy'] not in ('mask','keep','exclude') or cfg['kind'] not in ('auto','private','group'):
        raise ValueError('채팅방 유형 또는 개인정보 설정을 확인하세요.')
    if cfg['minlen']>cfg['maxlen'] or (cfg['start'] and cfg['end'] and cfg['start']>cfg['end']):
        raise ValueError('시작일·종료일 또는 메시지 길이 범위를 확인하세요.')
    return cfg

def batch(items,tick,step):
    for i,x in enumerate(items,1):
        if i%500==0:
            tick(step,i,len(items))
        yield x
    tick(step,len(items),len(items))

def process(data,name,opts,save=False,d=0,tick=lambda *a:None):
    cfg=settings(opts)
    tick(1,len(data),len(data))
    tick(2,0,0)
    rows,meta=parser.parse(data,name,lambda n:tick(2,n,0))
    tick(2,len(rows),len(rows))
    if not any(r.speaker for r in rows):
        if save:
            raise ValueError('인식한 메시지가 없어 저장하지 않았습니다.')
        return dict(meta,invalid=True)
    with db.connect() as c:
        if save:
            c.execute('BEGIN IMMEDIATE')
        kind=db.room(c,d)['kind'] if d else meta['guess'] if cfg['kind']=='auto' else cfg['kind']
        people=Counter(r.speaker for r in rows if r.speaker)
        counts=Counter()
        duplicates=0
        dates=[]
        for r in batch(rows,tick,3):
            if r.stamp and r.speaker:
                dates.append(r.stamp[:10])
            sig=hashlib.sha256(db.dump([r.stamp,r.speaker,r.raw]).encode()).hexdigest()
            counts[sig]+=1
            r.key=sig+'-'+str(counts[sig])
            if d and c.execute('SELECT 1 FROM messages WHERE dataset=? AND signature=?',(d,r.key)).fetchone():
                duplicates+=1
                r.reason='중복'
                continue
            clean.clean(r,cfg)
        del counts
        words,sentences,reasons=Counter(),Counter(),Counter()
        valid=length=0
        for r in batch(rows,tick,4):
            if not r.reason:
                r.norm=normalize(r.text)
                if not r.norm:
                    r.reason='검색 문자 없음'
            if r.reason:
                reasons[r.reason]+=1
            else:
                valid+=1
                length+=len(r.text)
                words.update(r.norm.split())
                sentences[r.text]+=1
        tick(5,0,len(rows))
        ts=turns.merge(rows,cfg)
        tick(5,len(rows),len(rows))
        tick(6,0,len(ts))
        ss=sessions.split(ts,cfg['session'])
        tick(6,len(ts),len(ts))
        analyzer=group if kind=='group' else direct
        links=[]
        tick(7,0,len(ts))
        done=0
        for session in ss:
            links.extend(analyzer.links(session,cfg,lambda i:tick(7,done+i,len(ts))))
            done+=len(session)
            if done%500==0:
                tick(7,done,len(ts))
        tick(7,len(ts),len(ts))
        first,last=min(dates),max(dates)
        pairs={(q.norm,a.norm,q.speaker,a.speaker) for q,a,*_ in links}
        if d:
            pairs={key for key in pairs if not c.execute('SELECT 1 FROM talksets WHERE dataset=? AND qn=? AND an=? AND qs=? AND ans=?',(d,*key)).fetchone()}
        meta.update(kind=kind,total=len(rows),valid=valid,removed=len(rows)-valid,duplicates=duplicates,
                    reasons=reasons,people=dict(people.most_common()),first=first,last=last,
                    days=(date.fromisoformat(last)-date.fromisoformat(first)).days+1,
                    mean=round(length/max(valid,1),1),words=words.most_common(12),phrases=sentences.most_common(6),
                    pairs=len(pairs),relations=len(links),sessions=len(ss),turns=len(ts),
                    preview=[[q.text,a.text,q.speaker,a.speaker,round(sc,3)] for q,a,sc,_ in links[:8]])
        if not save:
            return meta
        pair_count=len(pairs)
        del words,sentences,pairs,dates
        if not d:
            d=db.create(c,opts.get('name','').strip() or meta['title'],kind)
        meta['dataset']=d
        if duplicates==len(rows):
            tick(10,0,0)
            return meta
        total_work=len(ts)+len(rows)+len(links)
        completed=0
        tick(8,0,total_work)
        bid=c.execute('INSERT INTO imports(dataset,filename,codec,config) VALUES(?,?,?,?)',(d,name,meta['encoding'],db.dump(cfg))).lastrowid
        for session in ss:
            sid=c.execute('INSERT INTO sessions(dataset,started,ended) VALUES(?,?,?)',(d,str(session[0].start),str(session[-1].end))).lastrowid
            for t in session:
                completed+=1
                if completed%500==0:
                    tick(8,completed,total_work)
                t.sid=sid
                t.tid=c.execute('INSERT INTO turns(session,speaker,text,norm,started,ended) VALUES(?,?,?,?,?,?)',
                                (sid,t.speaker,t.text,t.norm,str(t.start),str(t.end))).lastrowid
                for r in t.rows:
                    r.mid=t.tid
        added=Counter()
        for r in rows:
            completed+=1
            if completed%500==0:
                tick(8,completed,total_work)
            if r.reason=='중복':
                continue
            if r.speaker:
                added[r.speaker]+=1
            r.mid=c.execute('''INSERT INTO messages(dataset,batch,line,stamp,speaker,raw,text,norm,reason,turn,signature)
                             VALUES(?,?,?,?,?,?,?,?,?,?,?)''',(d,bid,r.line,r.stamp,r.speaker,r.raw,r.text,r.norm,r.reason,r.mid or None,r.key)).lastrowid
        for s,n in added.items():
            db.participant(c,d,s,n)
        start=c.execute('SELECT coalesce(max(id),0) FROM talksets').fetchone()[0]
        for link in batch(links,lambda step,n,total:tick(8,completed+n,total_work),8):
            talksets.save_pair(c,d,kind,link)
        tick(9,0,pair_count)
        for i,(t,norm) in enumerate(c.execute('SELECT id,qn FROM talksets WHERE id>?',(start,)),1):
            index.index(c,d,t,norm)
            if i%100==0:
                tick(9,i,pair_count)
        tick(9,pair_count,pair_count)
        tick(10,len(rows)-duplicates,len(rows))
    return meta
