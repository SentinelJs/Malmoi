"""Run with python main.py. All browser requests stay on loopback."""
import argparse,json,shutil,sqlite3,tempfile,threading,time,uuid
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlsplit,parse_qs
from pathlib import Path
from engine import db,pipeline,search,talksets,rerank,index,backup

WEB=db.ROOT/'web'
JOBS={}
LOCK=threading.Lock()
WORK=threading.Semaphore(1)
MAX=256*1024*1024

def start(data,opts,mode):
    token=uuid.uuid4().hex
    with LOCK:
        for k in list(JOBS):
            if JOBS[k].get('expires',float('inf'))<time.time():
                del JOBS[k]
        JOBS[token]=dict(step=0,count=0,total=0,done=False)
    def tick(step,count,total):
        with LOCK:
            JOBS[token].update(step=step,count=count,total=total)
    def run():
        with WORK:
            try:
                if mode=='restore':
                    with db.connect() as c:
                        result=backup.import_file(c,data,tick)
                else:
                    result=pipeline.process(data,opts['filename'],opts,mode=='save',int(opts.get('dataset',0)),tick)
                status=dict(result=result)
            except Exception as exc:
                status=dict(error=str(exc) or '처리 실패')
            with LOCK:
                JOBS[token].update(**status,done=True,expires=time.time()+60)
    threading.Thread(target=run,daemon=True).start()
    return {'token':token}

def action(c,op,p):
    if op=='list':
        return dict(rooms=db.inventory(c),config=pipeline.defaults,search=search.defaults,weights=rerank.WEIGHTS)
    if op=='job':
        with LOCK:
            token=p['token']
            if token not in JOBS:
                raise ValueError('작업이 만료되었습니다.')
            row=JOBS[token].copy()
            if row['done']:
                del JOBS[token]
            return row
    if op=='create':
        return dict(dataset=db.create(c,p['name'],p['kind']))
    if op=='chat':
        return search.reply(c,p)
    if op=='teach':
        return talksets.manual(c,p)
    d=int(p['dataset'])
    db.room(c,d)
    if op=='review':
        return talksets.review(c,p)
    if op=='rename':
        if not p['name'].strip():
            raise ValueError('이름을 입력하세요.')
        c.execute('UPDATE datasets SET name=? WHERE id=?',(p['name'].strip()[:120],d))
    elif op=='drop' and p.get('confirm') is True:
        c.execute('DELETE FROM datasets WHERE id=?',(d,))
    elif op=='reindex':
        index.rebuild(c,d)
    else:
        t=int(p['id'])
        if not c.execute('SELECT 1 FROM talksets WHERE dataset=? AND id=?',(d,t)).fetchone():
            raise ValueError('대상을 찾을 수 없습니다.')
        if op=='source':
            return dict(rows=talksets.sources(c,t))
        if op=='toggle':
            c.execute('UPDATE talksets SET enabled=1-enabled WHERE id=?',(t,))
        elif op=='remove' and p.get('confirm') is True:
            c.execute('DELETE FROM talksets WHERE id=?',(t,))
        elif op=='rate' and p['rating'] in (-1,1):
            c.execute('INSERT INTO feedback(talk,rating) VALUES(?,?)',(t,p['rating']))
            c.execute('UPDATE talksets SET quality=max(0,min(1,quality+?)) WHERE id=?',(.15*p['rating'],t))
        else:
            raise ValueError('잘못된 요청입니다.')
    return dict(ok=True)

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def check(self):
        host=self.headers.get('Host','')
        if host not in ('127.0.0.1:'+str(self.server.server_port),'localhost:'+str(self.server.server_port)):
            return False
        return self.headers.get('Origin','http://'+host)=='http://'+host and self.headers.get('Sec-Fetch-Site','none') in ('same-origin','none')

    def headers_for(self,code,mime,size):
        self.send_response(code)
        self.send_header('Content-Type',mime)
        self.send_header('Content-Length',str(size))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Content-Security-Policy',"default-src 'self'; style-src 'self' 'unsafe-inline'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
    def send(self,body,mime='application/json; charset=utf-8',code=200):
        if not isinstance(body,bytes):
            body=db.dump(body).encode()
        self.headers_for(code,mime,len(body))
        self.end_headers()
        self.wfile.write(body)
    def do_GET(self):
        if not self.check():
            return self.send({},code=403)
        u=urlsplit(self.path)
        paths={'/':'index.html','/chat':'chat.html','/style.css':'style.css','/common.js':'common.js',
               '/data.js':'data.js','/chat.js':'chat.js','/logo.svg':'logo.svg',
               '/direct.txt':'../samples/direct.txt','/group.txt':'../samples/group.txt'}
        if u.path in ('/backup','/sqlite'):
            try:
                with tempfile.TemporaryDirectory(dir=db.HOME) as tmp,db.connect() as c:
                    if u.path=='/sqlite':
                        filename='malmoi.sqlite3'
                        path=Path(tmp)/filename
                        dest=sqlite3.connect(path)
                        try:
                            c.backup(dest)
                        finally:
                            dest.close()
                    else:
                        d=int(parse_qs(u.query)['id'][0])
                        filename='malmoi-'+str(d)+'.mm'
                        path=Path(tmp)/filename
                        with path.open('wb') as f:
                            backup.export(c,d,f)
                    self.headers_for(200,'application/octet-stream',path.stat().st_size)
                    self.send_header('Content-Disposition','attachment; filename="'+filename+'"')
                    self.end_headers()
                    with path.open('rb') as f:
                        shutil.copyfileobj(f,self.wfile)
                return
            except (ValueError,KeyError,sqlite3.Error) as e:
                return self.send(dict(error=str(e)),code=400)
        if u.path not in paths:
            return self.send({},code=404)
        file=WEB/paths[u.path]
        mime={'.css':'text/css','.html':'text/html','.js':'text/javascript','.svg':'image/svg+xml','.txt':'text/plain'}[file.suffix]
        self.send(file.read_bytes(),mime+'; charset=utf-8')
    def do_POST(self):
        if not self.check() or self.headers.get('X-Malmoi')!='1':
            return self.send({},code=403)
        try:
            n=int(self.headers['Content-Length'])
            if not 0<n<=MAX:
                raise ValueError('요청 크기를 확인하세요. 최대 256 MiB입니다.')
            data=self.rfile.read(n)
            if len(data)!=n:
                raise ValueError('전송이 중단됐습니다.')
            if self.path in ('/save','/preview','/restore'):
                head,body=data.split(b'\n',1)
                res=start(body,json.loads(head),self.path[1:])
            else:
                with db.connect() as c:
                    res=action(c,self.path[1:],json.loads(data))
        except Exception as e:
            return self.send(dict(error=str(e) or '잘못된 입력입니다.'),code=400)
        self.send(res)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    db.HOME.mkdir(parents=True,exist_ok=True)
    settings_path=db.HOME/'settings.json'
    if not settings_path.exists():
        settings_path.write_text(db.dump({'port':8765}),encoding='utf8')
    try:
        port=int(json.loads(settings_path.read_text(encoding='utf8'))['port'])
        if not 1<=port<=65535:
            raise ValueError()
    except (ValueError,TypeError,KeyError):
        port=8765
        print('settings.json 포트 오류 • 8765 사용')
    parser.add_argument('--port',type=int,default=port)
    args=parser.parse_args()
    db.init()
    with ThreadingHTTPServer(('127.0.0.1',args.port),Handler) as server:
        print('말모이 • http://127.0.0.1:'+str(server.server_port)+'   종료 Ctrl+C',flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
