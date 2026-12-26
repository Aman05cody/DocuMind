"use client";
import {useEffect,useState,FormEvent} from "react";
import Link from "next/link";
import {useRouter} from "next/navigation";
import {Layers,Eye,EyeOff,ArrowRight,ShieldCheck} from "lucide-react";
import {ThemeToggle} from "./theme-toggle";
import {accountReady,validateCredentials,readinessDelay,READINESS_WINDOW_MS} from "@/lib/auth-utils.mjs";

type Availability="checking"|"ready"|"unavailable";
export function AuthPage({signup=false}:{signup?:boolean}){
 const [email,setEmail]=useState(""),[password,setPassword]=useState(""),[show,setShow]=useState(false),[error,setError]=useState(""),[busy,setBusy]=useState(false);
 const [available,setAvailable]=useState<Availability>("checking"),[retry,setRetry]=useState(0),[elapsed,setElapsed]=useState(0),[touched,setTouched]=useState({email:false,password:false});
 const [createdEmail,setCreatedEmail]=useState("");
 const router=useRouter();
 const errors=validateCredentials(email,password,signup);
 useEffect(()=>{
  const controller=new AbortController(),started=Date.now();
  setAvailable("checking");setElapsed(0);
  const progress=setInterval(()=>setElapsed(Math.min(85,Math.floor((Date.now()-started)/1000))),1000);
  async function check(){
   let attempt=0,wakeRequested=false;
   while(!controller.signal.aborted&&Date.now()-started<READINESS_WINDOW_MS){
    const remaining=READINESS_WINDOW_MS-(Date.now()-started);
    try{
     const signal=AbortSignal.any([controller.signal,AbortSignal.timeout(Math.min(25000,remaining))]);
     const r=await fetch("/api/config",{cache:"no-store",signal});
     if(r.ok&&accountReady(await r.json())){
      if(!controller.signal.aborted)setAvailable("ready");
      clearInterval(progress);return;
     }
    }catch{}
    if(controller.signal.aborted)return;
    // One credential-free request to the ordinary public health endpoint can
    // initiate a Render cold start directly from the visitor's browser.
    // Never send account data, use it as an auth signal, or keep the service awake.
    if(!wakeRequested&&location.hostname==="documind-app-v2.vercel.app"){
      wakeRequested=true;
      void fetch("https://documind-api-cyx4.onrender.com/health",{mode:"no-cors",credentials:"omit",referrerPolicy:"no-referrer",cache:"no-store",signal:AbortSignal.any([controller.signal,AbortSignal.timeout(Math.min(60000,remaining))])}).catch(()=>{});
    }
    await new Promise<void>(resolve=>{
      const id=setTimeout(resolve,Math.min(readinessDelay(attempt++),Math.max(0,READINESS_WINDOW_MS-(Date.now()-started))));
      controller.signal.addEventListener("abort",()=>{clearTimeout(id);resolve()},{once:true});
    });
   }
   if(!controller.signal.aborted)setAvailable("unavailable");
   clearInterval(progress);
  }
  void check();return()=>{controller.abort();clearInterval(progress)};
 },[retry]);

 async function submit(e:FormEvent){
  e.preventDefault();setTouched({email:true,password:true});setError("");
  if(errors.email||errors.password||busy||available==="checking")return;
  setBusy(true);
  try{
   const normalized=email.trim().toLowerCase(),payload={method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({email:normalized,password})};
   if(signup&&createdEmail!==normalized){
    const r=await fetch("/api/auth/signup",payload);const d=await r.json().catch(()=>({}));
    if(!r.ok)throw Error(typeof d.detail==="string"?d.detail:"Unable to create account. Please try again.");
    setCreatedEmail(normalized);
   }
   const r=await fetch("/api/auth/login",payload);const d=await r.json().catch(()=>({}));
   if(!r.ok)throw Error(typeof d.detail==="string"?d.detail:"Unable to sign in. Please try again.");
   router.replace("/workspace");
  }catch(e){setError((e as Error).message)}finally{setBusy(false)}
 }
 return <div className="auth-layout">
  <div className="auth-aside"><Link href="/" className="landing-brand"><span className="logo"><Layers size={23}/></span> DocuMind</Link><div><ShieldCheck size={45}/><h1>Build your own<br/>knowledge workspace.</h1><p>Keep your documents organized, retrieve evidence, and ask grounded questions.</p></div><Link href="/">Back to home →</Link></div>
  <main className="auth-main"><div className="auth-card">
   <div className="legal-top"><Link href="/" className="muted">← Back to home</Link><ThemeToggle/></div>
   <h1>{signup?"Create your workspace":"Welcome back"}</h1>
   <p>{signup?"Create an account with an email and password.":"Sign in to open your document library."}</p>
   {available==="checking"&&<div className="readiness" role="status"><strong>{elapsed>3?"The service is starting up…":"Checking account service…"}</strong><p>Automatically checking for up to 85 seconds. You can fill in the form while we wait.</p><progress aria-label="Connection check time" value={elapsed} max={85}/><small>{elapsed}s elapsed</small></div>}
   {available==="unavailable"&&<div className="alert" role="status">The service is taking longer than expected to start. Your form is preserved. <button type="button" onClick={()=>setRetry(n=>n+1)}>Retry connection</button>{typeof window!=="undefined"&&location.hostname==="documind-app-v2.vercel.app"&&<> · <a href="https://documind-api-cyx4.onrender.com/health" target="_blank" rel="noopener noreferrer">Open backend status</a></>}</div>}
   <form noValidate onSubmit={submit}>
    <div><label htmlFor="auth-email">Email address</label><input id="auth-email" type="email" autoComplete="email" required value={email} onChange={e=>setEmail(e.target.value)} onBlur={()=>setTouched(t=>({...t,email:true}))} placeholder="you@example.com" aria-invalid={touched.email&&!!errors.email} aria-describedby={touched.email&&errors.email?"email-error":undefined}/>{touched.email&&errors.email&&<p className="field-error" id="email-error">{errors.email}</p>}</div>
    <div><label htmlFor="auth-password">Password</label><div className="password-field"><input id="auth-password" type={show?"text":"password"} value={password} required maxLength={128} autoComplete={signup?"new-password":"current-password"} onChange={e=>setPassword(e.target.value)} onBlur={()=>setTouched(t=>({...t,password:true}))} placeholder={signup?"At least 12 characters":"Your password"} aria-invalid={touched.password&&!!errors.password} aria-describedby={touched.password&&errors.password?"password-error":undefined}/><button type="button" aria-label={show?"Hide password":"Show password"} aria-pressed={show} onClick={()=>setShow(!show)}>{show?<EyeOff size={18}/>:<Eye size={18}/>}</button></div>{touched.password&&errors.password&&<p className="field-error" id="password-error">{errors.password}</p>}</div>
    {!signup&&<Link className="auth-inline-link" href="/forgot-password">Forgot password?</Link>}
    {signup&&<><small>Use a unique password. Email ownership verification and password reset are not configured.</small><small>By creating an account you agree to the <Link href="/terms">Terms</Link> and <Link href="/privacy">Privacy Policy</Link>.</small></>}
    {error&&<div className="alert" role="alert">{error}{createdEmail===email.trim().toLowerCase()&&" Your account was created; try signing in again."}</div>}
    <button type="submit" className="landing-primary" disabled={busy||available==="checking"}>{busy?"Please wait…":signup?"Create account":"Sign in"}<ArrowRight size={17}/></button>
   </form>
   <p>{signup?"Already have an account?":"New to DocuMind?"} <Link href={signup?"/login":"/signup"}>{signup?"Sign in":"Create account"}</Link></p>
   <Link href="/demo" className="auth-inline-link">Try the demo without an account →</Link>
  </div></main>
 </div>
}
