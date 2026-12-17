"use client";
import Link from "next/link";
import { version as appVersion } from "../../../package.json";
import { useEffect, useRef, useState } from "react";
import styles from "./pilot.module.css";

type Question = {id: string; prompt: string; code: string; options: string[]};
type Phase = "practice" | "transfer" | "diagnose" | "bridge" | "retry";
const phaseLabels: Record<Phase,string> = {practice:"引导练习",transfer:"独立作答",diagnose:"拆开看看",bridge:"补桥小课",retry:"回到原目标 · 独立新题"};
type Node = {id: string; title: string; objective: string; body?: string; hint?: string; phase: Phase; question: Question};
type State = {version: number; latest: number; completed: number; total: number; active: Node | null; can_review: boolean; nodes: {id: string; title: string}[]};
type Review = {id: number; version: number; node_id: string; kind: keyof typeof kinds; note: string; status: string; released_version?: number; baseline_body: string};
const kinds = {fact:"内容可能有误",explanation:"讲解不够清楚",example:"分享一个例子"};
const base = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
async function get<T>(path: string, data?: object): Promise<T> {
  const token = localStorage.getItem("starlight-token");
  if (!token) throw new Error("请先登录星光，再打开这门课。");
  const res = await fetch(base + "/api/pilot" + path, {
    method: data ? "POST" : "GET",
    headers: {Authorization: "Bearer " + token, "Content-Type":"application/json"},
    ...(data ? {body: JSON.stringify(data)} : {}),
    cache: "no-store",
  });
  if (!res.ok) {
    const d = await res.json().catch(() => ({}));
    throw new Error(typeof d.detail === "string" ? d.detail : "提交未完成，请检查内容后重试。");
  }
  return res.json();
}
export default function PilotPage() {
  const [state,setState] = useState<State>();
  const [view,setView] = useState<"today"|"lesson"|"review">("today");
  const [reviews,setReviews] = useState<Review[]>([]);
  const [notice,setNotice] = useState("");
  const [busy,setBusy] = useState(false);
  const [showHint,setShowHint] = useState(false);
  const [selected,setSelected] = useState<Review>();
  const [status,setStatus] = useState<"idle"|"loading">("loading");
  const pending = useRef(new Map<string,string>());
  const lock = useRef(false);
  const node = state?.active;
  function payload<T extends object>(args: T) {
    const key = JSON.stringify(args);
    if (!pending.current.has(key)) pending.current.set(key,crypto.randomUUID());
    return {key,data:{...args,request_id:pending.current.get(key)}};
  }
  async function action(fn:()=>Promise<void>) {
    if (lock.current) return;
    lock.current = true;
    setBusy(true);setNotice("");
    try { await fn(); } catch(e) {setNotice(e instanceof Error ? e.message : "没有完成，请稍后重试。");}
    finally {lock.current=false;setBusy(false);}
  }
  useEffect(() => {
    let present = true;
    get<State>("/state").then(s => { if(present) setState(s); })
      .catch(e => { if(present) setNotice(e.message); }).finally(() => { if(present) setStatus("idle"); });
    return () => { present=false; };
  },[]);
  return <div className={styles.surface}>
    <header className={styles.header}>
      <Link href="/" className={styles.brand}><span aria-hidden="true">✦</span> 星光学习机</Link>
      <span className={styles.kicker}>学习实验室</span>
    </header>
    <main className={styles.main}>
      <nav aria-label="试点导航" className={styles.tabs}>
        <button aria-current={view==="today"?"page":undefined} onClick={()=>{setView("today");setNotice("");}} disabled={busy}>今日学习</button>
        {state && <button aria-current={view==="lesson"?"page":undefined} onClick={()=>{setView("lesson");setNotice("");}} disabled={busy}>课内练习</button>}
        {state?.can_review && <button aria-current={view==="review"?"page":undefined} disabled={busy}
          onClick={()=>action(async()=>{setReviews(await get<Review[]>("/reviews"));setView("review");})}>贡献审核</button>}
      </nav>
      {notice && <p className={styles.notice} role="status">{notice}</p>}
      {status==="loading" && <p role="status">正在读你的学习位置…</p>}
      {!state && status==="idle" && <Link className={styles.primary} href="/login">去登录</Link>}
      {state && view==="today" && <>
        <div className={styles.hero}>
          <p className={styles.eyebrow}>PYTHON 基础 · V{state.version}</p>
          <h1>今天，把循环学会。</h1>
          <p>{node ? "从上次停下的位置接着学。先练习，再独立做一道新题。" : "两节课的独立题都已通过。"}</p>
          <button className={styles.primary} onClick={()=>setView("lesson")}>{node ? "继续学习 →" : "回看课程进度 →"}</button>
        </div>
        <section className={styles.card}>
          <h2>学习路线 <small>{state.completed} / {state.total} 已掌握</small></h2>
          <ol className={styles.path}>{state.nodes.map((n,i)=><li key={n.id}>
            <span>{String(i+1).padStart(2,"0")}　{n.title}</span><strong>{i<state.completed?"已掌握":i===state.completed?"进行中":"未解锁"}</strong>
          </li>)}</ol>
          {state.latest>state.version && <p className={styles.muted}>V{state.latest} 已发布。你的 V{state.version} 位置和成绩保持不变。</p>}
        </section>
      </>}
      {state && view==="lesson" && (!node ? <div className={styles.card}><h1>本课已完成</h1><p>你已独立答对两节的迁移题。</p></div> :
        <section className={styles.card}>
          <p className={styles.eyebrow}>V{state.version} / 第 {state.completed+1} 节 / {phaseLabels[node.phase]}</p>
          <h1>{node.title}</h1><p className={styles.muted}>{node.objective}</p>
          {node.body && <p>{node.body}</p>}
          <h2>{node.question.prompt}</h2><pre className={styles.code}><code>{node.question.code}</code></pre>
          <div className={styles.options}>{node.question.options.map((opt,i)=>
            <button key={opt} disabled={busy} onClick={()=>action(async()=>{
              const a=payload({version:state.version,node_id:node.id,question_id:node.question.id,choice:i});
              const result=await get<{correct:boolean;node_completed:boolean;next_phase:Phase}>("/answer",a.data);
              if(result.correct || result.next_phase !== node.phase) {
                setState(await get<State>("/state"));setShowHint(false);
              }
              pending.current.delete(a.key);
              if(result.node_completed) setNotice("独立作答通过。下一节已解锁（若有）。");
              else if(result.next_phase === "diagnose") setNotice("先只看循环中的一步。");
              else if(result.next_phase === "bridge" && node.phase === "diagnose") setNotice("用一个小例子看变量是怎么接着上一轮的。");
              else if(result.next_phase === "retry" && node.phase !== "retry") setNotice("现在回到同一个目标，换道题独立试试。");
              else if(result.correct) setNotice("练习正确。现在试试没有提示的新题。");
              else setNotice("还不对。逐行想一下，再试一次。");
            })}>{opt}</button>)}</div>
          {node.hint && <div><button className={styles.subtle} onClick={()=>setShowHint(!showHint)} aria-expanded={showHint}>导师提示</button>{showHint && <p>{node.hint}</p>}</div>}
          <details className={styles.details} key={node.id}>
            <summary>分享一个例子，或反馈这节课</summary>
            <form onSubmit={e=>{
              e.preventDefault();const form=e.currentTarget;const values=new FormData(form);
              void action(async()=>{
                const a=payload({version:state.version,node_id:node.id,kind:values.get("kind"),note:String(values.get("note")||"").trim()});
                await get("/feedback",a.data);pending.current.delete(a.key);form.reset();
                setNotice("反馈已进入待审队列。只提交了你填写的内容，原课程未改动。");
              });
            }}>
              <label>反馈类型<select name="kind">{Object.entries(kinds).map(([key,label])=><option key={key} value={key}>{label}</option>)}</select></label>
              <label>说明<textarea name="note" required maxLength={1200} minLength={3} rows={3} placeholder="只写你愿意分享的内容；不要填个人信息。"/></label>
              <button className={styles.primary} disabled={busy}>提交审核</button>
            </form>
          </details>
        </section>)}
      {view==="review" && state?.can_review && <section className={styles.card}>
        <h1>贡献审核</h1><p className={styles.muted}>意见不是证据。核对资料后，另写讲解；发布不会覆盖旧版。</p>
        {reviews.length===0 && <p>暂无反馈。</p>}
        <div className={styles.path}>{reviews.map(r=><button className={styles.row} key={r.id} onClick={()=>setSelected(r)}>
          <span>#{r.id} · V{r.version} / {r.node_id} · {kinds[r.kind]}</span><strong>{r.status==="pending"?"待审":r.status==="published"?"已发布":"未采纳"}</strong>
        </button>)}</div>
        {selected && <div className={styles.details}>
          <h2>原反馈 #{selected.id}</h2><blockquote>{selected.note}</blockquote><p className={styles.muted}>V{selected.version} 现有讲解</p><blockquote>{selected.baseline_body}</blockquote>
          {selected.status==="pending" && <form key={selected.id} onSubmit={e=>{
            e.preventDefault();const f=new FormData(e.currentTarget);
            void action(async()=>{
              const d=await get<{released_version:number|null}>("/reviews/"+selected.id,Object.fromEntries(f.entries()));
              setReviews(await get<Review[]>("/reviews"));setSelected(undefined);
              setState(await get<State>("/state"));
              setNotice(d.released_version ? "已发布 V"+d.released_version+"；旧版和旧进度均保留。" : "已记录未采纳。");
            });
          }}>
            <label>决定<select name="decision"><option value="publish">发布讲解修订</option><option value="reject">不采纳</option></select></label>
            <label>证据出处（发布必填）<input name="source_url" type="url" maxLength={1000} placeholder="https://…"/></label>
            <label>核对结论<textarea name="evidence" rows={2} maxLength={1000} placeholder="原始资料、对应版本和核对结果"/></label>
            <label>审核理由<input name="reason" required minLength={4} maxLength={1200}/></label>
            <label>修订后的讲解（发布必填）<textarea name="body" rows={4} maxLength={3000}/></label>
            <button className={styles.primary} disabled={busy}>确认审核决定</button>
          </form>}
        </div>}
      </section>}
      <footer className={styles.muted}><small>星光 App {appVersion}</small></footer>
    </main>
  </div>;
}
