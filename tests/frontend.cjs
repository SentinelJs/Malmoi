// Optional development test with Node's built-in vm. No browser or network.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict')
const path=require('node:path')
const read=name=>fs.readFileSync(path.join(__dirname,'..','web',name),'utf8')
function harness(page){
  const ids={}, messages=[]
  function register(html){
    for(const [,tag,id,attrs] of html.matchAll(/<(\w+)[^>]*?\sid="([\w-]+)"([^>]*)>/g)){
      let node=element()
      if(page==='chat' && !ids.messages?.content)assert(!ids[id], 'duplicate id: '+id)
      ids[id]=node
      if(tag==='input')node.value=attrs.match(/\bvalue="([^"]+)"/)?.[1]||''
    }
  }
  function element(){
    return {textContent:'',checked:false,style:{},dataset:{},classList:{toggle(){}},
      insertAdjacentHTML(_,html){register(html)},set innerHTML(html){this.content=html;register(html)},
      get innerHTML(){return this.content},querySelector(){return null},focus(){},
      append(div){messages.push(div.innerHTML)},showModal(){this.open=true}}
  }
  register(read(page==='chat'?'chat.html':'index.html'))
  const document={getElementById:id=>ids[id],body:element(),querySelectorAll:()=>[],querySelector:()=>element(),createElement:element}
  const context=vm.createContext({document,Blob,console,URLSearchParams,location:{pathname:page==='chat'?'/chat':'/'},window:{addEventListener(){}},localStorage:{},clearTimeout,setTimeout})
  const run=code=>vm.runInContext(code,context)
  run(read('common.js'))
  run(read(page+'.js').replace(/refresh\(\)\.then\([^\n]+$/m,''))
  run("state={rooms:[{id:1,name:'<테스트>',kind:'group',people:{가:1,나:3},total:4,valid:4,active:3,sessions:1}],config:{},weights:{edit:20,ngram:24,tfidf:20,initial:9,words:10,semantic:7,confidence:5,quality:3,frequency:1,person:1},search:{temperature:.075,top:6,minimum:.38,repeat:.58,influence:.75,exact:.8}};roomId=1")
  return {ids,run,messages}
}
async function tests(){
  const {ids,run}=harness('data')
  run('settings();showRooms()')
  assert(ids.rooms.innerHTML.includes('&lt;테스트&gt;'))
  run("queue=[{file:{name:'test.txt',size:500},data:{title:'예제',kind:'group',guess:'group',people:{가:1},words:[],phrases:[],reasons:{},preview:[]}}];renderQueue();participants()")
  assert(ids.analysis.innerHTML.includes('예제'))
  await run("api=async()=>({total:1,rows:[{id:1,context:'[]',q:'<안녕>',a:'반가워'}]});review()")
  assert(ids.result.innerHTML.includes('&lt;안녕&gt;'))
  run('editor()')
  assert(ids.dialog.open)
  const c=harness('chat')
  c.ids.mode.value='person'
  c.run('setup()')
  c.ids.speaker.value='나'
  c.ids.input.value='ㄴㅇ'
  await c.run("let sent; api=async(op,p)=>{sent=JSON.parse(JSON.stringify(p));return {answers:[{speaker:'나',text:'<답변>',id:1}]}};send()")
  assert.equal(c.run('sent.weights.person'),1)
  assert.equal(c.run('sent.speaker'),'나')
  assert(c.run('Object.values(sent.weights).every(Number.isFinite)'))
  assert.equal(c.ids.person.hidden,false)
  c.ids['weight-person'].value='0'
  await c.run('send(true)')
  assert.equal(c.run('sent.weights.person'),0)
  assert.equal(c.messages.length,2)
  assert(c.messages[1].includes('&lt;답변&gt;'))
  c.run("renderDebug({ranks:[{q:'질문',a:'답변',score:.9,metrics:{ngram:.5},selected:true}],history:[],ms:2,count:1})")
  assert(c.ids.debugResult.innerHTML.includes('0.900'))
  const m=harness('chat')
  m.ids.mode.value='person'
  m.run("state.rooms.push({id:2,name:'추가 방',people:{나:2,다:1},kind:'private',active:5},{id:3,name:'제외',people:{라:1},active:1});setup()")
  m.ids.speaker.value='나'
  m.run("applySelection([1,2])")
  assert.equal(m.ids.selectionName.textContent,'2개 데이터셋 통합')
  assert(m.ids.status.textContent.includes('8쌍'))
  assert(m.ids.speakerRooms.textContent.includes('2개 방'))
  assert(m.ids.speaker.innerHTML.includes('다')&&!m.ids.speaker.innerHTML.includes('라'))
  assert.equal(m.run("initialRooms().join(',')"),'1,2')
  assert.throws(()=>m.run('applySelection([])'),/데이터셋/)
  m.ids.input.value='내일 봐'
  await m.run("let sent;api=async(op,p)=>{sent=JSON.parse(JSON.stringify(p));return {answers:[{speaker:'나',text:'오케이',id:20,dataset:2,dataset_name:'추가 방'}]}};send()")
  assert.equal(m.run("sent.datasets.join(',')"),'1,2')
  assert(m.messages[1].includes('추가 방')&&m.messages[1].includes('data-room="2"'))
  m.run("$('teach').onclick()")
  assert(m.ids.dialogForm.innerHTML.includes('추가 방')&&!m.ids.dialogForm.innerHTML.includes('제외 · #3'))
  m.run("applySelection([2])")
  assert.equal(m.run('historyLog.length'),0)
  assert.equal(m.ids.selectionName.textContent,'추가 방')
  console.log('PASS: selection, persistence, combined participants, chat provenance and teach targets')
  console.log('PASS: preprocess rendering, review, dialog, chat, escaping, debug rendering')
}
tests().catch(e=>{console.error(e);process.exitCode=1})
