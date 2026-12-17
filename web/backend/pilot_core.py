"""Version-pinned pilot; deterministic assessment, immutable releases."""
import hashlib
import json
import sqlite3
from contextlib import contextmanager

V1 = {
    "nodes": [
        {"id":"loops","title":"用 for 逐项处理","objective":"预测循环体对列表各元素的作用",
         "body":"for 会依次取出列表中的每个元素。循环体每取到一个元素就执行一次。",
         "practice":["p1","print 会执行几次？","for x in [2, 4, 6]:\n    print(x)",["1 次","2 次","3 次"],2],
         "transfer":["t1","换个情境：total 最后是多少？","total = 0\nfor price in [3, 5]:\n    total = total + price",["3","5","8"],2],
         "hint":"每一轮只取一个元素。变量会保留上一轮更新后的值。"},
        {"id":"totals","title":"用循环累计数量","objective":"预测带条件的计数结果",
         "body":"计数变量从 0 开始。只有条件成立时，才把计数加 1。",
         "practice":["p2","count 最后是多少？","count = 0\nfor x in [1, 4, 8]:\n    if x > 3:\n        count += 1",["1","2","3"],1],
         "transfer":["t2","哪一个是最终的 count？","count = 0\nfor temperature in [19, 21, 22, 18]:\n    if temperature < 20:\n        count += 1",["1","2","4"],1],
         "hint":"逐个检查条件；条件不成立时，跳过加 1。"}
    ]
}

# Versioned personal support: never copied into a course snapshot.
LOOP_SUPPORT = {
    "id": "loop-state@1",
    "diagnose": ["loop-d1", "第 2 次执行加法前，total 是多少？",
                 "total = 0\nfor price in [4, 7]:\n    total = total + price",
                 ["0","4","7"], 1],
    "bridge": ["loop-b1", "第 2 轮开始前，count 是多少？",
               "count = 0\nfor x in [6, 2]:\n    count = count + x",
               ["0","6","2"], 1],
    "retry": ["loop-t2", "换个例子：items 最后是多少？",
              "items = 1\nfor shipment in [2, 4]:\n    items = items + shipment",
              ["6","7","4"], 1],
    "body": "循环体更新的是同一个变量。用 total = 0、价格 [4, 7] 来看：第 1 轮从 0 加到 4；第 2 轮不是从 0 开始，而是从 4 加到 11。现在换一个列表，试着找出进入第二轮时的值。",
}

class Conflict(ValueError):
    pass

class Missing(LookupError):
    pass

