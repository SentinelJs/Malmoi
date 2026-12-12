"""Korean KakaoTalk exports. Preserve line order and mark ambiguous boundaries."""
import re
from datetime import datetime
from dataclasses import dataclass

@dataclass(slots=True)
class Message:
    stamp: str
    speaker: str
    raw: str
    line: int
    reason: str = ''
    text: str = ''
    norm: str = ''
    mid: int = 0
    key: str = ''

DATE = r'(?P<y>\d{4})\s*[년./-]\s*(?P<m>\d{1,2})\s*[월./-]\s*(?P<d>\d{1,2})[일.]?(?:\s*(?:[월화수목금토일]요일|\([월화수목금토일]\)))?'
TIME = r'(?P<amp>오전|오후|AM|PM)?\s*(?P<h>\d{1,2}):(?P<i>\d\d)(?::(?P<s>\d\d))?'
divider = re.compile(r'[-= ]*'+DATE+r'[-= ]*')
pc = re.compile(r'^\[(.+?)\]\s*\['+TIME+r'\] ?(.*)$')
mobile = re.compile(r'^'+DATE+r'[, ]+'+TIME+r'\s*[,，]\s*(.*)$')
service = re.compile(r'(?:.+?님(?:이|께서|을|과|의)?\s*(?:.+?님을\s*)?(?:들어왔습니다|입장했습니다|나갔습니다|퇴장했습니다|초대했습니다|초대하였습니다|내보냈습니다|강퇴했습니다|참여했습니다|채팅방을 나갔습니다|채팅방에 들어왔습니다|관리자가 되었습니다|프로필을 변경했습니다|채팅방 이름을 .+?변경했습니다)|(?:삭제된 메시지입니다|메시지가 삭제되었습니다|운영정책에 의해 가려진 메시지입니다))[.!]?')
suspect = re.compile(r'^(?:\d{4}[년./-].{1,30}\d+:\d+|\[.+?\]\s*\[(?:오전|오후)?\s*\d+:|-{3,}\s*\d{4})')

def decode(data):
    for codec in (['utf-16'] if data[:2] in (b'\xff\xfe',b'\xfe\xff') else
                  ['utf-8-sig' if data.startswith(b'\xef\xbb\xbf') else 'utf-8','cp949']):
        try:
            decoded = data.decode(codec)
            if '\0' not in decoded:
                return decoded, codec
        except (UnicodeError, LookupError):
            pass
    raise ValueError('인코딩을 확인해 주세요. UTF-8 또는 CP949 형식의 TXT가 필요합니다.')

def day(match):
    return tuple(int(match[k]) for k in ('y','m','d'))

def parse(data, filename='대화.txt', tick=lambda *args:None):
    raw, codec = decode(data)
    title = filename.rsplit('.',1)[0]
    date = None
    rows, errors, pending = [], [], []
    active = None
    group = False
    def flush():
        nonlocal active
        if active:
            active.raw = '\n'.join(pending).rstrip('\n')
            active = None
        pending.clear()
    for n,line in enumerate(raw.splitlines(),1):
        if n%1000 == 0:
            tick(n)
        line = line.lstrip('\ufeff')
        t = line.strip()
        sep, p, m = divider.fullmatch(t), pc.match(line), mobile.match(line)
        try:
            if sep:
                flush()
                date = day(sep)
                datetime(*date)
                continue
            if n<=8 and not rows and not (p or m or sep):
                head = re.fullmatch(r'(.+?)(?:님과의 카카오톡 대화| 님과 카카오톡 대화| 님과의 대화| 카카오톡 대화| 님과의 카카오톡 대화내용)', t)
                if head:
                    title = head[1].strip()
                    continue
                if t.startswith(('저장한 날짜','저장 일시','대화 저장','Talk_','KakaoTalk_','대화 내보내기')):
                    continue
            if p or m:
                flush()
                a = p or m
                if m:
                    date = day(m)
                if not date:
                    raise ValueError('날짜 구분선 없음')
                h = int(a['h'])
                if a['amp']:
                    if not 1<=h<=12:
                        raise ValueError('잘못된 시각')
                    h = h%12 + 12*(a['amp'] in ('오후','PM'))
                stamp = datetime(*date,h,int(a['i']),int(a['s'] or 0)).isoformat(' ')
                if p:
                    speaker,body = p[1],p.groups()[-1]
                else:
                    tail = m.groups()[-1]
                    parts = re.split(r'\s+[:：] ?|[:：]\s+',tail,1)
                    if len(parts)<2:
                        if service.fullmatch(tail.strip()) or tail.strip().startswith(('채팅방 관리자가','오픈채팅봇이','채팅방 이름을')):
                            group |= '님' in tail
                            rows.append(Message(stamp,'',tail,n,'시스템'))
                            continue
                        raise ValueError('발신자 구분 실패')
                    speaker,body = parts
                if not speaker.strip():
                    raise ValueError('발신자 없음')
                active = Message(stamp,speaker.strip(),'',n)
                pending.append(body)
                rows.append(active)
            elif service.fullmatch(t) or re.fullmatch(r'\[(?:알림|시스템)\].*',t):
                flush()
                group |= '님' in t
                rows.append(Message(rows[-1].stamp if rows else '', '',line,n,'시스템'))
            elif suspect.match(t):
                raise ValueError('지원하지 않는 날짜 또는 시각')
            elif active:
                pending.append(line)
            elif t:
                raise ValueError('형식 미인식')
        except ValueError as exc:
            flush()
            errors.append([n,str(exc),t[:180]])
            if rows:
                rows.append(Message(rows[-1].stamp,'',line,n,'파싱 오류'))
    flush()
    speakers = {x.speaker for x in rows if x.speaker}
    group |= bool(re.search('단톡|단체|오픈채팅|그룹|모임|외 ?[1-9]|,.*,',title)) or len(speakers)>2
    return rows, dict(title=title, encoding=codec, guess='group' if group else 'private',
                      errors=errors[:100], error_count=len(errors))
