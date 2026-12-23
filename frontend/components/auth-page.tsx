"use client";
import {useEffect,useState,FormEvent} from "react";
import Link from "next/link";
import {useRouter} from "next/navigation";
import {Layers,Eye,EyeOff,ArrowRight,ShieldCheck} from "lucide-react";
export function AuthPage({signup=false}:{signup?:boolean}){
 const [email,setEmail]=useState(""),[password,setPassword]=useState(""),[show,setShow]=useState(false),[error,setError]=useState(""),[busy,setBusy]=useState(false),[available,setAvailable]=useState<boolean|null>(null),[retry,setRetry]=useState(0);
 const router=useRouter();
 useEffect(()=>{let cancelled=false;const controller=new AbortController();setAvailable(null);
  async function check(){for(let attempt=0;attempt<3;attempt++){try{
   const r=await fetch("/api/config",{cache:"no-store",signal:controller.signal});if(!r.ok)throw Error("Unavailable");const c=await r.json();
   if(c.private_configured===true&&c.auth_mode==="accounts"){if(!cancelled)setAvailable(true);return;}
  }catch{}if(cancelled)return;if(attempt<2)await new Promise(r=>setTimeout(r,3000*(attempt+1)));}
  if(!cancelled)setAvailable(false);}
  void check();return()=>{cancelled=true;controller.abort()};},[retry]);
 async function submit(e:FormEvent){e.preventDefault();setBusy(true);setError("");try{
  const payload={method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({email,password})};
  if(signup){const r=await fetch("/api/auth/signup",payload);const d=await r.json();if(!r.ok)throw Error(d.detail||"Signup unavailable");}
  const r=await fetch("/api/auth/login",payload);const d=await r.json();if(!r.ok)throw Error(d.detail||"Unable to sign in");router.replace("/workspace");
 }catch(e){setError((e as Error).message)}finally{setBusy(false)}}
 return <div className="auth-layout"><div className="auth-aside"><Link href="/" className="landing-brand"><span className="logo"><Layers size={23}/></span> DocuMind</Link><div><ShieldCheck size={45}/><h1>Build your own<br/>knowledge workspace.</h1><p>Keep your documents organized, retrieve evidence, and ask grounded questions.</p></div><Link href="/">{signup?"Back to home":"DocuMind home"} →</Link></div><main className="auth-main"><div className="auth-card"><Link href="/" className="muted">← Back to home</Link><h1>{signup?"Create your workspace":"Welcome back"}</h1><p>{signup?"Create an account with an email and password.":"Sign in to open your document library."}</p>{available===false&&<div className="alert" role="status">Account service is temporarily unavailable. The free backend may be waking up. <button type="button" onClick={()=>setRetry(n=>n+1)}>Retry connection</button></div>}{available===null&&<p role="status">Checking account service…</p>}<form onSubmit={submit}><label>Email address<input type="email" autoComplete="email" required value={email} onChange={e=>setEmail(e.target.value)} placeholder="you@example.com"/></label><label>Password<div className="password-field"><input type={show?"text":"password"} value={password} required minLength={signup?12:1} maxLength={128} autoComplete={signup?"new-password":"current-password"} onChange={e=>setPassword(e.target.value)} placeholder={signup?"At least 12 characters":"Your password"}/><button type="button" aria-label={show?"Hide password":"Show password"} onClick={()=>setShow(!show)}>{show?<EyeOff size={18}/>:<Eye size={18}/>}</button></div></label>{signup&&<small>Use a unique password. Email ownership verification and password reset are not configured in this release candidate.</small>}{error&&<div className="alert" role="alert">{error}</div>}<button type="submit" className="landing-primary" disabled={busy||available!==true}>{busy?"Please wait…":signup?"Create account":"Sign in"}<ArrowRight size={17}/></button></form><p>{signup?"Already have an account?":"New to DocuMind?"} <Link href={signup?"/login":"/signup"}>{signup?"Log in":"Create account"}</Link></p></div></main></div>
}
