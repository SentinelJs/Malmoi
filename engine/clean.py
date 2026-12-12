import re
from .parser import service

media = re.compile(r'(?:사진|동영상|비디오|음성 ?메시지|음성녹음|이모티콘|움직이는 이모티콘|스티커|연락처|지도|GIF|사진/동영상)(?:\s*(?:\(?\d+\s*(?:장|개)\)?|을 보냈습니다\.?))?|(?:파일|사진|동영상|연락처|지도|음성메시지)\s*[:：]\s*.+|(?:보이스톡|페이스톡)(?: 해요| 부재중| 종료| 취소| 응답없음| \d+:\d+.*)?|(?:<|\[)(?:사진|이모티콘|동영상|파일|미디어 제외)(?:>|\])')
payment = re.compile(r'(?:\[?카카오페이\]?\s*)?(?:(?:[\d,]+원을? )?(?:송금했어요|송금했습니다|보냈습니다|보냈어요|받았어요|받았습니다|결제했습니다|결제했어요|송금이 취소되었습니다)|송금봉투가 도착했어요|선물과 메시지를 보냈습니다)[.!]?(?:\n(?:송금|받기|카카오페이|받은 금액|보낸 금액|최대|내역).*)?',re.S)
url = re.compile(r'(?:https?://|www\.)\S+',re.I)
emoji = re.compile('[\U0001F000-\U0001FAFF\u2600-\u27bf\ufe0f\u200d\u20e3]')
bad = re.compile(r'시발|씨발|ㅅㅂ|존나|좆|병신|ㅂㅅ|개새끼|fuck|shit',re.I)
private = re.compile(r'[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}|(?<!\d)(?:\+82[- ]?)?0?1[016789][- .]?\d{3,4}[- .]?\d{4}(?!\d)|(?<!\d)(?:0\d{1,2}[- ]\d{3,4}[- ]\d{4}|\d{6}[- ][1-8]\d{6}|\d{2,6}(?:[- ]\d{2,8}){2,4}|\d{10,16})(?!\d)')

def is_service(s):
    return media.fullmatch(s) or service.fullmatch(s) or (
        re.search(r'원|송금|결제|선물|카카오페이',s) and payment.fullmatch(s))

def sanitize(text, cfg):
    s = text.strip()
    if is_service(s):
        return '', '첨부·시스템'
    if cfg['url']:
        s = url.sub('',s)
    if cfg['emoji']:
        s = emoji.sub('',s)
    if cfg['privacy']=='exclude' and private.search(s):
        return '', '개인정보'
    if cfg['privacy']=='mask':
        s = private.sub('[비공개]',s)
    if not cfg['swear'] and bad.search(s):
        return '', '비속어'
    s = s.strip()
    if not s or s=='[비공개]' or not cfg['minlen']<=len(s)<=cfg['maxlen']:
        return '', '길이·빈 문장'
    return s, ''

def clean(row,cfg):
    if row.reason:
        return
    if row.speaker in cfg['exclude'] or (cfg['include'] and row.speaker not in cfg['include']):
        row.reason='참여자 제외'
    elif (cfg['start'] and row.stamp[:10]<cfg['start']) or (cfg['end'] and row.stamp[:10]>cfg['end']):
        row.reason='기간 제외'
    else:
        row.text,row.reason = sanitize(row.raw,cfg)
