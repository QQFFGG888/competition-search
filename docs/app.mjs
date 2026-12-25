import {extract} from './extract.mjs'
import {aliases} from './aliases.mjs'

const local=location.protocol==='file:'||location.hostname.endsWith('.github.io')
const taskKey='competition-active-v3'
let config=null, staged=null, uploading=false, active='', running=false
const manual=()=>[...new Set($('manual').value.split(/\r?\n/).map(n=>n.trim()).filter(Boolean))]
function enable(){
 $('go').disabled=uploading||running||(!staged&&!manual().length)||(!local&&!config)
 $('upload').disabled=uploading
}
async function api(path,body){
 const opts={signal:AbortSignal.timeout(60000)}
 if(body!==undefined){
  opts.method='POST'
  if(body instanceof FormData)opts.body=body
  else{opts.headers={'Content-Type':'application/json'};opts.body=JSON.stringify(body)}
 }
 const response=await fetch('/api/'+path,opts)
 const result=await response.json().catch(()=>({}))
 if(!response.ok)throw Error(result.error||(typeof result.detail==='string'?result.detail:'请求未完成，请检查文件或服务状态'))
 return result
}
async function configure(){
 if(local){
  $('file').accept='.pdf,.xlsx'
  $('formats').textContent='PDF 或 XLSX，最大 20 MB'
  $('hint').textContent='当前仅在浏览器中解析文件，未连接检索服务。'
  if(!$('provider').textContent.startsWith('服务端版本'))$('provider').prepend('服务端版本 · ')
  $('status').textContent='当前为本地解析模式，以下为示例数据。'
 }else{
  try{
   config=await api('health')
   $('remaining').textContent='今日剩余 '+config.remaining+' / '+config.limit+' 次'
   $('hint').textContent=config.glm?'文件解析失败时，将交由大模型处理':'当前仅使用本地解析。'
  }catch{
   config=null
   $('problem').textContent='连接服务失败，请检查本机服务后重试。'
  }
 }
 $('depth').hidden=!config?.search
 $('go').textContent=config?.search?'开始检索':'开始解析'
 enable()
}
$('import').onclick=()=>{
 $('problem').textContent=''
 $('review').showModal()
 configure()
}
$('dismiss').onclick=()=>$('review').close()
$('manual').oninput=enable
$('upload').onclick=()=>$('file').click()
$('file').onchange=async()=>{
 const file=$('file').files[0]
 if(!file)return
 $('file').value=''
 staged=null
 uploading=true
 enable()
 $('problem').textContent=''
 $('filename').textContent='正在上传…'
 try{
  if(file.size>20*1024*1024||!file.size)throw Error('文件为空或超过 20 MB')
  if(local)staged={file}
  else{
   const form=new FormData()
   form.append('file',file)
   const {id}=await api('upload',form)
   staged={file,id}
  }
  $('filename').textContent=file.name
  $('formats').textContent=(local?'已选择':'上传完成')+' · 点击更换'
 }catch(e){
  $('filename').textContent='重新选择文件'
  $('formats').textContent='最大 20 MB'
  $('problem').textContent=e.message
 }finally{uploading=false;enable()}
}
function show(rows){
 index=makeIndex(rows.map(r=>({...r,aliases:r.aliases||aliases(r.name)})))
 render()
 if(!rows.length)$('message').textContent=''
}
function busy(value){
 running=value
 $('import').disabled=value
 $('stop').hidden=!value||local
 $('stop').disabled=!active
 enable()
}
function remember(task){
 try{
  if(task)sessionStorage.setItem(taskKey,JSON.stringify(task))
  else sessionStorage.removeItem(taskKey)
 }catch{}
}
async function follow(id){
 active=id
 busy(true)
 let previous='',failures=0
 while(active===id){
  try{
   const result=await api('jobs/'+id)
   failures=0
   const key=[result.state,result.completed,result.rows?.length].join('/')
   if(result.rows&&previous!==key){show(result.rows);previous=key}
   $('status').textContent=[result.message||result.error||'正在准备解析…',...(result.warnings||[])].join(' · ')
   if(result.state!=='running')break
  }catch(e){
   if(++failures>=5){
    $('status').textContent='暂时无法读取进度，刷新页面可重试。'
    active=''
    busy(false)
    return
   }
   $('status').textContent='正在重新连接任务…'
  }
  await new Promise(resolve=>setTimeout(resolve,1100))
 }
 remember(null)
 active=''
 busy(false)
}
$('stop').onclick=async()=>{
 if(!active)return
 $('stop').disabled=true
 try{await api('jobs/'+active+'/stop',{})}
 catch{$('stop').disabled=false}
}
$('go').onclick=async()=>{
 if($('go').disabled)return
 const names=manual(),mode=document.querySelector('input[name=mode]:checked').value
 if(names.length>200||names.some(n=>n.length<3||n.length>160||/https?:|[<>@]/i.test(n))){
  $('problem').textContent='请每行填写一个完整名称（3–160 字），最多 200 行。'
  return
 }
 const source=staged,caption=source?.file.name||'自定义竞赛名单'
 $('review').close()
 busy(true)
 $('caption').textContent=caption
 $('status').textContent='正在准备解析…'
 $('only').checked=false
 $('query').value=''
 show([])
 try{
  if(local){
   const values=[...new Set([...(source?await extract(source.file):[]),...names])]
   show(values.map(name=>({name,pending:true})))
   $('status').textContent='本地解析完成，共 '+values.length+' 项。'
   busy(false)
  }else{
   const {id}=await api('start',{id:source?.id||'',mode,names})
   remember({id,caption})
   staged=null
   $('filename').textContent='选择文件'
   $('formats').textContent='PDF、XLSX 或 DOCX，最大 20 MB'
   $('manual').value=''
   await follow(id)
  }
 }catch(e){$('status').textContent=e.message;busy(false)}
}
if(local)configure()
else{
 try{
  const task=JSON.parse(sessionStorage.getItem(taskKey))
  if(task?.id){$('caption').textContent=task.caption;show([]);follow(task.id)}
 }catch{}
}