class Pilot:
    def __init__(self, path):
        self.path = path

    @contextmanager
    def tx(self):
        db = sqlite3.connect(self.path, timeout=8)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def init(self):
        with self.tx() as db:
            for sql in (
                "CREATE TABLE IF NOT EXISTS releases (version INTEGER PRIMARY KEY, parent INTEGER REFERENCES releases(version), content TEXT NOT NULL)",
                "CREATE TABLE IF NOT EXISTS enrollments (learner INTEGER PRIMARY KEY, version INTEGER NOT NULL REFERENCES releases(version), node_index INTEGER NOT NULL DEFAULT 0, stage INTEGER NOT NULL DEFAULT 0)",
                "CREATE TABLE IF NOT EXISTS support (learner INTEGER NOT NULL, version INTEGER NOT NULL REFERENCES releases(version), node_id TEXT NOT NULL, card TEXT NOT NULL, phase TEXT NOT NULL, PRIMARY KEY (learner, version, node_id))",
                "CREATE TABLE IF NOT EXISTS attempts (learner INTEGER, request_id TEXT, fingerprint TEXT NOT NULL, result TEXT NOT NULL, PRIMARY KEY (learner, request_id))",
                "CREATE TABLE IF NOT EXISTS feedback (id INTEGER PRIMARY KEY, learner INTEGER NOT NULL, request_id TEXT NOT NULL, version INTEGER NOT NULL REFERENCES releases(version), node_id TEXT NOT NULL, kind TEXT NOT NULL, note TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending', evidence TEXT, reason TEXT, reviewer INTEGER, released_version INTEGER REFERENCES releases(version), UNIQUE(learner, request_id))",
            ):
                db.execute(sql)
            db.execute("INSERT OR IGNORE INTO releases VALUES(1,NULL,?)",(json.dumps(V1,ensure_ascii=False),))

    def _state(self, db, learner):
        db.execute("INSERT OR IGNORE INTO enrollments(learner,version) SELECT ?,MAX(version) FROM releases",(learner,))
        row = db.execute("SELECT * FROM enrollments WHERE learner=?",(learner,)).fetchone()
        release = db.execute("SELECT content FROM releases WHERE version=?",(row["version"],)).fetchone()
        return row, json.loads(release["content"])["nodes"]

    @staticmethod
    def _current(row, nodes):
        index = row["node_index"]
        return nodes[index] if index < len(nodes) else None

    @staticmethod
    def _support_phase(db, row, node):
        if node["id"] != "loops" or row["stage"] != 1:
            return None
        support = db.execute(
            "SELECT phase FROM support WHERE learner=? AND version=? AND node_id=?",
            (row["learner"], row["version"], node["id"]),
        ).fetchone()
        return support["phase"] if support else None

    @staticmethod
    def _save_support(db, row, node, phase):
        db.execute(
            "INSERT INTO support VALUES(?,?,?,?,?) ON CONFLICT(learner,version,node_id) DO UPDATE SET phase=excluded.phase",
            (row["learner"], row["version"], node["id"], LOOP_SUPPORT["id"], phase),
        )

    @classmethod
    def _question(cls, db, row, node):
        phase = cls._support_phase(db, row, node)
        if phase in ("diagnose", "bridge", "retry"):
            return phase, LOOP_SUPPORT[phase]
        phase = "practice" if row["stage"] == 0 else "transfer"
        return phase, node[phase]

    def view(self, learner):
        with self.tx() as db:
            row, nodes = self._state(db, learner)
            node = self._current(row,nodes)
            active = None
            if node:
                phase,q = self._question(db,row,node)
                active = {k:node[k] for k in ("id","title","objective")}
                active.update(question=dict(zip(("id","prompt","code","options"),q[:4])), phase=phase)
                if phase == "practice":
                    active.update(body=node["body"], hint=node["hint"])
                elif phase == "bridge":
                    active.update(body=LOOP_SUPPORT["body"], support_card=LOOP_SUPPORT["id"])
            return {"version":row["version"],"latest":db.execute("SELECT MAX(version) FROM releases").fetchone()[0],
                    "completed":row["node_index"],"total":len(nodes),"active":active,
                    "nodes":[{"id":n["id"],"title":n["title"]} for n in nodes]}

    def answer(self, learner, req, version, node_id, question_id, choice):
        key = hashlib.sha256(json.dumps([version,node_id,question_id,choice]).encode()).hexdigest()
        with self.tx() as db:
            prev = db.execute("SELECT fingerprint,result FROM attempts WHERE learner=? AND request_id=?",(learner,req)).fetchone()
            if prev:
                if prev["fingerprint"] != key:
                    raise Conflict("提交编号已用于不同的作答。")
                return json.loads(prev["result"])
            row,nodes = self._state(db,learner)
            node = self._current(row,nodes)
            if not node or row["version"] != version or node["id"] != node_id:
                raise Conflict("课程位置已更新，请刷新。")
            phase,q = self._question(db,row,node)
            if q[0] != question_id:
                raise Conflict("题目已更新，请刷新。")
            correct = q[4] == choice
            next_phase = phase
            completed = False
            if correct and phase == "practice":
                db.execute("UPDATE enrollments SET stage=1 WHERE learner=?",(learner,))
                next_phase = "transfer"
            elif phase == "diagnose":
                # A wrong answer to the original question only triggers a brief check.
                # The check, not the first failure, selects the support card.
                next_phase = "retry" if correct else "bridge"
                self._save_support(db,row,node,next_phase)
            elif phase == "bridge" and correct:
                next_phase = "retry"
                self._save_support(db,row,node,next_phase)
            elif phase in ("transfer","retry") and correct:
                if phase == "retry":
                    self._save_support(db,row,node,"done")
                db.execute("UPDATE enrollments SET stage=0,node_index=node_index+1 WHERE learner=?",(learner,))
                completed = True
                next_phase = "practice"
            elif phase == "transfer" and node_id == "loops":
                next_phase = "diagnose"
                self._save_support(db,row,node,next_phase)
            result = {"correct":correct,"node_completed":completed,"next_phase":next_phase}
            db.execute("INSERT INTO attempts VALUES(?,?,?,?)",(learner,req,key,json.dumps(result)))
            return result

    def submit(self, learner, req, version, node_id, kind, note):
        with self.tx() as db:
            prev = db.execute("SELECT * FROM feedback WHERE learner=? AND request_id=?",(learner,req)).fetchone()
            if prev:
                if tuple(prev[k] for k in ("version","node_id","kind","note")) != (version,node_id,kind,note):
                    raise Conflict("提交编号已用于不同的反馈。")
                return {"id":prev["id"]}
            row,nodes = self._state(db,learner)
            visible = nodes[:row["node_index"]+1]
            if row["version"] != version or node_id not in {n["id"] for n in visible}:
                raise Conflict("只能分享你当前版本中已经打开的课程。")
            cur = db.execute("INSERT INTO feedback(learner,request_id,version,node_id,kind,note) VALUES(?,?,?,?,?,?)",
                             (learner,req,version,node_id,kind,note))
            return {"id":cur.lastrowid}

    def inbox(self):
        with self.tx() as db:
            items = []
            for row in db.execute(
                "SELECT f.id,f.version,f.node_id,f.kind,f.note,f.status,f.reason,f.evidence,f.released_version,r.content FROM feedback f JOIN releases r ON r.version=f.version ORDER BY f.id DESC LIMIT 100"
            ):
                item = dict(row)
                nodes = json.loads(item.pop("content"))["nodes"]
                item["baseline_body"] = next(n["body"] for n in nodes if n["id"] == item["node_id"])
                items.append(item)
            return items

    def review(self, feedback_id, reviewer, decision, reason, evidence, body=""):
        with self.tx() as db:
            item = db.execute("SELECT * FROM feedback WHERE id=?",(feedback_id,)).fetchone()
            if not item:
                raise Missing("找不到反馈。")
            if item["learner"] == reviewer:
                raise Conflict("不能审核自己的贡献。")
            if item["status"] != "pending":
                raise Conflict("该反馈已处理。")
            if decision == "publish" and (not evidence.strip() or not body.strip()):
                raise ValueError("发布需要证据摘要和编辑后的讲解。")
            new = None
            if decision == "publish":
                latest = db.execute("SELECT * FROM releases ORDER BY version DESC LIMIT 1").fetchone()
                if item["version"] != latest["version"]:
                    raise Conflict("这条反馈针对旧版，须先对照最新版再另提改动。")
                content = json.loads(latest["content"])
                node = next(n for n in content["nodes"] if n["id"] == item["node_id"])
                if body.strip() == node["body"]:
                    raise ValueError("讲解没有变化。")
                node["body"] = body.strip()
                new = latest["version"]+1
                db.execute("INSERT INTO releases VALUES(?,?,?)",(new,latest["version"],json.dumps(content,ensure_ascii=False)))
            db.execute("UPDATE feedback SET status=?,reason=?,evidence=?,reviewer=?,released_version=? WHERE id=?",
                       ("published" if new else "rejected",reason,evidence,reviewer,new,feedback_id))
            return {"released_version":new}
