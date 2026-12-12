import re
from dataclasses import dataclass
from datetime import datetime
from .normalize import topics,normalize

@dataclass(slots=True)
class Turn:
    rows:list
    start:datetime
    end:datetime
    speaker:str
    text:str
    norm:str
    barrier:bool
    sid:int=0
    tid:int=0
    parent:object=None

    def gap(self,prev):
        return (self.start-prev.end).total_seconds()

def question(text):
    return bool(re.search(r'[?？]|(?:언제|어디|뭐|무슨|몇\s*시|왜|어떻게|누구|얼마)|(?:할래|갈래|할 사람|하냐|있어|할까|했니|인가|맞지|해줄래|가능해|ㄱ)$',text))

def shift(a,b):
    x,y=(topics(s)-{'시간','참여','위치','가격'} for s in (a,b))
    return (bool(x and y and not x&y) or
            bool(re.match(r'^(?:근데 말이야|그건 그렇고|다른 얘기|아 맞다|아맞다|참 그리고)',b)))

def merge(rows,cfg):
    turns=[]
    barrier=True
    for r in rows:
        if r.reason:
            barrier=True
            continue
        ts=datetime.fromisoformat(r.stamp)
        if turns and not barrier and cfg['merge']>0:
            p=turns[-1]
            gap=(ts-p.end).total_seconds()
            if (r.speaker==p.speaker and 0<=gap<=cfg['merge'] and gap<cfg['session']
                and len(p.rows)<10 and len(p.text)+len(r.text)<1200
                and not shift(p.norm,r.norm) and not (question(p.text) and
                    (question(r.text) or gap>10 or len(r.text)>14))):
                p.end=ts
                p.rows.append(r)
                p.text+='\n'+r.text
                p.norm=normalize(p.text)
                continue
        turns.append(Turn([r],ts,ts,r.speaker,r.text,r.norm,barrier))
        barrier=False
    return turns
