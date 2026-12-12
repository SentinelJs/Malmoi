'use strict'
const limits={
 merge:['연속 발화 병합 (초)',0,3600],session:['세션 분리 (초)',1,86400],window:['탐색 발화 수',1,60],delay:['최대 응답 간격 (초)',1,86400],
 threshold:['최소 관계 신뢰도',0,1,.01],context:['저장할 이전 발화 수',0,10],minlen:['최소 문자 수',1,5000],maxlen:['최대 문자 수',1,5000]
}
let queue=[],current=0,busy=false,offset=0,version=0,reviewId=0
function settings(){
    const cfg=state.config
    $('settings').innerHTML=['start','end'].map((k,i)=>'<label>분석 '+(i?'종료일':'시작일')+'<input type="date" id="'+k+'"></label>').join('')+
    Object.entries(limits).map(([k,[title,min,max,step]])=>'<label>'+title+'<input id="'+k+'" type="number" min="'+min+'" max="'+max+'" step="'+(step||1)+'" value="'+cfg[k]+'"></label>').join('')+
    '<label>개인정보 처리<select id="privacy">'+selectOptions(privacyOptions,'mask')+'</select></label>'+
    Object.entries({url:'URL 제거',emoji:'이모지 제거',swear:'비속어 허용'}).map(([k,v])=>'<label class="check"><input type="checkbox" id="'+k+'" '+(cfg[k]?'checked':'')+'>'+v+'</label>').join('')
}
function options(){
    const p={dataset:+$('target').value,name:$('name').value,include:[],exclude:[]}
    for(const k in state.config){
        if(!$(k))continue
        p[k]=limits[k]?Number($(k).value):$(k).type=='checkbox'?$(k).checked:$(k).value
    }
    document.querySelectorAll('#participants select').forEach(s=>{if(s.value)p[s.value].push(s.dataset.name)})
    return p
}
function showRooms(){
    $('count').textContent=state.rooms.length
    const target=$('target').value
    $('target').innerHTML=option(0,'새 데이터셋으로 저장',target)+state.rooms.map(r=>option(r.id,r.name+'에 추가',target)).join('')
    targetChange()
    const r=room()
    $('rooms').innerHTML=state.rooms.map(x=>'<button class="room '+(x.id==roomId?'selected':'')+'" data-id="'+x.id+'"><span class="avatar">'+icon(x.kind=='group'?'people':'chat')+'</span><span class="grow">'+esc(x.name)+'<small>'+typeName(x.kind)+' · '+Object.keys(x.people).length+'명 · '+fmt(x.active)+'쌍</small></span>'+(x.id==roomId?icon('check'):'')+'</button>').join('')||
    '<div class="empty"><span class="avatar">'+icon('data')+'</span><h3>아직 저장된 대화가 없어요</h3><p>TXT를 가져오거나 예제로 시작해 보세요.</p></div>'
    $('manage').innerHTML=r?'<section class="summary"><div class="row between"><h3>'+esc(r.name)+'</h3><button class="link" id="rename">이름 변경</button></div><div class="stats">'+stat('전체 메시지',fmt(r.total))+stat('유효 텍스트',fmt(r.valid))+stat('활성 답변',fmt(r.active))+stat('세션',fmt(r.sessions))+'</div><small>'+esc(r.first?.slice(0,10)||'')+(r.first?' ~ ':'')+esc(r.last?.slice(0,10)||'')+'</small>'+peopleBars(r.people)+
     '<div class="row wraprow"><button id="append">TXT 추가</button><button id="reindex">인덱스 재구축</button><button id="export">방 백업</button><button class="danger" id="delete">삭제</button></div></section>':''
    $('teach').disabled=!r
    $('toChat').hidden=!r
    if(r)$('toChat').href='/chat?room='+r.id
    $('review').hidden=!r
    if(!r)return
    $('rename').onclick=()=>newRoom(r)
    $('delete').onclick=async()=>{
        if(!confirm(r.name+'의 원문, 응답, 평가를 모두 삭제할까요? 되돌릴 수 없습니다.'))return
        await api('drop',{dataset:r.id,confirm:true});await reload(0)
    }
    $('reindex').onclick=async()=>{
        toast('검색 인덱스를 만드는 중입니다.')
        await api('reindex',{dataset:r.id});toast('재구축 완료')
    }
    $('append').onclick=()=>{$('target').value=r.id;targetChange();$('files').click()}
    $('export').onclick=()=>download('/backup?id='+r.id)
}
function targetChange(){
    const r=state.rooms.find(x=>x.id==$('target').value)
    $('kind').disabled=!!r||busy
    if(r)$('kind').value=r.kind
    else if($('kind').dataset.locked=='1')$('kind').value='auto'
    $('kind').dataset.locked=r?'1':'0'
    $('roomTitle').hidden=!!r||queue.length!==1
    document.querySelectorAll('#queue select').forEach(s=>s.disabled=!!r||busy)
}
function markChanged(){
    if(queue.length&&!busy){
        $('progress').hidden=false
        $('progress').textContent='설정이 변경되었습니다. 다시 분석하면 미리보기가 갱신됩니다. 저장 시 현재 설정이 적용됩니다.'
    }
}
$('target').onchange=()=>{targetChange();markChanged()}
$('advanced').onchange=$('kind').onchange=markChanged
function download(path){
    if(confirm('백업에는 마스킹 전 원문과 참여자 이름이 포함됩니다. 개인 기기에 저장할까요?'))location.href=path
}
function newRoom(r){
    modal(r?'이름 변경':'빈 데이터셋 만들기','<label>데이터셋 이름<input required name="name" maxlength="120" value="'+esc(r?.name)+'"></label>'+(r?'':'<label>채팅방 유형<select name="kind">'+selectOptions({private:'1:1 개인톡',group:'단체 채팅방'})+'</select></label>'),'저장',async f=>{
        const out=await api(r?'rename':'create',{dataset:roomId,...Object.fromEntries(f)})
        await reload(out.dataset||roomId)
    })
}
$('create').onclick=()=>newRoom()
$('sqlite').onclick=()=>download('/sqlite')
$('rooms').onclick=e=>{const b=e.target.closest('[data-id]');if(b)reload(+b.dataset.id)}
async function reload(id){
    await refresh(id)
    showRooms()
    offset=0
    await review()
}
function stat(k,v){return '<div><small>'+k+'</small><strong>'+v+'</strong></div>'}
function renderQueue(){
    const override=(x,i)=>queue.length>1?'<select aria-label="파일별 유형" data-kind="'+i+'">'+selectOptions({'':'공통 설정',auto:'자동 감지',private:'개인톡',group:'단체방'},x.kind)+'</select>':''
    $('queue').innerHTML=queue.map((x,i)=>'<div class="row queued '+(current===i?'selected':'')+'"><button class="plain grow" data-view="'+i+'">'+icon('file')+'<span>'+esc(x.file.name)+' <small>'+fmt(Math.ceil(x.file.size/1024))+' KB · '+esc(x.error?'오류':x.saved?'저장됨':x.data?.encoding||'대기')+'</small></span></button>'+override(x,i)+'<button class="plain" aria-label="파일 빼기" data-rm="'+i+'">'+icon('close')+'</button></div>').join('')
    $('drop').classList.toggle('compact',!!queue.length)
    $('save').disabled=$('again').disabled=busy||!queue.length
    $('analysis').hidden=!queue.length
    targetChange()
    const x=queue[current],a=x?.data
    if(!x)return
    if(x.error){$('analysis').textContent=x.error;return}
    if(!a){$('analysis').textContent='분석 대기 중';return}
    const errors=a.error_count?'<details><summary>파싱 오류 '+fmt(a.error_count)+'건 · 최대 100건</summary>'+a.errors.map(([n,e,t])=>'<p>'+n+'행 · '+esc(e)+' · '+esc(t)+'</p>').join('')+'</details>':''
    if(a.invalid){$('analysis').innerHTML='<p>대화 형식을 확인해 주세요.</p>'+errors;return}
    const freq=l=>l.map(([v,n])=>'<span class="tag">'+esc(v)+' × '+n+'</span>').join('')
    $('analysis').innerHTML='<h3>'+esc(a.title)+' <span class="badge">'+(x.saved?'저장 완료':'분석 결과')+'</span></h3><p>'+typeName(a.kind)+' · 자동 추정은 '+typeName(a.guess)+'입니다. 유형을 확인하세요.</p><div class="stats">'+stat('전체',fmt(a.total))+stat('유효',fmt(a.valid))+stat('제외',fmt(a.removed))+stat(x.saved?'추가된 쌍':'예상 신규 쌍',fmt(a.pairs))+'</div><small>'+a.first+' ~ '+a.last+' · '+a.days+'일 · 평균 '+a.mean+'자 · 중복 '+fmt(a.duplicates)+'건</small>'+
    '<details><summary>참여자 '+Object.keys(a.people).length+'명 · 빈도와 제외 사유</summary>'+peopleBars(a.people)+'<h3>자주 쓴 단어</h3>'+freq(a.words)+'<h3>자주 쓴 문장</h3>'+freq(a.phrases)+'<h3>제외 항목</h3>'+freq(Object.entries(a.reasons))+'</details>'+errors+
    '<details><summary>응답 관계 미리보기 · 전체 '+fmt(a.relations)+'건</summary>'+a.preview.map(([q,b,s,t,c])=>'<div class="item pre">'+esc(s)+' · '+esc(q)+'<br>↳ '+esc(t)+' · '+esc(b)+' <span class="badge">'+pct(c)+'</span></div>').join('')+'</details>'
}
$('queue').onchange=e=>{
    const x=queue[+e.target.dataset.kind]
    if(x){x.kind=e.target.value;markChanged()}
}
$('queue').onclick=e=>{
    const b=e.target.closest('button')
    if(!b||busy)return
    if('rm' in b.dataset){queue.splice(+b.dataset.rm,1);current=0;participants()}
    else current=+b.dataset.view
    renderQueue()
}
function participants(){
    const p=options(),names=[...new Set(queue.flatMap(x=>Object.keys(x.data?.people||{})))]
    $('participants').innerHTML=names.length?'<h3>학습 대상</h3><p class="muted">‘포함만’을 선택하면 지정한 사람의 메시지만 사용합니다. 모방할 답변자는 대화 페이지에서 선택하세요.</p>'+names.map(n=>'<label class="row between">'+esc(n)+'<select data-name="'+esc(n)+'">'+selectOptions({'':'기본',include:'포함만',exclude:'제외'},p.include.includes(n)?'include':p.exclude.includes(n)?'exclude':'')+'</select></label>').join(''):''
}
const steps=['대기','파일 분석','메시지 파싱','불필요한 데이터 제거','텍스트 정규화','연속 메시지 병합','대화 세션 분리','질문·답변 관계 분석','Talkset 생성','검색 인덱스 구축','데이터베이스 저장']
async function job(mode,file,p){
    const totalSteps=mode=='preview'?7:10
    const box=$('progress')
    box.hidden=false
    box.textContent=file.name+' · 파일 읽는 중…'
    const {token}=await api(mode,new Blob([JSON.stringify({...p,filename:file.name})+'\n',file]))
    while(true){
        const r=await api('job',{token})
        const ratio=r.done&&!r.error?1:Math.max(0,r.step-1+(r.total?r.count/r.total:0))/totalSteps
        box.innerHTML='<strong>'+esc(file.name)+' · '+(r.error?'오류':r.done?'완료':steps[r.step])+'</strong><progress max="1" value="'+ratio+'"></progress><small>'+pct(ratio)+' · '+fmt(r.count)+(r.total?' / '+fmt(r.total):'')+(r.step===1?' 바이트':'건')+'</small>'
        if(r.error)throw Error(r.error)
        if(r.done)return r.result
        await new Promise(ok=>setTimeout(ok,220))
    }
}
function setBusy(v){
    busy=v
    for(const id of ['files','choose','demo1','demo2','restore','target','create'])$(id).disabled=v
    $('advanced').inert=v
    $('manage').inert=v
    $('rooms').inert=v
    $('kind').disabled=v||+$('target').value>0
    $('name').disabled=v
    document.querySelectorAll('#queue select').forEach(s=>s.disabled=v||+$('target').value>0)
    $('again').disabled=$('save').disabled=v||!queue.length
}
async function processFiles(mode){
    if(busy||!queue.length)return
    const p=options()
    if(mode=='save' && p.dataset && !confirm('선택한 파일을 기존 방에 추가합니다. 같은 채팅방인지 확인하셨나요?'))return
    if(queue.length>1)p.name=''
    if(mode==='save' && !p.dataset && queue.every(x=>x.saved))return toast('이미 저장한 파일입니다. 다시 분석하면 새로 저장할 수 있어요.')
    setBusy(true)
    let last=0,failed=0
    try{
        for(const [i,x] of queue.entries()){
            if(mode==='save' && x.saved && !p.dataset)continue
            current=i
            x.error=''
            renderQueue()
            try{
                x.data=await job(mode,x.file,{...p,kind:!p.dataset&&queue.length>1&&x.kind?x.kind:p.kind})
                x.saved=mode=='save'
                last=x.data.dataset||last
            }catch(e){x.error=e.message;failed++}
            renderQueue()
        }
        participants()
        if(last){
            await reload(last)
            toast('저장 완료 · 아래에서 질문과 답변을 검토하세요.')
            if(queue.length===1){$('name').value='';$('target').value=0;targetChange()}
        }
        if(failed)toast(failed+'개 파일에 오류가 있습니다. 목록에서 확인하세요.')
    }finally{setBusy(false)}
}
async function load(files){
    if(busy)return
    if(!files.length)return
    queue=[...files].map(file=>({file}))
    $('participants').innerHTML=''
    $('name').value=''
    current=0
    renderQueue()
    await processFiles('preview')
}
$('files').onchange=e=>{load(e.target.files);e.target.value=''}
$('choose').onclick=()=>$('files').click()
$('drop').ondragover=e=>{e.preventDefault();$('drop').classList.add('drag')}
$('drop').ondragleave=()=>$('drop').classList.remove('drag')
$('drop').ondrop=e=>{e.preventDefault();$('drop').classList.remove('drag');load(e.dataTransfer.files)}
for(const [id,file] of [['demo1','direct.txt'],['demo2','group.txt']]){
    $(id).onclick=async()=>{
        $('target').value=0;targetChange();$('kind').value='auto'
        await load([new File([await (await fetch('/'+file)).blob()],file)])
    }
}
$('again').onclick=()=>processFiles('preview')
$('save').onclick=()=>processFiles('save')
$('restore').onclick=()=>$('backupFile').click()
$('backupFile').onchange=async e=>{
    const f=e.target.files[0];e.target.value=''
    if(!f||!confirm('직접 보관한 .mm 또는 .sqlite3 백업의 모든 방을 새 데이터셋으로 복원할까요?'))return
    setBusy(true)
    try{const out=await job('restore',f,{});await reload(out.dataset);toast('복원 완료')}
    finally{setBusy(false)}
}
$('teach').onclick=()=>editor({},()=>reload(roomId))
let rows=[]
async function review(){
    const request=++reviewId
    if(!room())return
    const out=await api('review',{dataset:roomId,query:$('query').value,confidence:+$('conf').value,offset})
    if(request!==reviewId)return
    rows=out.rows
    $('pairCount').textContent=fmt(out.total)+'쌍'
    $('result').innerHTML=!rows.length?'<p class="empty">표시할 질문과 답변이 없습니다.</p>':'<table><thead><tr><th>질문</th><th>답변</th><th>신뢰도</th><th>검토</th></tr></thead><tbody>'+rows.map((x,i)=>'<tr><td class="pre"><small>'+esc(x.qs)+'</small>'+esc(x.q)+'</td><td class="pre"><small>'+esc(x.ans)+'</small>'+esc(x.a)+'</td><td><b>'+pct(x.confidence)+'</b><small>빈도 '+x.freq+'회</small></td><td><details data-row="'+i+'"><summary>'+(x.enabled?'상세':'비활성')+'</summary><div class="pre">'+esc(JSON.parse(x.context).join('\n')||'이전 문맥 없음')+'</div><small>'+esc(x.origin)+' · 품질 '+pct(x.quality)+' · '+esc(x.stamp)+'</small><div class="row wraprow">'+Object.entries({source:'원본',edit:'수정',toggle:x.enabled?'비활성화':'활성화',up:'좋음',down:'나쁨',remove:'삭제'}).map(([k,v])=>'<button data-action="'+k+'" class="small">'+v+'</button>').join('')+'</div></details></td></tr>').join('')+'</tbody></table>'
    $('pager').innerHTML=out.total>25?'<button id="prev" '+(!offset?'disabled':'')+'>이전</button>'+ (offset/25+1)+' / '+Math.ceil(out.total/25)+'<button id="next" '+(offset+25>=out.total?'disabled':'')+'>다음</button>':''
    if($('prev')){
        $('prev').onclick=()=>{offset-=25;review()}
        $('next').onclick=()=>{offset+=25;review()}
    }
}
$('result').onclick=async e=>{
    const b=e.target.closest('[data-action]')
    if(!b)return
    const r=rows[b.closest('details').dataset.row],op=b.dataset.action
    if(op==='edit')return editor(r,()=>reload(roomId))
    if(op==='source')return source(r.id)
    if(op==='remove'&&!confirm('이 질문·답변 관계를 삭제할까요? 원본 메시지는 유지됩니다.'))return
    await api(['up','down'].includes(op)?'rate':op,{id:r.id,dataset:roomId,rating:op=='up'?1:-1,confirm:true})
    if(op=='remove'&&rows.length===1)offset=Math.max(offset-25,0)
    await refresh();showRooms();await review();toast('반영했습니다.')
}
$('query').oninput=$('conf').onchange=()=>{
    clearTimeout(version);offset=0;version=setTimeout(review,180)
}
refresh().then(()=>{settings();showRooms();return review()})
