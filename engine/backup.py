"""Data-only round trip. No executing uploaded SQL or attaching user databases."""
import json
from . import db,index

# Topological order also defines import ID remapping.
REFS={
    'datasets':{},
    'participants':{'dataset':'datasets'},
    'imports':{'dataset':'datasets'},
    'sessions':{'dataset':'datasets'},
    'turns':{'session':'sessions'},
    'messages':{'dataset':'datasets','turn':'turns','batch':'imports'},
    'talksets':{'dataset':'datasets','session':'sessions','source':'messages'},
    'relationships':{'talk':'talksets','qturn':'turns','aturn':'turns'},
    'feedback':{'talk':'talksets'}
}
def fields(c,table):
    return [r[1] for r in c.execute('PRAGMA table_info('+table+')')]

def export(c,d,f):
    db.room(c,d)
    c.execute('BEGIN')
    f.write(b'MALMOI-1\n')
    for table in REFS:
        clause={'datasets':'id=?','turns':'session IN (SELECT id FROM sessions WHERE dataset=?)',
                'relationships':'talk IN (SELECT id FROM talksets WHERE dataset=?)',
                'feedback':'talk IN (SELECT id FROM talksets WHERE dataset=?)'}.get(table,'dataset=?')
        for row in c.execute('SELECT * FROM '+table+' WHERE '+clause,(d,)):
            f.write((db.dump([table,tuple(row)])+'\n').encode())
    f.write(b'END\n')

def restore(c,f,tick):
    if f.readline()!=b'MALMOI-1\n':
        raise ValueError('말모이 .mm 백업을 선택해 주세요.')
    maps={t:{} for t in REFS}
    names={k:fields(c,k) for k in REFS}
    if not c.in_transaction:
        c.execute('BEGIN IMMEDIATE')
    for n,line in enumerate(f,1):
        if line==b'END\n':
            break
        table,values=json.loads(line)
        if table not in REFS or len(names[table])!=len(values):
            raise ValueError('백업 구조 오류')
        row=dict(zip(names[table],values))
        key=row.pop('id',None)
        for field,target in REFS[table].items():
            if row[field] is not None:
                row[field]=maps[target][row[field]]
            elif field in ('dataset','talk','batch','qturn','aturn') or table=='turns':
                raise ValueError('참조 오류')
        if table=='datasets':
            row['name']+=' (복원)'
        if table=='talksets' and not isinstance(json.loads(row['context']),list):
            raise ValueError('문맥 오류')
        k=c.execute('INSERT INTO '+table+'('+','.join(row)+') VALUES('+','.join('?'*len(row))+')',tuple(row.values())).lastrowid
        if key is not None:
            maps[table][key]=k
        if n%1000==0:
            tick(8,n,0)
    else:
        raise ValueError('끝이 잘린 백업입니다.')
    if len(maps['datasets'])!=1:
        raise ValueError('데이터셋 정보 오류')
    d=next(iter(maps['datasets'].values()))
    tick(9,0,0)
    index.rebuild(c,d)
    tick(10,n,n)
    return dict(dataset=d)

def import_file(c,data,tick):
    """Restore an exported room or clone a complete application snapshot, atomically."""
    import io,sqlite3,tempfile
    from pathlib import Path
    if data.startswith(b'MALMOI-1\n'):
        return restore(c,io.BytesIO(data),tick)
    if not data.startswith(b'SQLite format 3\x00'):
        raise ValueError('말모이 .mm 또는 .sqlite3 백업을 선택하세요.')
    with tempfile.TemporaryDirectory(dir=db.HOME) as folder:
        path=Path(folder)/'snapshot.db'
        path.write_bytes(data)
        src=sqlite3.connect(path.as_uri()+'?mode=ro&immutable=1',uri=True)
        src.row_factory=sqlite3.Row
        try:
            src.execute('PRAGMA trusted_schema=OFF')
            src.execute('PRAGMA query_only=ON')
            if src.execute('PRAGMA user_version').fetchone()[0]!=1:
                raise ValueError('지원하지 않는 백업 버전입니다.')
            # Require the same table, trigger and index declarations as this installation.
            schema="SELECT type,name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY type,name"
            if src.execute(schema).fetchall()!=c.execute(schema).fetchall():
                raise ValueError('현재 말모이와 다른 DB 구조입니다.')
            if src.execute('PRAGMA quick_check').fetchone()[0]!='ok' or src.execute('PRAGMA foreign_key_check').fetchone():
                raise ValueError('손상된 DB입니다.')
            ids=[r[0] for r in src.execute('SELECT id FROM datasets')]
            if not ids:
                raise ValueError('비어 있는 백업입니다.')
            c.execute('BEGIN IMMEDIATE')
            for old in ids:
                with tempfile.TemporaryFile(dir=folder) as f:
                    export(src,old,f)
                    src.rollback()
                    f.seek(0)
                    out=restore(c,f,tick)
            return dict(out,restored=len(ids))
        finally:
            src.close()
