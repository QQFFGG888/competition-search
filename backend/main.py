"""单进程 FastAPI 入口。Nginx 转发 /api，开发时也可以直接访问根页面。"""
import os
import re
import secrets
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from fastapi import FastAPI, File, UploadFile, Request, HTTPException
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel, Field
from typing import Literal

from . import store, services

MAX_FILE = 20*1024*1024
slots = threading.BoundedSemaphore(6)


@asynccontextmanager
async def lifespan(app):
    store.init()
    with ThreadPoolExecutor(max_workers=2) as executor:
        app.state.executor = executor
        yield


app = FastAPI(title="竞赛报名表", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware,allowed_hosts=["localhost","127.0.0.1","testserver",os.getenv("SITE_HOST","localhost")])


@app.middleware("http")
async def boundary(req: Request, next_handler):
    if req.method=="POST":
        source=req.headers.get("origin")
        if source and urlsplit(source).netloc.lower()!=req.headers["host"].lower():
            return JSONResponse({"error":"仅接受同站提交"},status_code=403)
        length=req.headers.get("content-length","")
        limit=MAX_FILE+65536 if req.url.path=="/api/upload" else (128*1024 if req.url.path=="/api/start" else 4096)
        if not length.isdigit() or int(length)>limit:
            return JSONResponse({"error":"上传过大或请求长度无效"},status_code=413)
    res=await next_handler(req)
    if req.url.path.startswith("/api/"):
        res.headers["Cache-Control"]="no-store"
    res.headers["X-Content-Type-Options"]="nosniff"
    return res


@app.exception_handler(services.ServiceError)
async def failure(req,exc):
    return JSONResponse({"error":str(exc),"remaining":store.remaining()},status_code=exc.status)


@app.get("/api/health")
@app.get("/api/search")
def health():
    return {"ok":True,"limit":store.LIMIT,"remaining":store.remaining(),
            "search":bool(os.getenv("YUANBAO_KEY")),"glm":bool(os.getenv("GLM_API_KEY"))}


@app.post("/api/upload",status_code=202)
def upload(file: UploadFile=File(...)):
    ext=os.path.splitext(file.filename or "")[1].lower()
    if ext not in (".pdf",".xlsx",".docx"):
        raise HTTPException(415,"只支持 PDF、XLSX 和 DOCX")
    raw=file.file.read(MAX_FILE+1)
    if len(raw)>MAX_FILE:
        raise HTTPException(413,"文件不能超过 20 MB")
    if not raw.startswith(b"%PDF-" if ext==".pdf" else b"PK\x03\x04"):
        raise HTTPException(415,"文件内容与扩展名不符")
    key=secrets.token_hex(24)
    with (store.UPLOADS/(key+ext)).open("xb") as out:
        out.write(raw)
    store.job(key,"uploaded",{"ext":ext})
    return {"id":key,"state":"uploaded"}


class Start(BaseModel):
    id: str=Field(default="",pattern=r"^(?:[a-f0-9]{48})?$")
    mode: Literal["standard","quick"]
    names: list[str]=Field(default_factory=list,max_length=200)


@app.post("/api/start",status_code=202)
def start(req: Start):
    names=list(dict.fromkeys(n.strip() for n in req.names if n.strip()))
    if not req.id and not names:
        raise HTTPException(400,"请选择文件或填写竞赛名称")
    if any(not services.valid(n) for n in names):
        raise HTTPException(400,"每行请填写一个完整竞赛名称，长度为 3 至 160 字")
    if not slots.acquire(blocking=False):
        raise HTTPException(429,"解析队列已满，请稍后重试")
    key=req.id or secrets.token_hex(24)
    try:
        path=None
        if req.id:
            item=store.lookup(key)
            if not item or item["state"]!="uploaded":
                raise HTTPException(409,"文件已提交或不存在，请重新选择")
            path=store.UPLOADS/(key+item["ext"])
            with store.db() as con:
                if not con.execute("UPDATE jobs SET state='running', result='{}' WHERE id=? AND state='uploaded'",(key,)).rowcount:
                    raise HTTPException(409,"文件已提交")
        else:
            store.job(key,"running",{})
        stop=threading.Event()
        running[key]=stop
        task=app.state.executor.submit(services.process_job,key,path,req.mode,names,stop)
        def finish(_):
            running.pop(key,None)
            slots.release()
        task.add_done_callback(finish)
        return {"id":key}
    except Exception:
        slots.release()
        raise


running={}


@app.post("/api/jobs/{key}/stop")
def stop_job(key: str):
    event=running.get(key)
    if event:
        event.set()
    return {"ok":True}


@app.get("/api/jobs/{key}")
def fetch_job(key: str):
    item=store.lookup(key) if re.fullmatch("[a-f0-9]{48}",key) else None
    if item is None:
        raise HTTPException(404,"任务不存在")
    return item


class Search(BaseModel):
    name: str=Field(min_length=3,max_length=160)
    mode: Literal["standard","quick","wechat"]="standard"


@app.post("/api/search")
def search(req: Search):
    name=" ".join(req.name.split())
    if re.search(r"https?:|site:|[<>@]",name,re.I) or not re.search(
            r"赛|杯|挑战|奖|竞|论坛|设计|创新|contest|competition|challenge|olympiad|ICPC|MCM",name,re.I):
        raise HTTPException(400,"请核对竞赛名称")
    return services.search(name,req.mode)


app.mount("/",StaticFiles(directory=store.BASE/"docs",html=True),name="site")
