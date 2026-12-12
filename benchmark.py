"""Create a temporary synthetic corpus. Never opens the normal database."""
import tempfile,time,statistics,sys
from pathlib import Path
from engine import db,pipeline,search

def run(n):
    data=('2026년 1월 1일\n'+'\n'.join('[%s] [%02d:%02d:%02d] %s %d'%(
        'AB'[i%2],i//3600%24,i//60%60,i%60,'순서 확인' if i%2==0 else '도착했어',i) for i in range(n))).encode()
    db.init()
    start=time.perf_counter()
    r=pipeline.process(data,'stress.txt',{},True)
    print('메시지 %d건, 신규 %d쌍, 저장 %.3f초'%(n,r['pairs'],time.perf_counter()-start))
    times=[]
    with db.connect() as c:
        for i in range(30):
            k=2*((i*173)%((n-1)//2))
            start=time.perf_counter()
            outcome=search.reply(c,dict(dataset=r['dataset'],text='순서 확인 '+str(k),top=1))
            times.append((time.perf_counter()-start)*1000)
            assert outcome['answers'][0]['text']=='도착했어 '+str(k+1)
        assert c.execute('PRAGMA quick_check').fetchone()[0]=='ok'
    print('DB %.1f MiB, 상위 1개 검색 30회 중앙값 %.2f ms, P95 %.2f ms'%(
        (db.HOME/'chat.sqlite3').stat().st_size/2**20,statistics.median(times),sorted(times)[28]))
if __name__=='__main__':
    with tempfile.TemporaryDirectory() as t:
        db.HOME=Path(t)
        run(int(sys.argv[1]) if len(sys.argv)>1 else 10000)
