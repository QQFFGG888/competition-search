import {DurableObject} from 'cloudflare:workers'
import {summarize,queries} from './search.mjs'
const origin='https://qqffgg888.github.io'
const headers={'Access-Control-Allow-Origin':origin,'Access-Control-Allow-Headers':'Content-Type','Access-Control-Allow-Methods':'GET, POST, OPTIONS','Cache-Control':'no-store','Vary':'Origin'}
const reply=(data,status=200)=>Response.json(data,{status,headers})
const day=()=>new Date(Date.now()+28800000).toISOString().slice(0,10)
const budget=100

export default {
 async fetch(req,env){
  if(req.headers.get('Origin')!==origin||new URL(req.url).pathname!=='/search')return reply({error:'仅供竞赛查询页使用'},403)
  if(req.method==='OPTIONS')return new Response(null,{headers})
  if(!env.YUANBAO_KEY)return reply({error:'检索服务暂未启用'},503)
  const service=env.SEARCH.getByName('global')
  if(req.method==='GET')return reply({remaining:await service.remaining()})
  if(req.method!=='POST'||!req.headers.get('content-type')?.startsWith('application/json')||Number(req.headers.get('content-length')||0)>1500)return reply({error:'请求格式错误'},400)
  const input=await req.json().catch(()=>null)
  const name=typeof input?.name==='string'?input.name.trim().replace(/\s+/g,' '):''
  if(name.length<3||name.length>160||/https?:|site:|[<>@]/i.test(name)||!/(赛|杯|挑战|奖|竞|论坛|设计|创新|contest|competition|challenge|olympiad|ICPC|MCM)/i.test(name)||!['standard','quick','wechat'].includes(input.mode))return reply({error:'请核对竞赛名称或检索方式'},400)
  const result=await service.lookup(name,input.mode,req.headers.get('CF-Connecting-IP')||'unknown')
  return reply(result,result.status||200)
 }
}

export class SearchBudget extends DurableObject{
 constructor(ctx,env){
  super(ctx,env)
  this.sql=ctx.storage.sql
  this.sql.exec('CREATE TABLE IF NOT EXISTS usage (day TEXT PRIMARY KEY, calls INTEGER)')
  this.sql.exec('CREATE TABLE IF NOT EXISTS results (id TEXT PRIMARY KEY, expires INTEGER, json TEXT)')
  this.active=new Map()
  this.rates=new Map()
 }
 remaining(){
  return budget-(this.sql.exec('SELECT calls FROM usage WHERE day=?',day()).toArray()[0]?.calls||0)
 }
 async lookup(name,mode,ip){
  const now=Date.now(),id=JSON.stringify([day(),name,mode])
  this.sql.exec('DELETE FROM results WHERE expires<=?',now)
  const cached=this.sql.exec('SELECT json FROM results WHERE id=?',id).toArray()[0]
  if(cached)return {row:JSON.parse(cached.json),remaining:this.remaining(),cached:true}
  if(this.active.has(id))return this.active.get(id)
  for(const [key,item] of this.rates)if(item.until<=now)this.rates.delete(key)
  const rate=this.rates.get(ip)||{until:now+60000,n:0}
  if(++rate.n>12)return {error:'访问过快，请一分钟后继续',status:429}
  this.rates.set(ip,rate)
  const task=this.run(name,mode,id).finally(()=>this.active.delete(id))
  this.active.set(id,task)
  return task
 }
 async run(name,mode,id){
  const today=day(),year=Number(today.slice(0,4)),plan=queries(name,mode,today)
  if(this.remaining()<plan.length)return {error:'今日剩余额度不足，请切换快速检索或明日再试',status:429,remaining:this.remaining()}
  const docs=[]
  for(const body of plan){
   // 同一个 SQLite Durable Object 内，检查和扣减之间没有异步操作。
   if(day()!==today||this.remaining()<1)return {error:'额度不足或日期切换，请重新查询',status:429,remaining:this.remaining()}
   this.sql.exec('INSERT INTO usage VALUES(?,1) ON CONFLICT(day) DO UPDATE SET calls=calls+1',today)
   try{
    const res=await fetch('https://api.wsa.cloud.tencent.com/SearchPro',{method:'POST',redirect:'error',headers:{Authorization:'Bearer '+this.env.YUANBAO_KEY,'Content-Type':'application/json; charset=UTF-8'},body:JSON.stringify(body),signal:AbortSignal.timeout(12000)})
    const raw=await res.json(),payload=raw.Response||raw
    if(!res.ok||payload.Error||!Array.isArray(payload.Pages)){
     const code=String(payload.Error?.Code||res.status).replace(/[^a-zA-Z0-9.]/g,'').slice(0,60)
     return {error:'元宝接口未返回网页结果（'+code+'）',status:502,remaining:this.remaining()}
    }
    for(const item of payload.Pages){
     try{docs.push(typeof item==='string'?JSON.parse(item):item)}catch{}
    }
   }catch{return {error:'元宝请求失败或超时，请稍后重试',status:502,remaining:this.remaining()}}
  }
  const row=summarize(name,docs,year)
  this.sql.exec('INSERT OR REPLACE INTO results VALUES(?,?,?)',id,Date.now()+6*3600000,JSON.stringify(row))
  return {row,remaining:this.remaining()}
 }
}
