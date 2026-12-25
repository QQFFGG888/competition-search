import {extract} from './extract.mjs'
import {aliases} from './aliases.mjs'
const endpoint=''
if(!endpoint){
 $('mode').disabled=true
 $('go').textContent='联网检索暂未启用'
 $('status').textContent='支持本地解析 PDF / XLSX 和查询名单。联网检索暂未启用，以下为示例数据。'
}
let items=[],filename='',remaining=null,stopped=false
const selected=new Set(),results=new Map()
function matches(){
 const q=norm($('filter').value)
 const direct=items.filter(name=>[name,...aliases(name)].some(s=>norm(s).includes(q)))
 return direct.length?direct:items.filter(name=>match(norm(name),q))
}
const cost=()=>$('mode').value==='standard'?5:1
function totals(){
 const list=matches(),marked=list.filter(s=>selected.has(s)).length
 $('all').checked=marked>0&&marked===list.length
 $('all').indeterminate=marked>0&&marked<list.length
 $('remaining').textContent=remaining===null?'检索服务暂不可用，可先查看名单':'全站今日剩余 '+remaining+' / 100 次'
 const n=selected.size*cost()
 $('cost').textContent='已选 '+selected.size+' 项，最多调用 '+n+' 次'+(remaining!==null&&n>remaining?'，请减少勾选或改用快速检索':'')
 $('showNames').disabled=!items.length
 $('go').disabled=!endpoint||!n||remaining===null||n>remaining
}
function choices(){
 $('choices').replaceChildren()
 for(const name of matches()){
  const label=add($('choices'),'label'),box=add(label,'input')
  box.type='checkbox'
  box.checked=selected.has(name)
  box.onchange=()=>{if(box.checked)selected.add(name);else selected.delete(name);totals()}
  label.append(name)
 }
 totals()
}
async function quota(){
 if(!endpoint)return
 try{
  const res=await fetch(endpoint,{signal:AbortSignal.timeout(10000)})
  if(!res.ok)throw Error()
  remaining=(await res.json()).remaining
 }catch{remaining=null}
 totals()
}
$('import').onclick=()=>{
 $('review').showModal()
 choices()
 quota()
}
$('showNames').onclick=()=>{
 $('review').close()
 $('query').value=''
 $('only').checked=false
 index=makeIndex(items.map(name=>results.get(name)||{name,past:false,aliases:aliases(name),pending:true}))
 $('caption').textContent=filename||'自定义竞赛目录'
 $('status').textContent='显示导入名单，未检索的赛事仅展示名称。'
 render()
}
$('dismiss').onclick=()=>$('review').close()
$('choose').onclick=()=>$('file').click()
$('file').onchange=async()=>{
 const file=$('file').files[0]
 if(!file)return
 $('file').value=''
 $('fileinfo').textContent='正在本地解析…'
 $('choose').disabled=true
 try{
  const names=await extract(file)
  if(!names.length)throw Error('未识别到赛事，请粘贴名单或改用带名称列的 XLSX。')
  items=names
  filename=file.name
  selected.clear()
  results.clear()
  $('filter').value=''
  $('fileinfo').textContent=file.name+' · 识别到 '+names.length+' 项，请核对并勾选。'
  choices()
 }catch(e){$('fileinfo').textContent='解析失败。'+e.message}
 finally{$('choose').disabled=false}
}
$('append').onclick=()=>{
 const names=$('manual').value.split(/\r?\n/).map(n=>n.trim()).filter(Boolean)
 for(const name of names){if(!items.includes(name))items.push(name);selected.add(name)}
 $('manual').value=''
 $('filter').value=''
 choices()
}
$('filter').oninput=choices
$('all').onchange=()=>{
 for(const n of matches())if($('all').checked)selected.add(n);else selected.delete(n)
 choices()
}
$('mode').onchange=totals
$('stop').onclick=()=>{stopped=true;$('stop').disabled=true}
$('go').onclick=async()=>{
 const queue=[...selected],mode=$('mode').value
 $('review').close()
 $('import').disabled=true
 $('stop').hidden=false
 $('stop').disabled=false
 $('only').checked=false
 $('query').value=''
 $('caption').textContent=(filename||'自定义名单')+' · 元宝检索结果由程序提取，请打开查证来源核对原文。'
 stopped=false
 let count=0,error=''
 visible.add('sources')
 for(const name of queue){
  if(stopped)break
  $('status').textContent='正在检索 '+(count+1)+' / '+queue.length+' · '+name
  try{
   const response=await fetch(endpoint,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name,mode}),signal:AbortSignal.timeout(75000)})
   const result=await response.json()
   if(Number.isInteger(result.remaining))remaining=result.remaining
   if(!response.ok||!result.row){error=result.error||'服务未返回结果';break}
   const row=result.row,previous=results.get(name)
   if(previous&&mode==='wechat'){
    previous.wechat=row.wechat||previous.wechat
    previous.sources=[...new Set([...previous.sources,...row.sources])]
   }else results.set(name,row)
   selected.delete(name)
   count++
   index=makeIndex([...results.values()])
   render()
  }catch{error='检索服务连接失败，请稍后重试';break}
  if(count%10===0&&count<queue.length&&!stopped){
   $('status').textContent='已完成 '+count+' 项，一分钟后继续检索。'
   for(let n=0;n<60&&!stopped;n++)await new Promise(r=>setTimeout(r,1000))
  }
 }
 if(!count&&!results.size){index=[];render()}
 $('status').textContent=(error|| (stopped?'已停止':'检索完成'))+' · 本次完成 '+count+' / '+queue.length+' 项。'+(selected.size?'未完成项保留在导入名单中。':'')
 $('stop').hidden=true
 $('import').disabled=false
}
