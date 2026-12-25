import {queries,summarize} from '../search.mjs'
import {readFileSync} from 'node:fs'
const req=JSON.parse(readFileSync(0,'utf8'))
const result=req.pages?summarize(req.name,req.pages,Number(req.day.slice(0,4))):queries(req.name,req.mode,req.day)
process.stdout.write(JSON.stringify(result))
