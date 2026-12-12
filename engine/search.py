import time
from . import db,index,context,rerank,sampler,clean,talksets
from .normalize import normalize

fallback={'unknown':'아직 모르는 말이에요.','explain':'조금 더 설명해 줄래요?',
          'safe':'다른 이야기를 해 볼까요?','silent':'','teach':'어울리는 답변을 가르쳐 주세요.'}
defaults=dict(mode='all',speaker='',minimum=.38,top=6,temperature=.075,repeat=.58,influence=.75,
              exact=.8,fallback='teach',privacy='mask',swear=True,debug=False)
def read_weights(values):
    """Older clients could send null for the person slider. Preserve intentional zeroes."""
    if values is None:
        values={}
    error='검색 가중치를 확인하세요.'
    if not isinstance(values,dict):
        raise ValueError(error)
    weights={}
    for key,default in rerank.WEIGHTS.items():
        value=values.get(key)
        if value is None or value=='':
            value=default
        try:
            weights[key]=float(value)
        except (TypeError,ValueError,OverflowError):
            raise ValueError(error) from None
    if not all(0<=w<=100 for w in weights.values()) or not sum(weights.values()):
        raise ValueError(error)
    return weights

def selected_rooms(c,p):
    """Explicit multi-room selection takes precedence over the legacy dataset key."""
    ids=p.get('datasets',[p.get('dataset')])
    if not isinstance(ids,list) or not ids:
        raise ValueError('대화에 사용할 데이터셋을 하나 이상 선택하세요.')
    rooms={}
    for value in ids:
        if isinstance(value,str) and value.isdecimal() and len(value)<=19:
            value=int(value)
        if type(value) is not int or not 0<value<2**63:
            raise ValueError('데이터셋 선택을 확인하세요.')
        if value not in rooms:
            rooms[value]=db.room(c,value)['name']
    return rooms

def reply(c,p,model=rerank.semantic):
    start=time.perf_counter()
    rooms=selected_rooms(c,p)
    counts={d:0 for d in rooms}
    cfg={**defaults,**p}
    for key in ('minimum','repeat','influence','exact','temperature'):
        if not 0<=cfg[key]<=1:
            raise ValueError('검색 설정 범위를 확인하세요.')
    if (cfg['temperature']<.001 or not 1<=cfg['top']<=30 or cfg['mode'] not in ('person','group','all')
        or cfg['privacy'] not in ('mask','exclude','keep')):
        raise ValueError('응답 설정을 확인하세요.')
    speaker=cfg['speaker'] if cfg['mode']=='person' else ''
    if cfg['mode']=='person' and not speaker:
        raise ValueError('모방할 참여자를 선택하세요.')
    text=p['text'].strip()
    if not 0<len(text)<=1000:
        raise ValueError('입력은 1~1,000자로 작성하세요.')
    norm=normalize(text)
    hist=p.get('history',[])[-8:]
    history=context.recent(hist)
    repeats=[normalize(h['text']) for h in reversed(hist) if h.get('bot')]
    weights=read_weights(p.get('weights'))
    ranks=[]
    for r,tf in index.retrieve_many(c,rooms,norm,speaker) if norm else []:
        if (not cfg['swear'] and clean.bad.search(r['a'])) or (cfg['privacy']=='exclude' and
                (clean.private.search(r['a']) or '[비공개]' in r['a'])):
            continue
        if cfg['privacy']=='mask':
            r['a']=clean.private.sub('[비공개]',r['a'])
            if r['a'].strip()=='[비공개]':
                continue
            r['an']=normalize(r['a'])
        counts[r['dataset']]+=1
        r['dataset_name']=rooms[r['dataset']]
        ranks.append(rerank.rank(r,norm,tf,history,repeats,cfg,weights,model))
    ranks.sort(key=lambda r:(-r['score'],r['id']))
    if len(rooms)>1:
        # Alternate rooms only within exact score ties, before global Top-K.
        positions={}
        def order(row):
            key=(row['score'],row['dataset'])
            positions[key]=positions.get(key,0)+1
            return -row['score'],positions[key],row['id']
        ranks.sort(key=order)
    chosen=sampler.sample(ranks,cfg)
    res={'answers':[dict(id=r['id'],text=r['a'],speaker=r['ans'],
                         dataset=r['dataset'],dataset_name=r['dataset_name']) for r in chosen],
         'system':None if chosen else fallback[cfg['fallback']]}
    if cfg['debug']:
        details=[]
        for r in ranks:
            if len(details)>=30 and not (r['prob'] or r in chosen):
                continue
            src=c.execute('''SELECT i.filename,m.line FROM messages m JOIN imports i ON i.id=m.batch WHERE m.id=?''',(r['source'],)).fetchone()
            r['file']=dict(src) if src else None
            r['selected']=r in chosen
            r['reason']=('정확 일치' if r['match'] else '유사 질문')+(' · 문맥 일치' if r['ctx']>.35 else '')
            if not r['relevant']:
                r['reason']='관련성 부족'
            elif r['score']<cfg['minimum']:
                r['reason']='최소 점수 미달'
            elif r['selected']:
                r['reason']+=' · 확률 선택'
            elif not r['prob']:
                r['reason']+=' · 선택 범위 밖 또는 중복'
            details.append(r)
        breakdown=[dict(id=d,name=name,count=counts[d]) for d,name in rooms.items()]
        res['debug']=dict(datasets=breakdown,input=text,norm=norm,history=history,weights=weights,count=len(ranks),ranks=details,
                          ms=round((time.perf_counter()-start)*1000,2))
    return res
