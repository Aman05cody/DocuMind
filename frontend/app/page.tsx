"use client";
import Link from "next/link";
import {useState,useRef} from "react";
import {Layers,ArrowUpRight,FileText,Search,MessageSquare,ShieldCheck,Database,FileUp,GitBranch,ChevronRight} from "lucide-react";
import {ThemeToggle} from "@/components/theme-toggle";
import {DemoWorkspace} from "@/components/demo-workspace";
import VectorScene from "@/components/vector-scene";
import {StoryMotion} from "@/components/story-motion";
const steps=[
 {icon:FileUp,title:"Upload",text:"Import PDF, DOCX, TXT or Markdown into your document library."},
 {icon:Layers,title:"Extract & chunk",text:"Text is parsed into small, traceable passages with page and section metadata."},
 {icon:Search,title:"Retrieve",text:"Build a real MiniLM index for keyword, semantic and hybrid retrieval when available. Inspect the ranked passages."},
 {icon:MessageSquare,title:"Answer & cite",text:"In the private workspace, opt in to Groq-generated answers with cited passages. Inspect the exact evidence."}
];
export default function Landing(){
 const [step,setStep]=useState(0);
 const [sceneStep,setSceneStep]=useState(2);
 const tabs=useRef<(HTMLButtonElement|null)[]>([]);
 const Active=steps[step].icon;
 return <div className="landing cinematic">
  <StoryMotion/>
  <nav className="landing-nav"><Link href="/" className="landing-brand"><span className="logo"><Layers size={22}/></span> DocuMind</Link><div className="landing-links"><a href="#features">Features</a><a href="#how-it-works">How it works</a><Link href="/privacy">Privacy</Link></div><div className="landing-actions"><ThemeToggle/><Link href="/login">Sign in</Link></div></nav>
  <section className="landing-hero"><div className="landing-copy"><div className="landing-kicker"><span/> DOCUMENT INTELLIGENCE</div><h1>Unlock the meaning<br/>in every <em>document.</em></h1><p>Search by meaning, ask grounded questions and inspect the evidence. A private document intelligence workspace built around your own files.</p><div className="landing-buttons"><Link className="landing-primary" href="/signup">Get started <ArrowUpRight size={19}/></Link><Link className="landing-secondary" href="/demo">Try the demo <ChevronRight size={18}/></Link></div><div className="formats">{["PDF","DOCX","TXT","Markdown"].map(f=><span key={f}><FileText size={13}/>{f}</span>)}</div></div><VectorScene stage={sceneStep} onStage={setSceneStep}/></section>
  <section id="features" className="landing-section story-reveal"><div className="section-kicker">YOUR KNOWLEDGE, ORGANIZED</div><h2>Less searching.<br/>More finding.</h2><div className="feature-grid">{[{icon:Database,title:"Document library",text:"Parse files and retain page and section information for reliable inspection."},{icon:Search,title:"Search by meaning",text:"Keyword, neural semantic and hybrid retrieval rank your own indexed passages. Open the supporting evidence."},{icon:MessageSquare,title:"Grounded questions",text:"Groq-generated answers with source citations are enabled for private accounts when you opt in. The guest demo retrieves exact excerpts without AI generation."}].map(({icon:Icon,title,text})=><article key={title}><span><Icon size={23}/></span><h3>{title}</h3><p>{text}</p></article>)}</div></section>
  <section id="how-it-works" className="landing-section pipeline-section story-reveal"><div id="pipeline"><div className="section-kicker">HOW IT WORKS</div><h2>From file to evidence.</h2><p>Explore each step of the retrieval-augmented generation pipeline.</p><div className="story-track" aria-hidden="true"><span className="story-progress"/></div><div className="pipeline-tabs" role="tablist" aria-label="Document processing steps" aria-orientation="vertical">{steps.map(({icon:Icon,title},i)=><button role="tab" id={"step-"+i} aria-selected={i===step} aria-controls="step-panel" tabIndex={i===step?0:-1} ref={el=>{tabs.current[i]=el}} className={i===step?"active":""} key={title} onClick={()=>setStep(i)} onKeyDown={e=>{let next=i;if(e.key==="ArrowDown"||e.key==="ArrowRight")next=(i+1)%steps.length;else if(e.key==="ArrowUp"||e.key==="ArrowLeft")next=(i+steps.length-1)%steps.length;else if(e.key==="Home")next=0;else if(e.key==="End")next=steps.length-1;else return;e.preventDefault();setStep(next);tabs.current[next]?.focus()}}><Icon size={19}/>{title}<ChevronRight size={16}/></button>)}</div></div><div id="step-panel" className="pipeline-display" role="tabpanel" aria-labelledby={"step-"+step} tabIndex={0}><div className="pipeline-orbit"><Active size={52}/></div><h3>{steps[step].title}</h3><p>{steps[step].text}</p><div className="step-dots" aria-hidden="true">{steps.map((s,i)=><span key={s.title} className={i===step?"active":""}/>)}</div></div></section>
  <section className="landing-section demo-section story-reveal"><div><h2>See the evidence.</h2><p>Try a fictional, read-only guest example before creating your own private workspace.</p></div><div className="landing-preview"><div className="preview-toolbar"><span>Guest workspace</span><span>Fictional document</span></div><DemoWorkspace compact/></div></section>
  <section id="privacy" className="landing-section privacy-section"><ShieldCheck size={38}/><div><h2>Evidence and privacy by design.</h2><p>Your documents and conversations are associated with your account. Questions, selected excerpts, source names and opted-in prior questions are sent to Groq only when you choose to enable generation. Avoid uploading sensitive information.</p></div><Link className="landing-secondary" href="/privacy">Read privacy policy <ArrowUpRight size={16}/></Link></section>
  <footer className="landing-footer"><Link href="/" className="landing-brand"><Layers size={23}/> DocuMind</Link><span>© 2026 DocuMind. Document intelligence & knowledge retrieval.</span><div className="footer-links"><Link href="/privacy">Privacy</Link><Link href="/terms">Terms</Link><a href="https://github.com/Aman05cody/DocuMind" target="_blank" rel="noreferrer"><GitBranch size={17}/> GitHub</a></div></footer>
 </div>
}
