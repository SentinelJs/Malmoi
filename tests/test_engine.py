import io,random,sqlite3,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch
from engine import db,backup,parser,clean,pipeline,search,talksets,index,rerank
from engine.normalize import normalize
from main import action

def sample(name):
    return (db.ROOT/'samples'/(name+'.txt')).read_bytes()

def pc(s):
    return ('--------------- 2026년 3월 7일 토요일 ---------------\n'+s).encode()

class Storage(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        orig=db.HOME
        self.addCleanup(setattr,db,'HOME',orig)
        db.HOME=Path(tmp.name)/'data'
        db.init()

    def load(self,name='direct',**cfg):
        return pipeline.process(sample(name),name,cfg,True)['dataset']

    def ask(self,d,text,**opts):
        with db.connect() as c:
            return search.reply(c,dict(dataset=d,text=text,**opts))

    def teach(self,d,q,a,ans='누리',**opts):
        with db.connect() as c:
            return talksets.manual(c,dict(dataset=d,q=q,a=a,ans=ans,**opts))['id']

    def act(self,d,op,**p):
        with db.connect() as c:
            return action(c,op,dict(dataset=d,**p))

class Parsing(Storage):
    def test_mobile_multiline(self):
        rows,meta=parser.parse(sample('direct'))
        self.assertEqual((meta['title'],meta['guess'],len(rows)),('구름','private',25))
        self.assertEqual(rows[0].stamp,'2026-03-25 18:00:00')
        self.assertEqual(rows[9].raw,'떡볶이 어때\n치즈 추가해서!')
    def test_clocks_and_encodings(self):
        base='2026년 1월 1일 오전 12:01, 가 : 새해\n2026. 1. 1. 오후 12:05:30, 나 : 떡국'
        for codec in ('cp949','utf-8-sig','utf-16','utf-8'):
            rows,m=parser.parse(base.encode(codec))
            self.assertEqual(m['encoding'],codec)
            self.assertEqual([r.stamp[11:] for r in rows],['00:01:00','12:05:30'])
    def test_pc_group(self):
        rows,m=parser.parse(sample('group'))
        self.assertEqual((m['guess'],rows[0].speaker,rows[0].stamp),('group','하늘','2026-04-01 19:00:00'))
    def test_guess_and_override(self):
        v=pc('[A] [12:00] 오늘 뭐해\n손님님이 들어왔습니다.\n[B] [12:01] ㅎㅇ')
        r=pipeline.process(v,'test',dict(kind='private'))
        self.assertEqual((r['guess'],r['kind'],r['valid'],r['pairs']),('group','private',2,0))
    def test_boundaries(self):
        for sep in ['사진','사진 3장','동영상','이모티콘','음성 메시지','파일: abc.txt','삭제된 메시지입니다.','5,000원을 보냈어요.','보이스톡 부재중']:
            r=pipeline.process(pc('[A] [12:00] 야\n[A] [12:01] '+sep+'\n[B] [12:02] 왜'),'test',{})
            self.assertEqual((r['valid'],r['pairs']),(2,0),sep)
    def test_failure_barrier(self):
        v=pc('[A] [12:00] 야\n[B] [25:00] 헉\n[B] [12:02] 왜')
        r=pipeline.process(v,'t',{})
        self.assertEqual((r['error_count'],r['pairs']),(1,0))
    def test_verbatim(self):
        for s in ['사진 좀 보내줘','이모티콘 샀어','파일 받음','ㅋㅋㅋㅋ','ㅎㅇ ㅇㅇ','ㅜㅜㅠㅠ','ㄴㄴ','시발','👍 좋아','송금했어요?']:
            self.assertEqual(clean.sanitize(s,pipeline.defaults)[0],s)
        self.assertEqual(normalize('  ABC  ㅋㅋㅋㅋ!!! '),'abc ㅋㅋ')
    def test_privacy(self):
        s='연락 010-0000-0000 test@example.invalid 123-456-789012'
        self.assertEqual(clean.sanitize(s,pipeline.defaults)[0].count('[비공개]'),3)
        self.assertFalse(clean.sanitize(s,dict(pipeline.defaults,privacy='exclude'))[0])
        self.assertEqual(clean.sanitize('가😀 https://example.invalid',dict(pipeline.defaults,emoji=True,url=True))[0],'가')
        self.assertFalse(clean.sanitize('ㅅㅂ',dict(pipeline.defaults,swear=False))[0])
    def test_merge_and_sources(self):
        d=self.load()
        with db.connect() as c:
            row=c.execute('SELECT * FROM talksets ORDER BY id LIMIT 1').fetchone()
            self.assertEqual(row['qn'],'야 오늘 옵치 ㄱ')
            self.assertEqual([s['raw'] for s in talksets.sources(c,row['id'])],['야','오늘','옵치 ㄱ?','몇시에'])
        self.assertEqual(pipeline.process(sample('direct'),'t',{'merge':0})['turns'],23)
    def test_limits(self):
        v=pc('[A] [10:00] 흠\n[B] [14:01] 안녕\n[A] [14:13] 누구야\n[B] [14:14] 나')
        r=pipeline.process(v,'t',{})
        self.assertEqual((r['sessions'],r['pairs']),(2,1))
        self.assertEqual(pipeline.process(v,'t',dict(exclude=['B']))['pairs'],0)
        self.assertEqual(pipeline.process(v,'t',dict(include=['B'],minlen=2))['valid'],1)
        self.assertEqual(pipeline.process(v,'t',dict(start='2026-04-01'))['valid'],0)
    def test_cross_and_parallel(self):
        pairs=pipeline.process(sample('group'),'t',{})['preview']
        self.assertEqual([(p[2],p[3]) for p in pairs[:3]],[('하늘','여울'),('보리','두리'),('여울','하늘')])
        self.assertEqual([p[2] for p in pairs[-2:]],['여울','여울'])
        self.assertFalse(pipeline.process(pc('[A] [10:00] 시험 망했다\n[B] [10:00] 배고픈데'),'t',dict(kind='group'))['pairs'])
    def test_duplicate_and_frequency(self):
        v=pc('[A] [11:00] ㅎㅇ\n[B] [11:00] 안녕\n[A] [12:00] ㅎㅇ\n[B] [12:00] 안녕')
        d=pipeline.process(v,'t',{},True)['dataset']
        self.assertEqual(pipeline.process(v,'t',{},True,d)['duplicates'],4)
        out=pipeline.process(v+b'\n'+('[A] [13:00] ㅇㅇ\n[B] [13:00] ㅇㅋ').encode(),'t',{},True,d)
        self.assertEqual(out['pairs'],1)
        with db.connect() as c:
            self.assertEqual(c.execute('SELECT freq FROM talksets WHERE q=?',('ㅎㅇ',)).fetchone()[0],2)
            self.assertEqual(c.execute('SELECT count(*) FROM messages').fetchone()[0],6)
    def test_transaction(self):
        d=self.load()
        before=self.act(d,'list')
        with patch.object(index,'index',side_effect=RuntimeError('index error')):
            with self.assertRaises(RuntimeError):
                pipeline.process(sample('group'),'t',{},True,d)
        self.assertEqual(before,self.act(d,'list'))

class Retrieval(Storage):
    def test_exact_typos_initials(self):
        d=self.load()
        for q,a in [('야 오늘 옵치 ㄱ?','몇시에'),('오늘영화볼래','콜! 몇 시에 볼까?'),('오늘 영하 볼래?','콜! 몇 시에 볼까?'),('ㅇㄴ','ㅎㅇㅎㅇ')]:
            self.assertEqual(self.ask(d,q,top=1)['answers'][0]['text'],a)
    def test_person(self):
        d=self.load('group')
        for s in ('두리','하늘'):
            ans=self.ask(d,'내일 점심 먹을 사람?',mode='person',speaker=s)['answers']
            self.assertEqual([a['speaker'] for a in ans],[s])
        self.assertFalse(self.ask(d,'내일 점심 먹을 사람?',mode='person',speaker='없는사람')['answers'])
    def test_group_limit(self):
        d=self.load('group')
        out=self.ask(d,'내일 점심 먹을 사람?',mode='group',debug=True)
        self.assertEqual(len(set(a['speaker'] for a in out['answers'])),2)
        self.assertAlmostEqual(sum(r['prob'] for r in out['debug']['ranks']),1,places=4)
    def test_context(self):
        d=self.load()
        for history,expected in [([{'text':'겜 ㄱ?'},{'text':'무슨 겜','bot':True}],'지금 접속할게 ㅎㅎ'),
                                 ([{'text':'제일 좋아하는 게임 뭐야?','bot':True}],'나도 그거 좋아해')]:
            result=self.ask(d,'옵치',top=1,history=history,debug=True)
            self.assertEqual(result['answers'][0]['text'],expected)
            history[0]['time']=history[-1]['time']=0
            self.assertEqual(self.ask(d,'옵치',history=history,debug=True)['debug']['history'],[])
    def test_diversity_and_repeat(self):
        random.seed(123)
        d=self.load()
        q='점심 뭐 먹을까?'
        answers={self.ask(d,q)['answers'][0]['text'] for _ in range(30)}
        self.assertEqual(len(answers),2)
        for prev in answers:
            self.assertNotEqual(self.ask(d,q,repeat=1,history=[dict(text=prev,bot=True)])['answers'][0]['text'],prev)
    def test_fallback_and_not_learning(self):
        d=self.load()
        before=self.act(d,'list')
        for k,value in search.fallback.items():
            outcome=self.ask(d,'심해열수분출공',fallback=k)
            self.assertEqual((outcome['system'],outcome['answers']),(value,[]))
        self.assertEqual(before,self.act(d,'list'))
    def test_live_and_edit(self):
        d=self.load()
        t=self.teach(d,'봄소풍','김밥')
        self.assertEqual(self.ask(d,'봄소풍')['answers'][0]['text'],'김밥')
        self.teach(d,'애벌레','나비',id=t)
        self.assertFalse(self.ask(d,'봄소풍')['answers'])
        self.act(d,'toggle',id=t)
        self.assertFalse(self.ask(d,'애벌레')['answers'])
        self.act(d,'toggle',id=t)
        self.act(d,'rate',id=t,rating=-1)
        self.assertAlmostEqual(self.act(d,'review',query='애벌레')['rows'][0]['quality'],.80)
        self.act(d,'remove',id=t,confirm=True)
        self.assertFalse(self.ask(d,'애벌레')['answers'])
    def test_filter(self):
        d=self.load()
        self.teach(d,'통화번호','전화 010-0000-0000',privacy='keep')
        self.assertIn('[비공개]',self.ask(d,'통화번호')['answers'][0]['text'])
        self.assertFalse(self.ask(d,'통화번호',privacy='exclude')['answers'])
    def test_persistence_backup(self):
        d=self.load()
        db.init()
        f=io.BytesIO()
        with db.connect() as c:
            backup.export(c,d,f)
        with db.connect() as c:
            other=backup.restore(c,io.BytesIO(f.getvalue()),lambda *a:None)['dataset']
        self.assertNotEqual(other,d)
        self.act(d,'drop',confirm=True)
        self.act(other,'reindex')
        self.assertEqual(self.ask(other,'안녕')['answers'][0]['text'],'ㅎㅇㅎㅇ')
        with db.connect() as c:
            self.assertFalse(c.execute('PRAGMA foreign_key_check').fetchall())
        with self.assertRaises(ValueError),db.connect() as c:
            backup.restore(c,io.BytesIO(f.getvalue()[:-4]),lambda *a:None)
        self.assertEqual(len(self.act(other,'list')['rooms']),1)
    def test_distance(self):
        self.assertAlmostEqual(rerank.distance('kitten','sitting'),4/7)
        self.assertEqual(rerank.distance('가','나'),0)
    def test_big(self):
        data=pc('\n'.join('[%s] [12:00] 고유 문장 %d'%('AB'[i%2],i) for i in range(10000)))
        result=pipeline.process(data,'large',{},True)
        self.assertEqual(result['pairs'],9999)
        self.assertEqual(self.ask(result['dataset'],'고유 문장 313',top=1)['answers'][0]['text'],'고유 문장 314')

class Regression(Storage):
    def test_emoji_symbols_and_tone(self):
        v=pc('[하루] [11:00] 안녕하세요?\n[누리] [11:00] 🐱\n[하루] [11:01] ???')
        r=pipeline.process(v,'t',{},True)
        self.assertEqual(self.ask(r['dataset'],'안녕하세요?',top=1)['answers'][0]['text'],'🐱')
        self.assertEqual(pipeline.process(v,'t',dict(emoji=True))['pairs'],0)

    def test_weight_change(self):
        d=self.load()
        self.teach(d,'조용한 책방','한 권',ans='바람')
        t=self.teach(d,'조용한 책방','두 권',ans='바람')
        for _ in range(7):
            self.act(d,'rate',id=t,rating=-1)
        result=self.ask(d,'조용한 책방',top=1,weights={'quality':100},debug=True)
        self.assertEqual(result['answers'][0]['text'],'한 권')
        self.assertGreater(result['debug']['ranks'][0]['score'],result['debug']['ranks'][1]['score'])

    def test_update_dataset(self):
        d=self.act(0,'create',kind='group',name='신규')['dataset']
        self.act(d,'rename',name='모임')
        self.assertEqual(self.act(d,'list')['rooms'][0]['name'],'모임')
        self.assertFalse(self.ask(d,'메시지')['answers'])
        d2=self.load()
        self.assertFalse(self.ask(d,'안녕')['answers'])
        self.assertTrue(self.ask(d2,'안녕')['answers'])
        with self.assertRaises(KeyError):
            self.act(d,'drop')
        self.assertEqual(len(self.act(d,'list')['rooms']),2)

class MultiRoom(Storage):
    def setUp(self):
        super().setUp()
        self.a,self.b,self.private=[self.act(0,'create',kind='private',name=n)['dataset']
                                    for n in ('친구','게임','선택하지 않은 방')]

    def test_selected_only(self):
        self.teach(self.a,'딸기케이크','달콤해')
        self.teach(self.b,'종이접기','학 접자')
        self.teach(self.private,'종이접기','보이면 안 됨')
        for q,room in [('종이접기',self.b),('딸기케이크',self.a)]:
            out=self.ask(self.private,q,datasets=[self.a,self.b,self.b],debug=True)
            self.assertEqual(out['answers'][0]['dataset'],room)
            self.assertEqual(len(out['debug']['datasets']),2)
            self.assertNotIn(self.private,{r['dataset'] for r in out['debug']['ranks']})
        self.assertFalse(self.ask(self.b,'종이접기',datasets=[self.a])['answers'])
        for ids in ([],[self.a,False],[999999],None,'all'):
            with self.assertRaises(ValueError):
                self.ask(self.a,'딸기케이크',datasets=ids)

    def test_same_name_and_context(self):
        self.teach(self.a,'응','피자 주문할게',ans='이슬',context='피자 먹을까')
        self.teach(self.b,'응','게임 접속할게',ans='이슬',context='게임할래')
        self.teach(self.a,'응','다른 사람',ans='새벽')
        for history,want in [('게임할래',self.b),('피자 먹을까',self.a)]:
            out=self.ask(self.a,'응',datasets=[self.a,self.b],mode='person',speaker='이슬',top=1,
                         history=[dict(text=history,bot=True)],debug=True)
            self.assertEqual(out['answers'][0]['dataset'],want)
            self.assertEqual({r['ans'] for r in out['debug']['ranks']},{'이슬'})
            self.assertEqual({r['dataset'] for r in out['debug']['ranks']},{self.a,self.b})

    def test_global_sampling_and_dedup(self):
        for d in (self.a,self.b):
            self.teach(d,'반가워','안녕',ans='별')
        self.teach(self.b,'반가워','ㅎㅇ',ans='달')
        out=self.ask(self.a,'반가워',datasets=[self.a,self.b],mode='group',debug=True)
        self.assertEqual({r['text'] for r in out['answers']},{'안녕','ㅎㅇ'})
        self.assertEqual({r['dataset'] for r in out['answers']},{self.a,self.b})
        self.assertAlmostEqual(sum(r['prob'] for r in out['debug']['ranks']),1.,places=5)
        self.assertEqual(sum(r['prob']>0 for r in out['debug']['ranks']),2)

    def test_equal_score_top_k(self):
        for i in range(12):
            self.teach(self.a,'하이','반가워 '+str(i))
        self.teach(self.b,'하이','오랜만이야')
        r=self.ask(self.a,'하이',datasets=[self.a,self.b],debug=True,top=2)
        eligible=[v for v in r['debug']['ranks'] if v['prob']]
        self.assertEqual({v['dataset'] for v in eligible},{self.a,self.b})

    def test_room_filters(self):
        t=self.teach(self.a,'연락처는','목록')
        self.act(self.a,'toggle',id=t)
        self.teach(self.b,'연락처는','전화 010-0000-0000',privacy='keep')
        self.assertFalse(self.ask(self.a,'연락처는',datasets=[self.a,self.b],privacy='exclude')['answers'])
        r=self.ask(self.a,'연락처는',datasets=[self.a,self.b])
        self.assertEqual(r['answers'][0]['text'],'전화 [비공개]')
        self.assertEqual(r['answers'][0]['dataset_name'],'게임')
