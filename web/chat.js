'use strict'
const ranges={temperature:['다양성 · Temperature',.001,1,.001],top:['후보 수 · Top-K',1,30,1],minimum:['최소 적합도',0,1,.01],repeat:['반복 방지',0,1,.01],influence:['문맥 반영',0,1,.01],exact:['정확 일치 우선',0,1,.01]}
const metrics={edit:'편집 유사도',ngram:'N-gram',tfidf:'TF-IDF',initial:'초성',words:'단어',semantic:'주제',confidence:'관계 신뢰도',quality:'품질',frequency:'빈도',person:'참여자'}
let historyLog=[],last=null,working=false,epoch=0
let selectedIds=[]
const selectedRooms=()=>state.rooms.filter(r=>selectedIds.includes(r.id))
const scopeSize=rooms=>rooms.reduce((n,r)=>n+r.active,0)
function titleFor(r){
    return state.rooms.some(x=>x.id!==r.id&&x.name===r.name)?r.name+' · #'+r.id:r.name
}
function initialRooms(){
    let saved=[]
    try{saved=JSON.parse(localStorage.chatRoomIds||'[]')}catch{}
    const available=Array.isArray(saved)?state.rooms.filter(r=>saved.includes(r.id)).map(r=>r.id):[]
    const direct=Number(new URLSearchParams(location.search).get('room'))
    if(direct&&state.rooms.some(r=>r.id===direct)){
        // The data page's start button opens its selected room; navigation restores the last group.
        try{window.history.replaceState(null,'','/chat')}catch{}
        return available.includes(direct)?available:[direct]
    }
    return available.length?available:roomId?[roomId]:[]
}
function rememberRooms(){
    try{localStorage.chatRoomIds=JSON.stringify(selectedIds)}catch{}
}
function applySelection(ids){
    const next=state.rooms.filter(r=>ids.includes(r.id)).map(r=>r.id)
    if(!next.length)throw Error('데이터셋을 하나 이상 선택하세요.')
    if(next.length===selectedIds.length&&next.every(id=>selectedIds.includes(id)))return
    selectedIds=next
    rememberRooms()
    update()
    reset()
}
function chooseRooms(){
    if(!state.rooms.length)return
    modal('데이터셋 선택',
        '<p>체크한 방의 질문과 답변을 함께 검색해요. 선택을 바꾸면 현재 대화가 초기화됩니다.</p>'+
        '<input type="search" id="roomQuery" placeholder="채팅방 이름 검색" aria-label="채팅방 이름 검색">'+
        '<div class="row between"><b id="scopeCount"></b><div class="row"><button type="button" class="link" id="allRooms">전체 선택</button><button type="button" class="link" id="noRooms">전체 해제</button></div></div>'+
        '<div id="roomOptions">'+state.rooms.map(r=>'<label class="roomPick"><input type="checkbox" name="rooms" value="'+r.id+'" '+(selectedIds.includes(r.id)?'checked':'')+'><span class="grow">'+esc(titleFor(r))+'<small>'+typeName(r.kind)+' · '+Object.keys(r.people).length+'명</small></span><span class="badge">'+fmt(r.active)+'쌍</span></label>').join('')+'</div><small id="roomEmpty" hidden>검색 결과가 없어요.</small>',
        '선택 적용',form=>applySelection(form.getAll('rooms').map(Number)))
    const boxes=[...$('roomOptions').querySelectorAll('input')]
    function summarize(){
        const picked=state.rooms.filter((r,i)=>boxes[i].checked)
        $('scopeCount').textContent=picked.length+'개 · '+fmt(scopeSize(picked))+'쌍'
        $('dialogForm').querySelector('.primary').disabled=!picked.length
    }
    $('roomOptions').onchange=summarize
    $('allRooms').onclick=()=>{boxes.forEach(b=>b.checked=true);summarize()}
    $('noRooms').onclick=()=>{boxes.forEach(b=>b.checked=false);summarize()}
    $('roomQuery').oninput=e=>{
        const key=e.target.value.trim().toLowerCase()
        boxes.forEach((b,i)=>b.parentElement.hidden=!titleFor(state.rooms[i]).toLowerCase().includes(key))
        $('roomEmpty').hidden=boxes.some(b=>!b.parentElement.hidden)
    }
    summarize()
}
$('dataset').onclick=$('pickRooms').onclick=chooseRooms
function slider(k,v,[name,min,max,step]){
    return '<label><span class="row between">'+name+'<output for="'+k+'">'+v+'</output></span><input id="'+k+'" type="range" min="'+min+'" max="'+max+'" step="'+step+'" value="'+v+'"></label>'
}
function setupWeights(){
    $('weights').innerHTML=Object.entries(metrics).map(([k,n])=>slider('weight-'+k,state.weights[k],[n,0,100,1])).join('')
}
function setup(){
    selectedIds=initialRooms()
    rememberRooms()
    $('privacy').innerHTML=selectOptions(privacyOptions,'mask')
    $('options').innerHTML=Object.entries(ranges).map(([k,v])=>slider(k,state.search[k],v)).join('')
    setupWeights()
    document.querySelector('.controls').oninput=e=>{
        if(e.target.type=='range')e.target.closest('label').querySelector('output').value=e.target.value
    }
    update()
    reset()
}
function update(){
    const rooms=selectedRooms(), n=rooms.length
    selectedIds=rooms.map(r=>r.id)
    const total=scopeSize(rooms)
    const name=n>1?n+'개 데이터셋 통합':n?titleFor(rooms[0]):'데이터셋 없음'
    $('selectionName').textContent=name
    $('selectionInfo').textContent=n>1?titleFor(rooms[0])+' 외 '+(n-1)+'개 · '+fmt(total)+'쌍':n?'활성 답변 '+fmt(total)+'쌍':'먼저 대화를 가져오세요.'
    $('dataset').disabled=$('pickRooms').disabled=!state.rooms.length
    const people=[...new Set(rooms.flatMap(r=>Object.keys(r.people)))]
    $('speaker').innerHTML=personOptions(people,$('speaker').value)
    $('person').hidden=$('mode').value!=='person'
    const found=rooms.filter(r=>Object.hasOwn(r.people,$('speaker').value))
    $('speakerRooms').hidden=$('person').hidden||n<2
    $('speakerRooms').textContent=found.length+'개 방 · '+found.map(titleFor).join(', ')+(found.length>1?' · 같은 이름의 답변을 함께 사용합니다.':'')
    $('desc').textContent={all:'선택한 모든 방에서 가장 어울리는 답변을 찾아요.',person:'지정한 이름의 답변만 쓰는 AI 모방입니다. 동명이인이 있으면 사용할 방만 선택하세요.',group:'AI 모방 모드입니다. 입력 한 번에 서로 다른 참여자가 최대 두 명까지 답합니다.'}[$('mode').value]
    $('chatname').textContent=n?name:'말모이'
    $('status').textContent=($('mode').value==='all'?'로컬 검색':'AI 모방 · 실제 인물 아님')+' · '+fmt(total)+'쌍'
    $('teach').disabled=!n
    $('input').disabled=!n||(!$('person').hidden&&!people.length)
    $('send').disabled=working||$('input').disabled
}
function reset(){
    epoch++;historyLog=[];last=null
    $('input').value=''
    $('rerun').disabled=true
    $('debugResult').innerHTML=''
    $('messages').innerHTML='<div class="welcome"><img src="/logo.svg" alt="">'+(selectedIds.length?'<h2>어떤 이야기를 해 볼까요?</h2><p>'+(scopeSize(selectedRooms())?'선택한 대화에서 나눈 말로 시작해 보세요.':'먼저 답변을 가르치거나 TXT 파일을 추가하세요.')+'</p>':'<h2>대화 자료가 필요해요</h2><a href="/" class="btn primary">데이터 가져오기</a>')+'</div>'
}
function renderDebug(d,preview=false){
    $('debugResult').innerHTML='<h3>'+(preview?'다시 평가한 결과':'검색 결과')+'</h3><small>'+d.ms+' ms · 후보 '+d.count+'개 · 상위 30개와 추첨 대상 표시</small><p class="pre">'+esc(d.input)+' → '+esc(d.norm)+'</p><small>이전 문맥 · 최신순</small><div class="pre">'+esc(d.history.map(([s,w])=>s+' ('+w.toFixed(2)+')').join('\n')||'없음')+'</div>'+
        '<div class="breakdown">'+(d.datasets||[]).map(x=>'<small>'+esc(x.name)+' · #'+x.id+' · 후보 '+fmt(x.count)+'개</small>').join('')+'</div>'+
        d.ranks.map((r,i)=>'<details '+(r.selected?'open':'')+'><summary>'+(i+1)+'. '+esc(r.q.slice(0,50))+' · '+r.score.toFixed(3)+'</summary><small>'+esc(r.dataset_name)+' · #'+r.dataset+'</small><p class="pre">'+esc(r.qs)+' · '+esc(r.q)+'\n↳ '+esc(r.ans)+' · '+esc(r.a)+'</p><span class="badge">'+(r.selected?'선택 · ':'')+esc(r.reason)+'</span>'+
        '<p>1차 확률 '+pct(r.prob)+(r.second_prob?' · 2차 조건부 '+pct(r.second_prob):'')+'</p>'+
        Object.entries(r.metrics).map(([k,v])=>'<div class="row between"><small>'+metrics[k]+'</small><b>'+v.toFixed(3)+'</b></div>').join('')+
        '<p>문맥 '+r.ctx+' · 반복 감점 '+r.penalty+'</p><small>'+esc(r.file?r.file.filename+' '+r.file.line+'행':r.origin)+' · #'+r.id+'</small><button class="small" data-src="'+r.id+'" data-room="'+r.dataset+'">출처 확인</button></details>').join('')
}
$('debugResult').onclick=e=>{const b=e.target.closest('[data-src]');if(b)source(+b.dataset.src,+b.dataset.room)}
function bubble(kind,name,text,id,dataset,origin){
    const log=$('messages')
    log.querySelector('.welcome')?.remove()
    const div=document.createElement('div')
    div.className='message '+kind
    const controls=id?'<div class="feedback" data-id="'+id+'" data-room="'+dataset+'">'+(origin?'<small>'+esc(origin)+'</small>':'')+'<button data-rating="1">좋음</button><button data-rating="-1">아쉬움</button></div>':''
    div.innerHTML=(kind==='bot'?'<small>'+esc(name)+'</small>':'')+'<div class="bubble pre">'+esc(text)+'</div>'+controls
    log.append(div);log.scrollTop=log.scrollHeight
}
$('messages').onclick=async e=>{
    const b=e.target.closest('[data-rating]')
    if(!b)return
    const bar=b.parentElement
    await api('rate',{dataset:+bar.dataset.room,id:+bar.dataset.id,rating:+b.dataset.rating})
    const origin=bar.querySelector('small')?.textContent
    bar.textContent=(origin?origin+' · ':'')+'평가 반영됨'
}
async function send(preview=false){
    if(working||!selectedIds.length||$('input').disabled)return
    const text=preview?last?.text:$('input').value.trim()
    if(!text)return
    const ref=epoch
    working=true
    $('send').disabled=true
    const history=preview?last.history:historyLog.slice(-8)
    const cfg={text,history,datasets:[...selectedIds],debug:$('debug').checked,swear:$('swear').checked,weights:{}}
    for(const k of Object.keys(ranges))cfg[k]=+$(k).value
    for(const k of Object.keys(metrics)){
        const raw=$('weight-'+k)?.value
        cfg.weights[k]=raw!=='' && Number.isFinite(Number(raw)) ? Number(raw) : state.weights[k]
    }
    for(const k of ['mode','speaker','fallback','privacy'])cfg[k]=$(k).value
    if(!preview){
        bubble('user','',text)
        $('input').value=''
        $('input').style.height=''
        $('input').focus()
    }
    try{
        const res=await api('chat',cfg)
        if(epoch!==ref)return
        if(res.debug)renderDebug(res.debug,preview)
        if(preview)return
        last={text,history}
        $('rerun').disabled=false
        historyLog.push({text,bot:false,time:Date.now()/1000})
        for(const a of res.answers){
            bubble('bot',cfg.mode==='all'?'말모이':a.speaker+' · AI 모방',a.text,a.id,a.dataset,selectedIds.length>1?titleFor(state.rooms.find(r=>r.id===a.dataset)||{id:a.dataset,name:a.dataset_name}):'')
            historyLog.push({text:a.text,bot:true,time:Date.now()/1000})
        }
        historyLog=historyLog.slice(-8)
        if(res.system)bubble('system','','시스템 · '+res.system)
    }catch(e){
        if(ref===epoch&&!preview){bubble('system','','오류 · '+e.message);$('input').value=text}
        throw e
    }finally{working=false;$('send').disabled=$('input').disabled}
}
$('send').onclick=()=>send()
$('input').oninput=e=>{e.target.style.height='auto';e.target.style.height=Math.min(144,e.target.scrollHeight)+'px'}
$('input').onkeydown=e=>{
    if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing&&e.keyCode!==229){e.preventDefault();send()}
}
$('mode').onchange=$('speaker').onchange=()=>{update();reset()}

$('debug').onchange=()=>{$('trace').hidden=!$('debug').checked}
$('defaultWeights').onclick=setupWeights
$('rerun').onclick=()=>send(true)
$('clear').onclick=()=>{if(!historyLog.length||confirm('현재 대화를 비울까요? 저장한 자료는 유지됩니다.'))reset()}
$('teach').onclick=()=>editor({q:last?.text||'',ans:$('mode').value==='person'?$('speaker').value:''},update,selectedRooms())
refresh().then(setup)
