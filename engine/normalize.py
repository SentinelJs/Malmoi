import re
import unicodedata
from functools import lru_cache

CHO='ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ'
def normalize(s):
    s = unicodedata.normalize('NFC',s).casefold()
    plain = re.sub(r'[^\wㄱ-ㅎㅏ-ㅣ]+',' ',s).strip()
    s = plain or ''.join(s.split())  # Preserve standalone emoticons and punctuation.
    return re.sub(r'([^\d\s])\1{2,}',r'\1\1',s)

def initials(s):
    return ''.join(CHO[(ord(c)-44032)//588] if '가'<=c<='힣' else c for c in s if c!=' ')

# Lightweight, replaceable colloquial vocabulary. No response text.
TOPICS={
    '게임':r'게임|겜|옵치|오버워치|롤하|발로란트|한판|랭크|내전|경쟁전|듀오|배그|플레이',
    '전화기':r'휴대폰|핸드폰|폰|스마트폰|갤럭시|아이폰|기종|안드로이드',
    '식사':r'저녁|점심|아침|식사|밥|먹|메뉴|맛집|배고|피자|치킨|햄버거|라면|떡볶이',
    '시간':r'언제|몇\s*시|\d+\s*시|시간|약속|이따|나중|지금',
    '위치':r'어디|장소|위치|카페|역에서|도착|정문|집에',
    '참여':r'가능|할\s*사람|할래|갈래|갈\s*사람|ㄱㄱ|참가|불참|저요|저도|나도|할게|콜$',
    '인사':r'안녕|하이|ㅎㅇ|반가|잘가|잘자',
    '학업':r'과제|숙제|수업|시험|공부|교수|학교|강의',
    '날씨':r'날씨|비가|비와|우산|눈이|춥|더워|맑',
    '영화':r'영화|상영|극장|팝콘|예매|좌석',
    '이동':r'기차|지하철|열차|버스|택시|교통|막차',
    '운동':r'운동|헬스|러닝|달리기|축구|농구|풋살',
    '가격':r'얼마|가격|비싸|싸네|만원|비용',
}
patterns=[(k,re.compile(v)) for k,v in TOPICS.items()]

@lru_cache(2048)
def topics(s):
    return frozenset(k for k,p in patterns if p.search(s))

def grams(s,n=2):
    return {s[i:i+n] for i in range(len(s)-n+1)}

def dice(a,b):
    return 2*len(a&b)/(len(a)+len(b)) if a and b else 0.

def features(s):
    x=s.replace(' ','')[:320]
    return ({'w'+w for w in s[:480].split()} | {'c'+c for c in x} |
            {'b'+g for g in grams(x)} | {'i'+g for g in grams(initials(x))} |
            {'t'+t for t in topics(s[:480])} | {'h'+initials(x)})
