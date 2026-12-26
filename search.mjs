const normalized=s=>s.normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}]/gu,'')
const short=name=>name.split('——').at(-1)
import {entry} from './docs/aliases.mjs'
const EXCLUDE='exclude:baike.baidu.com|news.qq.com|sohu.com|163.com|weibo.com|zhihu.com'
export function queries(name,mode,today){
 const y=Number(today.slice(0,4)),q=short(name)
 const make=(text,range,cnt=30)=>({Query:text,Mode:0,Cnt:cnt,Freshness:range,NeedContent:true,Deeplinks:true,Site:EXCLUDE})
 const range=n=>n+'-01-01,'+(n===y?today:n+'-12-31')
 const all=(y-2)+'-01-01,'+today
 if(mode==='wechat')return [make(y+' '+q+' 报名通知 公众号',all,20)]
 const first=make(y+' '+q,range(y))
 if(mode==='quick')return [first]
 return [first,make(y+' '+q+' 报名通知 参赛要求 附件',range(y)),
  make((y-1)+' '+q+' 报名通知',range(y-1),20)]
}
const pad=n=>String(n).padStart(2,'0')
function stamp(y,m,d,h,min){
 const date=new Date(Date.UTC(y,m-1,d))
 if(date.getUTCMonth()!==m-1||date.getUTCDate()!==d||Number(h)>24||Number(min)>59||(+h===24&&+min))return ''
 if(+h===24)date.setUTCDate(date.getUTCDate()+1)
 return date.toISOString().slice(0,10)+(h?' '+pad(Number(h)%24)+':'+pad(min||0):'')
}
const dateRE=/(?:(20\d\d)[年./-])?(\d{1,2})[月./-](\d{1,2})日?(?:[（(]周.[）)])?(?:(\d{1,2})[:时](\d{1,2})?分?)?/g
const fuzzyRE=/(?:(20\d\d)[年./-])?(\d{1,2})月(上旬|中旬|下旬|初|底|末)?/
const dayOf=part=>({上旬:1,初:1,中旬:11,下旬:21,底:21,末:21})[part]||1
export function windowOf(content,year){
 const s=content.normalize('NFKC').replace(/[\s\u200b]/g,'')
 const windows=[]
 for(const hit of s.matchAll(/(?:参赛队伍?|参赛团队|选手|学生|团队|网上|线上|统一|开放|开始|正式|校内|学校|院校|高校)?报名(?:注册|时间|日期|阶段|通道|起止|截止|入口|方式|安排|延期|延长)?/g)){
  if(/校内|学校|院校|高校/.test(hit[0])||/校赛|校内|校级|学校|院校|高校|省赛|校选/.test(s.slice(Math.max(0,hit.index-12),hit.index)))continue
  const piece=s.slice(hit.index,hit.index+85).split(/[。；;]|作品提交|决赛时间|比赛时间|初赛时间|缴费时间|学校报名|校内报名|公示时间/)[0]
  const dates=[...piece.matchAll(dateRE)]
  const quality=/参赛队|参赛团队|选手|学生/.test(hit[0])?3:1
  if(dates.length){
   const [a,b]=dates
   const ay=Number(a[1]||year)
   if(!ay)continue
   const first=stamp(ay,+a[2],+a[3],a[4],a[5])
   if(!first)continue
   if(b&&/(?:至|到|[-—~]|截止|结束)/.test(piece.slice(a.index+a[0].length,b.index))){
    const by=Number(b[1]||ay+Number(+b[2]<+a[2]))
    const end=stamp(by,+b[2],+b[3],b[4],b[5])
    if(end>=first&&by<=ay+1)windows.push({start:first,end,quality:quality+4})
   }else if(/截止|截至|延长至|延期至|前完成/.test(piece))windows.push({end:first,quality})
   else if(/开启|开始|开通|启动|开放/.test(piece))windows.push({start:first,quality})
   continue
  }
  const f=piece.match(fuzzyRE)
  if(f&&+f[2]>=1&&+f[2]<=12){
   const fy=Number(f[1]||year),d=stamp(fy,+f[2],dayOf(f[3]),'','')
   if(d){
    if(/截止|截至|前完成|结束/.test(piece))windows.push({end:d,quality:1})
    else if(/开启|开始|开通|启动|开放|报名/.test(piece))windows.push({start:d,quality:1})
   }
  }
 }
 return windows.sort((a,b)=>b.quality-a.quality)[0]||{}
}
function safe(s){
 try{
  const u=new URL(s)
  u.pathname=u.pathname.replace(/;jsessionid=[^/;]*/ig,'')
  for(const key of [...u.searchParams.keys()])if(/^(token|sessionid|jsessionid|access_token|authkey)$/i.test(key))u.searchParams.delete(key)
  if(['https:','http:'].includes(u.protocol)&&!u.username&&!u.password&&u.href.length<=1200)return u
 }catch{}
}
function phrase(text,re){return text.match(re)?.[1]?.trim()||''}
export function summarize(name,pages,year){
 const [_,names=[],home]=entry(name)||[]
 const row={name,aliases:[...names],past:false,months:{},sources:[]}
 const key=normalized(short(name)),docs=[]
 const seen=new Set()
 for(const page of pages){
  if(!page||typeof page.title!=='string')continue
  const url=safe(page.url)
  if(!url||seen.has(url.href))continue
  const title=page.title,body=String(page.content||'').replace(/<[^>]*>/g,' ').slice(0,36000)
  const relevant=normalized(title+' '+body.slice(0,2500))
  if(!relevant.includes(key)&&!names.some(n=>n.length>=3&&relevant.includes(normalized(n))))continue
  const pub=String(page.date||'').match(/(20\d\d)[年./-](\d{1,2})/)
  if(pub&&(+pub[1]<year-2||+pub[1]>year))continue
  const official=home&&url.hostname===home.split('/')[0]
  const university=/\.(edu|gov|ac)\.cn$/i.test(url.hostname)
  const wx=url.hostname==='mp.weixin.qq.com'
  const campus=/校内选拔|校级选拔|校赛|本校|我校|校选|选拔赛|院内|院级|本院|校区|预报名|各学院|各院系|报名群|学校实际/.test(title)
  const national=/全国组委会|全国统一报名|参赛队报名注册|全国报名系统|全国竞赛组委会|报名通知|参赛通知|参赛邀请|启动报名/.test(title+' '+body)
  const evidence=official||(!campus&&((university&&national)||/\.org\.cn$/.test(url.hostname)||/\.(edu|gov|ac)\.cn$/i.test(url.hostname)))
  const text=body.normalize('NFKC').replace(/\s+/g,' ')
  const period=(evidence||page.selectedEvidence===true)?windowOf(text,Number(pub?.[1]||title.match(/20\d\d/)?.[0])):{}
  const y=Number((period.start||period.end||'').slice(0,4)||pub?.[1]||title.match(/20\d\d/)?.[0])
  if(!(y>=year-2&&y<=year))continue
  seen.add(url.href)
  docs.push({url:url.href,title,text,y,pub,period,wx,evidence,official,links:Array.isArray(page.deeplinks)?page.deeplinks:[],score:(period.quality||0)*10+(official?15:evidence?3:0)})
 }
 docs.sort((a,b)=>b.y-a.y||b.score-a.score)
 const chosen=docs.find(d=>d.period.start||d.period.end)||docs.find(d=>d.evidence)||docs[0]
 const sources=new Set()
 if(home)row.site=new URL('https://'+home).href
 if(!chosen)return row
 for(const d of docs){
  const {y,period,pub,url,title}=d
  if(!row.wechat&&d.wx)row.wechat=url
  if(row.months[y]?.kind!=='报名'&&period.start)row.months[y]={month:+period.start.slice(5,7),kind:'报名',url}
  else if(!row.months[y]&&d.evidence&&pub&&y<year&&Number(pub[1])===y&&/报名通知|报名启动|启动报名/.test(title)&&+pub[2]>=1&&+pub[2]<=12)row.months[y]={month:+pub[2],kind:'通知',url}
 }
 row.past=chosen.y<year&&(!chosen.period.end||Number(chosen.period.end.slice(0,4))<year)
 row.start=chosen.period.start||''
 row.end=chosen.period.end||''
 const same=docs.filter(d=>d.y===chosen.y)
 for(const d of same){
  if(sources.size<8&&(d.evidence||d.wx||/\.(edu|gov|ac)\.cn$/.test(new URL(d.url).hostname)))sources.add(d.url)
  for(const item of d.links){
   const url=safe(item?.url)
   if(url&&/通知|章程|报名|附件|\.pdf|\.docx?/i.test(item.title+' '+url.pathname)&&sources.size<8)sources.add(url.href)
  }
  if(!sources.has(d.url))continue
  const t=d.text
  const alias=phrase(t,/简称[“"「: ]*([\u4e00-\u9fa5A-Za-z0-9+]{2,10})[”"」),，]/)
  if(alias&&!row.aliases.includes(alias))row.aliases.push(alias)
  if(!row.site){
   let link=safe(phrase(t,/(?:赛事官网|大赛官网|竞赛官网|官方网站|报名网址|大赛网站|竞赛网站|官网)[(:为 ]{0,8}(https?:\/\/[a-zA-Z0-9./_-]+)/))
   if(!link){
    const m=t.match(/https?:\/\/[a-zA-Z0-9./_-]+/)
    const cand=m?safe(m[0]):null
    if(cand&&!/\.(edu|gov|ac)\.cn$/.test(new URL(cand).hostname))link=cand
   }
   if(link)row.site=link.href
  }
  row.host||=phrase(t,/主办(?:单位|方|机构) *[:：] *([^。；;:\n]{3,70}?)(?=承办|协办|指导|。|；|;|$)/)||phrase(t,/由([^。；;:]{3,60}?)主办/)
  row.eligibility||=phrase(t,/(?:报名条件|参赛对象|参赛资格|参赛要求) *[:：] *([^。；;]{4,100})/)
  row.intro||=phrase(t,/(?:竞赛简介|赛事简介|大赛简介) *[:：] *([^。；;]{5,110})/)
 }
 if(row.host)row.host=row.host.replace(/\s*[(（][一二三四五六七八九十\d]+[)）]\s*$/,'').trim()
 if(!row.edition){
  for(const d of docs){const ed=phrase(d.title,/((?:第)[一二三四五六七八九十百零〇\d]+届)/);if(ed){row.edition=ed;break}}
 }
 if(row.edition||row.start||row.end)row.year=String(chosen.y)
 if(row.start&&row.end&&row.start.slice(0,4)!==row.end.slice(0,4))row.year+='–'+row.end.slice(0,4)
 row.sources=[...sources].sort()
 return row
}
