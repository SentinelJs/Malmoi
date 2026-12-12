'use strict'
const $=id=>document.getElementById(id)
const icons={
 data:'M4 6a8 3 0 1 0 16 0a8 3 0 1 0-16 0 M4 6v12a8 3 0 0 0 16 0V6 M4 12a8 3 0 0 0 16 0',
 chat:'M20 11.5a8.5 8.5 0 0 1-12 8L3 21l1.5-5A8.5 8.5 0 1 1 20 11.5Z M8 12h.1m3.9 0h.1m3.9 0h.1',
 plus:'M12 5v14M5 12h14', file:'M6 3h8l5 5v13H5V3h1 M14 3v6h5M9 14h6m-6 3h4',
 upload:'M12 15V3m-5 5 5-5 5 5M4 14v6h16v-6', down:'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',
 arrow:'M5 12h14m-6-6 6 6-6 6', gear:'M4 7h7m4 0h5M4 17h3m4 0h9M11 7a2 2 0 1 0 4 0a2 2 0 1 0-4 0M7 17a2 2 0 1 0 4 0a2 2 0 1 0-4 0',
 lock:'M5 10h14v11H5zM8 10V7a4 4 0 1 1 8 0v3m-4 4v3',
 send:'m21 3-8 18-3-8-7-3zM10 13 21 3', close:'M6 6l12 12M6 18 18 6',
 search:'M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0Zm-2 5 6 6',reset:'M4 4v6h6M4 10a8 8 0 1 1 1 7',
 people:'M9 4a4 4 0 1 0 0 8 4 4 0 1 0 0-8M2 20a7 6 0 0 1 14 0M16 5a4 4 0 0 1 0 7m2 3q4 1 4 5',
 star:'m10 3 2.3 6.7L19 12l-6.7 2.3L10 21l-2.3-6.7L1 12l6.7-2.3zM20 1v6m-3-3h6',
 check:'M4 12l5 5L20 6', edit:'m4 16 12-12 4 4L8 20H4zM13 7l4 4',
 code:'M7 7l-5 5 5 5m10-10 5 5-5 5M14 4l-4 16'
}
function icon(k){return '<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="'+icons[k]+'"/></svg>'}
const esc=s=>String(s??'').replace(/[&<>"']/g,x=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[x]))
const fmt=x=>Number(x).toLocaleString('ko-KR'), pct=n=>Math.round(n*1000)/10+'%'
const typeName=t=>({auto:'자동 감지',private:'1:1 개인톡',group:'단체 채팅방'}[t])
const option=(key,v,selected)=>'<option value="'+esc(key)+'" '+(key==selected?'selected':'')+'>'+esc(v)+'</option>'
const selectOptions=(obj,value)=>Object.entries(obj).map(([k,v])=>option(k,v,value)).join('')
const personOptions=(list,sel)=>list.map(n=>option(n,n,sel)).join('')
const privacyOptions={mask:'개인정보 마스킹',exclude:'민감 문장 제외',keep:'원문 유지'}
let state,roomId=0,notice
try{roomId=Number(localStorage.roomId)||0}catch{}
const room=()=>state.rooms.find(r=>r.id==roomId)
const chatPage=location.pathname=='/chat'
$('header').innerHTML='<div class="wrap bar"><a href="/" class="brand"><img src="/logo.svg" alt="">말모이</a><nav><a href="/" class="'+(!chatPage?'on':'')+'">'+icon('data')+'데이터 전처리</a><a href="/chat" class="'+(chatPage?'on':'')+'">'+icon('chat')+'챗봇 대화</a></nav><span class="online"><i></i>로컬 실행 중</span></div>'
document.querySelectorAll('[data-icon]').forEach(e=>e.insertAdjacentHTML('afterbegin',icon(e.dataset.icon)))
document.body.insertAdjacentHTML('beforeend','<div id="notice" role="status" hidden></div><dialog id="dialog"><form id="dialogForm"></form></dialog>')
function toast(msg){
    $('notice').textContent=msg
    $('notice').hidden=false
    clearTimeout(notice)
    notice=setTimeout(()=>$('notice').hidden=true,4000)
}
window.addEventListener('unhandledrejection',e=>{toast(e.reason.message||String(e.reason))})
async function api(op,p={}){
    let res
    try{res=await fetch('/'+op,{method:'POST',headers:{'X-Malmoi':'1'},body:p instanceof Blob?p:JSON.stringify(p)})}
    catch{throw Error('서버 연결을 확인해 주세요. a-Shell에서 실행 중이어야 합니다.')}
    const data=await res.json()
    if(!res.ok)throw Error(data.error||'요청 실패')
    return data
}
async function refresh(id=roomId){
    state=await api('list')
    roomId=state.rooms.some(r=>r.id==id)?Number(id):state.rooms[0]?.id||0
    try{localStorage.roomId=roomId}catch{}
}
function modal(title,body,label,submit){
    $('dialogForm').innerHTML='<div class="row between"><h2>'+esc(title)+'</h2><button type="button" class="plain" id="close" aria-label="닫기">'+icon('close')+'</button></div>'+body+'<p id="issue" role="alert"></p>'+(label?'<button class="primary wide">'+esc(label)+'</button>':'')
    $('close').onclick=()=>$('dialog').close()
    $('dialogForm').onsubmit=async e=>{
        e.preventDefault()
        if(!submit)return
        const b=e.submitter
        if(b)b.disabled=true
        try{await submit(new FormData(e.target));$('dialog').close()}
        catch(err){$('issue').textContent=err.message}
        finally{if(b)b.disabled=false}
    }
    if(!$('dialog').open)$('dialog').showModal()
}
function editor(row={},after=()=>{},targets=[room()]){
    if(!room())return toast('먼저 데이터셋을 선택하세요.')
    const initial=targets.find(r=>row.ans && Object.hasOwn(r.people,row.ans))||targets[0]
    const people=Object.keys(initial.people),speaker=row.ans||people[0]||'말모이'
    const targetField=targets.length>1?'<label>저장할 데이터셋<select id="teachRoom" name="destination">'+
        targets.map(r=>option(r.id,r.name+' · #'+r.id,initial.id)).join('')+'</select></label>':''
    modal(row.id?'답변 관계 수정':'새 답변 가르치기',targetField+
        '<label>질문<textarea name="q" required maxlength="1000">'+esc(row.q)+'</textarea></label>'+
        '<label>답변<textarea name="a" required maxlength="1000">'+esc(row.a)+'</textarea></label>'+
        '<div class="fields"><label>질문자<input name="qs" required value="'+esc(row.qs||'사용자')+'"></label><label>응답자<input list="names" name="ans" required value="'+esc(speaker)+'"></label></div>'+
        '<datalist id="names">'+personOptions(people)+'</datalist><label>이전 문맥 · 한 줄에 한 발화<textarea name="context">'+esc(row.context?JSON.parse(row.context).join('\n'):'')+'</textarea></label>'+
        '<select name="privacy" aria-label="개인정보">'+selectOptions(privacyOptions,'mask')+'</select><p class="muted">등록한 답변은 바로 검색할 수 있어요. 기존 원본 기록은 유지됩니다.</p>',
        row.id?'수정 저장':'답변 등록',async form=>{
            const dataset=Number(form.get('destination')||initial.id)
            if(!targets.some(r=>r.id===dataset))throw Error('저장할 방을 확인하세요.')
            await api('teach',{...Object.fromEntries(form),id:row.id||0,dataset})
            await refresh()
            await after()
            toast('저장했습니다.')
        })
    if(targets.length>1)$('teachRoom').onchange=e=>{
        const target=targets.find(r=>r.id===Number(e.target.value))
        const names=Object.keys(target.people)
        $('names').innerHTML=personOptions(names)
        const input=$('dialogForm').elements.namedItem('ans')
        if(!row.ans&&!names.includes(input.value))input.value=names[0]||'말모이'
    }
}
async function source(id,dataset=roomId){
    const {rows}=await api('source',{dataset,id})
    modal('원본 메시지',rows.length?rows.map(x=>'<section class="item"><small>'+esc(x.filename)+' · '+x.line+'행 · '+esc(x.stamp)+'</small><h3>'+esc(x.role)+' · '+esc(x.speaker)+'</h3><div class="pre">'+esc(x.raw)+'</div></section>').join('')+'<small>최대 150개 메시지까지 표시합니다.</small>':'직접 등록한 답변입니다.')
}
function peopleBars(people){
    const sum=Object.values(people).reduce((a,b)=>a+b,0)
    return '<div class="people">'+Object.entries(people).map(([name,n])=>'<div><span>'+esc(name)+'</span><progress max="'+(sum||1)+'" value="'+n+'"></progress><small>'+fmt(n)+' · '+pct(n/(sum||1))+'</small></div>').join('')+'</div>'
}
