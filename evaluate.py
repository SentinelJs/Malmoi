"""Synthetic, chronological evaluation; no reads from live user datasets."""
import json,tempfile
from pathlib import Path
from engine import db,pipeline,search

def evaluate():
    original=db.HOME
    try:
        with tempfile.TemporaryDirectory() as tmp:
            db.HOME=Path(tmp)
            db.init()
            return run()
    finally:
        db.HOME=original

def run():
    gold=json.loads((db.ROOT/'tests/gold.json').read_text(encoding='utf8'))
    def load(name):
        return pipeline.process((db.ROOT/'samples'/name).read_bytes(),name,{},True)
    test=load('eval_group.txt')
    with db.connect() as c:
        # Ground truth indexes are one-based message ordinals, including attachment markers.
        predicted={tuple(x) for x in c.execute('''SELECT q.line-2,a.line-2 FROM relationships r
            JOIN messages q ON q.turn=r.qturn JOIN messages a ON a.turn=r.aturn''')}
    expected={tuple(row) for row in gold['group_message_pairs']}
    true=len(predicted&expected)
    p=true/max(1,len(predicted))
    r=true/len(expected)
    print('단체방 관계 · 정답',len(expected),'예측',len(predicted),'일치',true)
    print('Precision %.3f  Recall %.3f  F1 %.3f'%(p,r,2*p*r/max(p+r,1e-9)))
    print('추가',sorted(predicted-expected),'누락',sorted(expected-predicted))
    train=load('direct.txt')
    rr=[]
    with db.connect() as c:
        for date,q,history,answers in gold['retrieval_sessions']:
            assert train['last']<date
            request=dict(dataset=train['dataset'],text=q,history=[dict(text=t,bot=i==len(history)-1)
                         for i,t in enumerate(history)],debug=True,top=10)
            out=search.reply(c,request)
            pool=[row for row in out['debug']['ranks'] if row['prob']>0]
            rank=next((i for i,x in enumerate(pool,1) if x['a'] in answers),0)
            print(date,q,'→',rank or '미검출')
            rr.append(1/rank if rank else 0)
    print('검색 평가',len(rr),'세션')
    print('Hit@1 %.3f  Hit@3 %.3f  MRR@10 %.3f'%tuple(sum(fn(x) for x in rr)/len(rr)
          for fn in (lambda x:x==1,lambda x:x>=1/3,lambda x:x)))

if __name__=='__main__':
    evaluate()
