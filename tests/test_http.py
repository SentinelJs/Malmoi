from http.client import HTTPConnection
import json,time,sqlite3,socket,threading
from unittest.mock import patch
from tests.test_engine import Storage,sample
from main import ThreadingHTTPServer,Handler
from engine import db

class HTTP(Storage):
    def setUp(self):
        super().setUp()
        self.server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        threading.Thread(target=self.server.serve_forever,daemon=True).start()

    def request(self,path,p=None,headers=None,status=200):
        conn=HTTPConnection('127.0.0.1',self.server.server_port,timeout=10)
        head={'X-Malmoi':'1'} if headers is None else headers
        body=p if isinstance(p,bytes) else json.dumps(p).encode() if p is not None else None
        conn.request('GET' if p is None else 'POST','/'+path,body,head)
        res=conn.getresponse()
        data=res.read()
        conn.close()
        self.assertEqual(res.status,status,data[:160])
        return json.loads(data) if 'application/json' in res.getheader('Content-Type') else data

    def submit(self,path,data,**opts):
        opts.setdefault('filename','가상 대화.txt')
        token=self.request(path,json.dumps(opts).encode()+b'\n'+data)
        for _ in range(350):
            r=self.request('job',token)
            if r['done']:
                self.assertNotIn('error',r)
                return r['result']
            time.sleep(.02)
        self.fail('job timeout')

    def test_offline(self):
        connect=socket.socket.connect
        def guard(sock,address):
            self.assertEqual(address[0],'127.0.0.1')
            return connect(sock,address)
        with patch.object(socket.socket,'connect',guard):
            for page in ('','chat','common.js','data.js','chat.js','logo.svg','style.css'):
                page_bytes=self.request(page)
                self.assertNotIn(b'https://',page_bytes)
                self.assertTrue(page_bytes)
            data=self.request('group.txt')
            self.assertEqual(data,sample('group'))
            preview=self.submit('preview',data)
            self.assertEqual(self.request('list',{})['rooms'],[])
            room=self.submit('save',data)
            d=room['dataset']
            self.assertEqual(room['pairs'],preview['pairs'])
            self.assertEqual(self.submit('preview',data,dataset=d)['valid'],0)
            result=self.request('chat',dict(text='오늘 게임 할 사람?',dataset=d,debug=True))
            self.assertEqual(result['answers'][0]['text'],'나 가능')
            self.assertTrue(result['debug']['ranks'][0]['file'])
            self.assertTrue(self.request('review',dict(dataset=d,query='기종'))['total'])
            mm=self.request('backup?id='+str(d))
            other=self.submit('restore',mm)['dataset']
            self.assertNotEqual(other,d)
            path=db.HOME/'copy.db'
            path.write_bytes(self.request('sqlite'))
            c=sqlite3.connect(path)
            self.assertEqual(c.execute('PRAGMA integrity_check').fetchone()[0],'ok')
            self.assertEqual(c.execute('SELECT count(*) FROM datasets').fetchone()[0],2)
            c.close()
            self.assertEqual(self.submit('restore',path.read_bytes())['restored'],2)
            self.assertEqual(len(self.request('list',{})['rooms']),4)
    def test_rejections(self):
        self.request('list',{},headers={},status=403)
        self.request('list',{},headers={'X-Malmoi':'1','Origin':'https://other.invalid'},status=403)
        self.request('',headers={'Host':'unrelated.invalid'},status=403)
        self.request('../data/chat.sqlite3',status=404)

    def test_old_client_null_person_weight(self):
        d=self.request('create',{'name':'테스트','kind':'private'})['dataset']
        for speaker in ['가','나']:
            self.request('teach',dict(dataset=d,ans=speaker,q='ㄴㅇ',a=speaker+'의 답변'))
        p=dict(text='ㄴㅇ',dataset=d,mode='person',speaker='가',history=[],weights={'person':None})
        result=self.request('chat',p)
        self.assertEqual([r['text'] for r in result['answers']],['가의 답변'])
        p.update(debug=True,history=[{'text':'이전 메시지','time':None}])
        for value in (None,{},dict(person=None),dict(person=0),dict(person=32)):
            result=self.request('chat',dict(p,weights=value))
            self.assertEqual(result['debug']['weights']['person'],1 if not value or value['person'] is None else value['person'])
            self.assertEqual(result['answers'][0]['speaker'],'가')
        for mode in ('all','group'):
            result=self.request('chat',dict(p,mode=mode))
            self.assertTrue(result['answers'])
        for value in ('bad',dict(person='abc'),dict(person=101)):
            r=self.request('chat',dict(p,weights=value),status=400)
            self.assertIn('가중치',r['error'])

    def test_multi_room_actions(self):
        a=self.submit('save',sample('direct'),name='친구')['dataset']
        b=self.submit('save',sample('group'),name='단체')['dataset']
        r=self.request('chat',dict(text='오늘 게임 할 사람?',datasets=[a,b],debug=True,top=1))
        answer=r['answers'][0]
        self.assertEqual((answer['dataset'],answer['dataset_name']),(b,'단체'))
        self.assertEqual(len(r['debug']['datasets']),2)
        ref=dict(dataset=b,id=answer['id'])
        src=self.request('source',ref)['rows']
        self.assertEqual(src[0]['raw'],'오늘 게임 할 사람?')
        self.request('rate',dict(ref,rating=1))
        self.request('rate',dict(ref,dataset=a,rating=-1),status=400)
        self.request('teach',dict(dataset=a,q='초콜릿무스',a='디저트',ans='마루'))
        self.assertFalse(self.request('chat',dict(datasets=[b],text='초콜릿무스'))['answers'])
        res=self.request('chat',dict(datasets=[a,b],text='초콜릿무스'))
        self.assertEqual(res['answers'][0]['dataset'],a)
        self.request('chat',dict(text='무시',datasets=[]),status=400)
