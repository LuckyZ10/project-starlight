"""Real FastAPI routes, DB and authentication; no provider calls or real accounts."""
import asyncio
import os
from pathlib import Path
import secrets
import sys
import tempfile
import unittest

from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine


class PilotHTTP(unittest.TestCase):
    def test_authenticated_publish_and_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["JWT_SECRET"] = secrets.token_hex(32)
            os.environ["STARLIGHT_PILOT"] = "1"
            os.environ["STARLIGHT_PILOT_DB"] = str(Path(tmp) / "pilot.sqlite")
            sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web" / "backend"))
            import database
            from main import app
            from routers.pilot import service
            service.cache_clear()
            old_engine, old_session = database.engine, database.async_session
            database.engine = create_async_engine("sqlite+aiosqlite:///" + str(Path(tmp) / "auth.sqlite"))
            database.async_session = async_sessionmaker(database.engine, expire_on_commit=False)
            try:
                with TestClient(app) as client:
                    def user(name):
                        r = client.post("/api/auth/register", json={"email":name+"@example.com","password":"fixture-password"})
                        self.assertEqual(r.status_code,200,r.text)
                        return {"Authorization":"Bearer "+r.json()["token"]}, r.json()["id"]

                    a,_ = user("learner")
                    editor,eid = user("editor")
                    os.environ["STARLIGHT_PILOT_REVIEWER_IDS"] = str(eid)
                    self.assertEqual(client.get("/api/pilot/state").status_code,401)
                    self.assertEqual(client.get("/api/pilot/reviews",headers=a).status_code,403)
                    url="/api/pilot"
                    self.assertEqual(client.get(url+"/state",headers=a).json()["version"],1)
                    data={"request_id":"practice-request-1","version":1,"node_id":"loops","question_id":"p1","choice":2}
                    self.assertEqual(client.post(url+"/answer",headers=a,json={**data,"correct":True}).status_code,422)
                    self.assertFalse(client.post(url+"/answer",headers=a,json=data).json()["node_completed"])
                    f=client.post(url+"/feedback",headers=a,json={"request_id":"feedback-request-1","version":1,"node_id":"loops","kind":"example","note":"用几行数据举例。"})
                    self.assertEqual(f.status_code,200,f.text)
                    item=f.json()["id"]
                    path=url+"/reviews/"+str(item)
                    self.assertEqual(client.post(path,headers=a,json={"decision":"reject","reason":"not authorized"}).status_code,403)
                    publish={"decision":"publish","reason":"Checked language docs","evidence":"For loops iterate over items.","source_url":"https://docs.python.org/3/tutorial/controlflow.html#for-statements","body":"逐个访问列表里的元素。"}
                    result=client.post(path,headers=editor,json=publish)
                    self.assertEqual(result.status_code,200,result.text)
                    self.assertEqual(result.json()["released_version"],2)
                    resumed=client.get(url+"/state",headers=a).json()
                    self.assertEqual((resumed["version"],resumed["latest"],resumed["completed"],resumed["active"]["phase"]),(1,2,0,"transfer"))
                    b,_=user("newlearner")
                    fresh=client.get(url+"/state",headers=b).json()
                    self.assertEqual((fresh["version"],fresh["active"]["body"]),(2,publish["body"]))
            finally:
                asyncio.run(database.engine.dispose())
                database.engine, database.async_session = old_engine, old_session
                service.cache_clear()
