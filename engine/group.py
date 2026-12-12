"""Rank plausible parents in a bounded window; abstain on ambiguous threads."""
from math import exp
import re
from .turns import question,shift
from .normalize import topics,grams,dice

respond=re.compile(r'^(?:나|저|저도|나도|넵|네|ㅇㅇ|ㄴㄴ|응|아니|콜|좋아|가능|불가능|안돼|몰라|ㅇㅋ|오케이|그래|맞아|맞지|ㄱㄱ|[ㅋㅎㅠㅜ]+)(?:$| )')
invite=re.compile('할 ?사람|갈 ?사람|을 ?사람|볼 ?사람|할래|갈래|구함|같이|모집|ㄱ$')
offer=re.compile('가능|참여|나도|저도|저요|^나$|^저$|할게|갈게|불참|^콜$|^ㄱㄱ$')
when=re.compile(r'\d+\s*시|지금|이따|내일|오늘|나중')
def ancestors(t,n):
    chain=[]
    while t.parent and len(chain)<n:
        t=t.parent
        chain.append(t)
    return chain[::-1]

def score(a,b,d,mentions):
    x,y=a.norm,b.norm
    A,B=topics(x),topics(y)
    gap=b.gap(a)
    q=question(a.text)
    follow=a.parent is not None and a.parent.speaker==b.speaker
    matched=A&B
    s=.16+.15*exp(-gap/150)+.13/d
    s+=.23*dice(grams(x.replace(' ','')),grams(y.replace(' ','')))+.14*dice(set(x.split()),set(y.split()))
    s+=.28*bool(matched)+.09*q+.10*follow
    if shift(x,y):
        s-=.31
    if mentions:
        s+=.46 if a.speaker in mentions else -.58
    if re.search(r'@'+re.escape(b.speaker)+r'(?:\s|$|[?!])',a.text):
        s+=.24
    if offer.search(x) and offer.search(y) and not q and not mentions:
        s-=.41
    if invite.search(x) and offer.search(y):
        s+=.41
    elif q and respond.search(y):
        s+=.18
    if '시간' in A and q and when.search(y):
        s+=.20
    if '참여' in A and '시간' in B and follow:
        s+=.23
    if question(b.text) and not q and (matched or re.match('왜|얼마|어디|언제|뭐|무슨',y)):
        s+=.13
    if a.parent and topics(a.parent.norm)&B:
        s+=.11
    if d==1 and not matched and not q and not follow and not mentions and not respond.search(y):
        s-=.06
    return min(.995,s)

def links(session,cfg,progress=lambda i:None):
    for i,b in enumerate(session):
        if i and i%200==0:
            progress(i)
        window=session[max(0,i-cfg['window']):i]
        mentions={a.speaker for a in window if '@'+a.speaker in b.text or b.text.startswith(a.speaker+' ')}
        ranks=[]
        for d,a in enumerate(reversed(window),1):
            if b.gap(a)>cfg['delay']:
                break
            if a.speaker!=b.speaker:
                ranks.append((score(a,b,d,mentions),-d,a))
        if not ranks:
            continue
        ranks.sort(reverse=True)
        best,_,parent=ranks[0]
        if best<cfg['threshold']:
            continue
        if len(ranks)>1 and best<.80 and best-ranks[1][0]<.045:
            continue
        b.parent=parent
        yield parent,b,best,ancestors(parent,cfg['context'])
