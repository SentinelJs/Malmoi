import sqlite3,json,os
from pathlib import Path
from contextlib import contextmanager

ROOT=Path(__file__).resolve().parents[1]
HOME=Path(os.environ.get('MALMOI_HOME',ROOT/'data')).resolve()
def dump(x):
    return json.dumps(x,ensure_ascii=False,separators=(',',':'))

@contextmanager
def connect():
    c=sqlite3.connect(HOME/'chat.sqlite3',timeout=30)
    c.row_factory=sqlite3.Row
    try:
        c.execute('PRAGMA foreign_keys=ON')
        with c:
            yield c
    finally:
        c.close()

def init():
    HOME.mkdir(parents=True,exist_ok=True)
    with connect() as c:
        version=c.execute('PRAGMA user_version').fetchone()[0]
        if version>1:
            raise ValueError('새 버전 데이터베이스입니다. 프로그램을 업데이트하세요.')
        c.execute('PRAGMA journal_mode=WAL')
        if version<1:
            c.executescript('BEGIN;\n'+(ROOT/'engine/schema.sql').read_text(encoding='utf8')+
                            '\nPRAGMA user_version=1;\nCOMMIT;')
        c.execute("INSERT OR IGNORE INTO settings VALUES('schema','1')")

def room(c,id):
    r=c.execute('SELECT * FROM datasets WHERE id=?',(id,)).fetchone()
    if not r:
        raise ValueError('데이터셋을 선택해 주세요.')
    return dict(r)

def create(c,name,kind):
    if kind not in ('private','group') or not name.strip():
        raise ValueError('이름과 유형을 확인해 주세요.')
    return c.execute('INSERT INTO datasets(name,kind) VALUES(?,?)',(name.strip()[:120],kind)).lastrowid

def participant(c,d,s,n=0):
    c.execute('''INSERT INTO participants VALUES(?,?,?) ON CONFLICT(dataset,speaker)
                 DO UPDATE SET total=total+excluded.total''',(d,s,n))

def inventory(c):
    out=[]
    for r in c.execute('SELECT * FROM datasets ORDER BY id DESC'):
        item=dict(r)
        d=r['id']
        item['people']={a:b for a,b in c.execute('SELECT speaker,total FROM participants WHERE dataset=? ORDER BY total DESC',(d,))}
        item.update(dict(c.execute("""SELECT count(*) total, count(CASE WHEN reason='' THEN 1 END) valid,
            min(nullif(stamp,'')) first,max(stamp) last, round(avg(CASE WHEN reason='' THEN length(text) END),1) mean
            FROM messages WHERE dataset=?""",(d,)).fetchone()))
        item['pairs'],item['active']=c.execute('SELECT count(*),coalesce(sum(enabled),0) FROM talksets WHERE dataset=?',(d,)).fetchone()
        item['sessions']=c.execute('SELECT count(*) FROM sessions WHERE dataset=?',(d,)).fetchone()[0]
        out.append(item)
    return out
