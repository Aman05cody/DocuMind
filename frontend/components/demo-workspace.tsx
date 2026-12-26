"use client";
import {useState} from "react";
import Link from "next/link";
import {BookOpen,FileText,Search,ArrowUpRight,ChevronRight} from "lucide-react";
import {demoDocument,defaultQuestion,searchDemo} from "@/lib/demo-data.mjs";

export function DemoWorkspace({compact=false}:{compact?:boolean}) {
  const [query,setQuery]=useState(defaultQuestion);
  const [submitted,setSubmitted]=useState(defaultQuestion);
  const [result,setResult]=useState(()=>searchDemo(defaultQuestion));
  const [active,setActive]=useState<string|null>(null);
  return <div className={"demo-workspace "+(compact?"demo-compact":"")}>
    <div className="demo-top"><span><FileText size={18}/><strong>{demoDocument.name}</strong></span><small>Read-only · Fictional sample</small></div>
    {!compact&&<details className="demo-document"><summary><BookOpen size={16}/> Open sample document</summary>{demoDocument.sections.map(s=><section id={"document-"+s.id} key={s.id}><h3>{s.title}</h3><p>{s.text}</p></section>)}</details>}
    <form className="demo-query" onSubmit={e=>{e.preventDefault();setSubmitted(query.trim());setResult(searchDemo(query));setActive(null)}}>
      <label htmlFor={compact?"preview-query":"demo-query"}>Ask or search the sample</label>
      <div><input id={compact?"preview-query":"demo-query"} value={query} onChange={e=>setQuery(e.target.value)} maxLength={400} required placeholder="Search the sample document"/><button type="submit" className="landing-primary small" disabled={!query.trim()}><Search size={16}/> Retrieve</button></div>
    </form>
    <article className="demo-result" aria-live="polite">
      <p className="demo-question">{submitted}</p>
      <strong>{result.length?"Retrieved evidence":"No matching evidence"}</strong>
      <p className="demo-notice">{result.length?"Exact source passages, not an AI-generated answer.":"The sample does not contain enough matching evidence. Try another question."}</p>
      {result.slice(0,compact?1:3).map(s=><div key={s.id} className="demo-evidence"><button onClick={()=>setActive(active===s.id?null:s.id)} aria-expanded={active===s.id} className="demo-source"><span className="citation">{s.id}</span><strong>{s.title}</strong><ChevronRight size={17}/></button><p>{s.text}</p>{active===s.id&&<div className="demo-inspector"><strong>Source evidence · {demoDocument.name}</strong><p>{s.text}</p>{!compact&&<a href={"#document-"+s.id}>Locate in full document</a>}</div>}</div>)}
    </article>
    {compact?<Link className="preview-link" href="/demo">Open the live demo <ArrowUpRight size={16}/></Link>:<p className="demo-notice">The sample search runs in your browser. Nothing is uploaded, saved, or sent to Groq. <Link href="/signup">Create an account to use your own files.</Link></p>}
  </div>;
}
