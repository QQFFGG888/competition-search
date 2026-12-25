const heading=/^(?:学科)?(?:竞赛|赛事|比赛|大赛|项目|赛项|竞赛项目|竞赛活动)(?:中英文|中文)?(?:名称|名|全称)$/
const clean=s=>s.trim().replace(/\s+/g,' ').replace(/(?<=[\u3400-\u9fff]) (?=[\u3400-\u9fff])/g,'')
const isName=s=>s.length>=3&&s.length<=160&&!heading.test(s)&&!/^(?:注[：:]|备注|说明[：:]|参赛高校单位|其他.*系列大赛主题竞赛|其他.*排行榜目录|.*教指委主办的系列竞赛|合计|小计|第\d+页)/.test(s)&&!/^\d+$/.test(s)

async function pdfNames(file){
 const lib=await import('./vendor/pdf.min.mjs')
 lib.GlobalWorkerOptions.workerSrc=new URL('./vendor/pdf.worker.min.mjs',import.meta.url).href
 const document=await lib.getDocument({data:await file.arrayBuffer(),isEvalSupported:false,stopAtErrors:false}).promise
 let bounds
 const result=[]
 try{
  for(let i=1;i<=document.numPages;i++){
   const page=await document.getPage(i)
   const parts=(await page.getTextContent()).items.filter(t=>t.str?.trim()).map(t=>({
    x:t.transform[4],y:t.transform[5],w:t.width,s:t.str
   })).sort((a,b)=>b.y-a.y)
   const lines=[]
   for(const part of parts){
    if(!lines.length||Math.abs(lines.at(-1).y-part.y)>3)lines.push({y:part.y,cells:[]})
    lines.at(-1).cells.push(part)
   }
   for(const line of lines){
    line.cells.sort((a,b)=>a.x-b.x)
    line.text=clean(line.cells.map(c=>c.s).join(''))
   }
   const header=lines.findIndex(l=>/竞赛名称|赛事名称|比赛名称|项目名称|竞赛全称|大赛名称|赛项名称/.test(l.text))
   if(header>=0){
    const columns=[]
    for(const c of lines[header].cells){
     const prev=columns.at(-1)
     if(prev&&c.x-prev.end<6){prev.s+=c.s;prev.end=c.x+c.w}
     else columns.push({x:c.x,end:c.x+c.w,s:c.s})
    }
    const col=columns.findIndex(c=>heading.test(c.s.replace(/\s/g,'')))
    if(col>=0)bounds={left:columns[col-1]?.end+2||0,right:columns[col+1]?.x-2||Infinity,number:columns.find(c=>/序号|序列/.test(c.s))}
   }
   const body=lines.slice(header+1)
   const anchors=bounds?.number?body.filter(l=>l.cells.some(c=>Math.abs(c.x+c.w/2-(bounds.number.x+bounds.number.end)/2)<17&&/^\d{1,5}[.、]?$/.test(c.s.trim()))):[]
   const groups=new Map()
   for(const l of body){
    const name=bounds?clean(l.cells.filter(c=>c.x+c.w/2>bounds.left&&c.x+c.w/2<bounds.right).map(c=>c.s).join('')):l.text.replace(/^\d+[、.\s]*/,'').replace(/[ⅠⅡⅢⅣ]+类\d*$/,'')
    if(!name||/^(?:注[：:]|备注|第\d+页)/.test(name))continue
    if(anchors.length){
     const key=anchors.reduce((p,n)=>Math.abs(n.y-l.y)<Math.abs(p.y-l.y)?n:p)
     if(Math.abs(key.y-l.y)<=26)groups.set(key,(groups.get(key)||'')+name)
    }else if(/赛|杯|挑战|竞技|competition|contest/i.test(name))groups.set(l,name)
   }
   result.push(...groups.values())
   page.cleanup()
  }
 }finally{await document.destroy()}
 return result
}

async function sheetNames(file){
 const {unzipSync,strFromU8}=await import('./vendor/zip.mjs')
 let total=0
 const files=unzipSync(new Uint8Array(await file.arrayBuffer()),{filter:e=>{
  if(!/^xl\/(sharedStrings|worksheets\/sheet\d+)\.xml$/.test(e.name))return false
  if((total+=e.originalSize)>50*1024*1024)throw Error('表格解压后超过 50 MB，请分表导入')
  return true
 }})
 const elements=(node,key)=>Array.from(node.getElementsByTagNameNS('*',key))
 const xml=k=>new DOMParser().parseFromString(strFromU8(files[k]),'application/xml')
 const text=node=>elements(node,'t').map(e=>e.textContent).join('')
 const key='xl/sharedStrings.xml'
 const strings=files[key]?elements(xml(key),'si').map(text):[]
 const names=[]
 for(const k of Object.keys(files).filter(k=>k!==key)){
  const rows=elements(xml(k),'row').map(row=>Object.fromEntries(elements(row,'c').map((cell,i)=>{
   const col=cell.getAttribute('r')?.replace(/\d/g,'')||String(i)
   const v=elements(cell,'v')[0]?.textContent
   return [col,clean(cell.getAttribute('t')==='s'?strings[Number(v)]||'':text(cell)||v||'')]
  })))
  let column
  for(const row of rows){
   const col=Object.keys(row).find(c=>heading.test(row[c].replace(/\s|[（(].*?[）)]/g,'')))
   if(col){column=col;continue}
   if(column&&row[column])names.push(row[column])
  }
  if(!column)for(const row of rows){
   const name=Object.values(row).find(s=>/竞赛|大赛|挑战赛|锦标赛|比赛|contest|competition/i.test(s)&&!/目录|汇总表/.test(s))
   if(name)names.push(name)
  }
 }
 return names
}
export async function extract(file){
 if(file.size>20*1024*1024)throw Error('文件超过 20 MB，请分批导入')
 if(!/\.(xlsx|pdf)$/i.test(file.name))throw Error('请选择 PDF 或 XLSX 文件')
 const names=await (/\.pdf$/i.test(file.name)?pdfNames:sheetNames)(file)
 return [...new Set(names.map(clean).filter(isName))]
}

