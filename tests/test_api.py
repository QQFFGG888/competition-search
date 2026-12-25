import io
import threading
import os
import json
import time
import unittest
import tempfile
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend.main import app
from backend import store, services


class AppTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for field,path in (("ROOT",Path(folder.name)),("UPLOADS",Path(folder.name)/"uploads")):
            p=patch.object(store,field,path)
            p.start()
            self.addCleanup(p.stop)
        p=patch.dict(os.environ,{"GLM_API_KEY":"test","YUANBAO_KEY":"test"})
        p.start()
        self.addCleanup(p.stop)
        self.client=TestClient(app)
        self.client.__enter__()
        self.addCleanup(self.client.__exit__,None,None,None)

    def upload(self,name,content):
        res=self.client.post("/api/upload",files={"file":(name,content)})
        self.assertEqual(res.status_code,202,res.text)
        key=res.json()["id"]
        self.assertEqual(self.client.get("/api/jobs/"+key).json()["state"],"uploaded")
        self.assertEqual(self.client.post("/api/start",json={"id":key,"mode":"wechat"}).status_code,422)
        self.assertEqual(self.client.post("/api/start",json={"id":key,"mode":"quick"}).status_code,202)
        self.assertEqual(self.client.post("/api/start",json={"id":key,"mode":"quick"}).status_code,409)
        for _ in range(130):
            data=self.client.get("/api/jobs/"+key).json()
            if data["state"]!="running":
                self.assertEqual(data["state"],"done",data)
                return data["rows"]
            time.sleep(.1)
        self.fail("timeout")

    @patch.object(services,"refine",side_effect=AssertionError("不应调用模型"))
    @patch.object(services,"search",side_effect=lambda name,mode:{"row":{"name":name}})
    def test_office(self,search,refine):
        from openpyxl import Workbook
        from docx import Document
        book=Workbook()
        book.active.append(["序号","竞赛名称"])
        book.active.append([1,"中国国际大学生创新大赛"])
        raw=io.BytesIO()
        book.save(raw)
        self.assertEqual(self.upload("x.xlsx",raw.getvalue()),[{"name":"中国国际大学生创新大赛"}])
        doc=Document()
        t=doc.add_table(rows=2,cols=1)
        t.cell(0,0).text="赛事名称"
        t.cell(1,0).text="全国大学生数学建模竞赛"
        raw=io.BytesIO()
        doc.save(raw)
        self.assertEqual(self.upload("x.docx",raw.getvalue()),[{"name":"全国大学生数学建模竞赛"}])

    def test_privacy(self):
        for p in ["/.env","/runtime/app.sqlite3","/api/jobs/missing","/backend/services.py"]:
            self.assertEqual(self.client.get(p).status_code,404)
        self.assertEqual(self.client.post("/api/upload",files={"file":("fake.pdf",b"oops")}).status_code,415)
        self.assertEqual(self.client.post("/api/search",headers={"origin":"https://example.org"},json={"name":"三创赛"}).status_code,403)

    def test_budget(self):
        with ThreadPoolExecutor(max_workers=8) as pool:
            calls=list(pool.map(store.consume,[store.today()]*225))
        self.assertEqual(sum(calls),200)
        self.assertEqual(store.remaining(),0)
        with patch.object(services,"post") as remote:
            self.assertEqual(self.client.post("/api/search",json={"name":"三创赛"}).status_code,429)
            remote.assert_not_called()
        with patch.object(store,"today",return_value="2099-01-01"):
            self.assertEqual(store.remaining(),200)

    def test_model(self):
        text="1 全国大学生数学建模竞赛 Ⅱ类 2271"
        returned={"rows":[{"name":"全国大学生数学建模竞赛","category":"Ⅱ类","code":"2271"},{"name":"虚构比赛"}]}
        with patch.object(services,"post",return_value={"choices":[{"message":{"content":json.dumps(returned)}}]}):
            self.assertEqual(services.refine(text),returned["rows"][:1])
        with patch.object(services,"local_process",return_value={"names":[],"text":text}),patch.object(services,"post",side_effect=services.ServiceError("HTTP 429")):
            services.process_job("sample",Path("fake.pdf"),"quick",[],threading.Event())
            self.assertEqual(store.lookup("sample")["state"],"error")
            self.assertIn("429",store.lookup("sample")["message"])

    def test_fallback(self):
        returned={"choices":[{"message":{"content":json.dumps({"rows":[{"name":"全国大学生数学建模竞赛"}]})}}]}
        with patch.object(services,"local_process",side_effect=[services.ServiceError("本地失败"),{"images":["ABC"]}]),patch.object(services,"post",return_value=returned) as model,patch.object(services,"search",return_value={"row":{"name":"全国大学生数学建模竞赛"}}) as search:
            services.process_job("sample",Path("fake.pdf"),"standard",[],threading.Event())
            self.assertEqual(store.lookup("sample")["completed"],1)
            self.assertEqual(model.call_args.args[2]["model"],"glm-5.3-flashx")
            self.assertEqual(model.call_args.args[2]["messages"][1]["content"][1]["type"],"image_url")
            search.assert_called_once_with("全国大学生数学建模竞赛","standard")

    def test_agent(self):
        name="全国大学生数学建模竞赛"
        quote="全国统一报名，参赛队报名时间：2026年5月1日至9月7日"
        page={"title":name+"校内通知","date":"2026-04-01","url":"https://school.edu.cn/a",
              "content":"本校报名时间：2026年4月1日至4月20日。"+quote+"。"}
        with patch.object(services,"ask_search_agent",return_value={"source":0,"quote":quote}) as ask:
            out=services.resolve(name,[page],"2026-12-01","standard")
            self.assertEqual((out["start"],out["end"]),("2026-05-01","2026-09-07"))
            self.assertIn(page["url"],out["sources"])
            self.assertIn("校内",ask.call_args.args[0])
            self.assertIn("参赛队",ask.call_args.args[0])
            self.assertEqual(services.resolve(name,[page],"2026-12-01","quick")["start"],"")
            ask.assert_called_once()
        for bad in ("本校报名时间：2026年4月1日至4月20日",quote.replace("5月","6月")):
            with patch.object(services,"ask_search_agent",return_value={"source":0,"quote":bad}):
                self.assertFalse(services.resolve(name,[page],"2026-12-01","standard").get("start"))
        with patch.object(services,"ask_search_agent",side_effect=services.ServiceError("429")):
            self.assertFalse(services.resolve(name,[page],"2026-12-01","standard").get("start"))

    def test_query_plan(self):
        q=services.rules(name="全国大学生数学建模竞赛",mode="standard",day="2026-12-01")
        self.assertEqual(len(q),5)
        self.assertIn("资格审查",q[0]["Query"])
        self.assertEqual(q[1]["Site"],"mcm.edu.cn")
        self.assertEqual(q[2]["Site"],"mp.weixin.qq.com")
        q=services.rules(name="全国大学生电子商务创新、创意及创业挑战赛",mode="quick",day="2026-12-01")
        self.assertEqual(len(q),1)
        self.assertIn("参赛队报名时间",q[0]["Query"])

    def test_empty_site(self):
        def reply(url,key,body,timeout):
            if body.get("Site"):
                return {"Response":{"RequestId":"test","Query":body["Query"],"Version":"v1"}}
            return {"Response":{"Pages":[]}}
        with patch.object(services,"post",side_effect=reply) as api:
            res=self.client.post("/api/search",json={"name":"全国大学生数学建模竞赛"})
            self.assertEqual(res.status_code,200)
            self.assertEqual(api.call_count,5)
        with patch.object(services,"post",return_value={"Response":{"Error":{"Code":"Denied"}}}):
            self.assertEqual(self.client.post("/api/search",json={"name":"三创赛"}).status_code,502)

    def test_search(self):
        year=int(store.today()[:4])
        name="全国大学生数学建模竞赛"
        def doc(y,m,domain="www.mcm.edu.cn",prefix=""):
            return json.dumps({"title":prefix+name,"date":f"{y}/02/01","url":f"https://{domain}/{y}",
                               "content":f"参赛队报名时间：{y}年{m}月1日09:00至{m}月15日18:00。"})
        docs=[doc(year,4,"x.edu.cn","校内选拔赛"),doc(year-1,12),doc(year-2,11),doc(year-3,1)]
        with patch.object(services,"post",return_value={"Response":{"Pages":docs}}) as api:
            data=self.client.post("/api/search",json={"name":name}).json()
            self.assertEqual(data["row"]["start"],f"{year-1}-12-01 09:00")
            self.assertEqual(len(data["row"]["months"]),2)
            self.assertTrue(data["row"]["past"])
            self.assertTrue(self.client.post("/api/search",json={"name":name}).json()["cached"])
            self.assertEqual(sum(c.args[0]==services.SEARCH_URL for c in api.call_args_list),5)
            self.assertLessEqual(sum(c.args[0]==services.GLM_URL for c in api.call_args_list),1)
            self.assertEqual(store.remaining(),195)
            self.assertTrue(any(c.args[2].get("Site")=="mp.weixin.qq.com" for c in api.call_args_list))


if __name__=="__main__":
    unittest.main()
