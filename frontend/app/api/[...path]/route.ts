import {NextRequest,NextResponse} from "next/server";
export const runtime="nodejs";
const SESSION="documind_session";
async function forward(req:NextRequest,{params}:{params:Promise<{path:string[]}>}){
 const {path}=await params,route=path.join("/");
 if(!/^(config|evaluation|auth\/(signup|login|logout|session)|private\/(history(\/[a-f0-9-]{36})?|ask|documents(\/[a-f0-9-]{36}(\/(reprocess|download|index))?)?))$/.test(route))return Response.json({detail:"Unknown route"},{status:404});
 // State changes made by browsers must be same-origin. Non-browser bearer clients are permitted without cookies.
 const session=req.cookies.get(SESSION)?.value,origin=req.headers.get("origin");
 let sameOrigin=false;
 if(origin){try{const incoming=new URL(origin);sameOrigin=incoming.host===req.headers.get("host")&&["http:","https:"].includes(incoming.protocol)&&req.headers.get("sec-fetch-site")!=="cross-site";}catch{}}
 if(req.method!=="GET"&&(session||origin)&&!sameOrigin)return Response.json({detail:"Cross-origin request rejected"},{status:403});
 const headers=new Headers();
 for(const n of ["authorization","content-type","x-document-name"]) {const v=req.headers.get(n);if(v)headers.set(n,v);}
 if(session&&(route.startsWith("private/")||route.startsWith("auth/"))&&!headers.has("authorization"))headers.set("Authorization","Bearer "+session);
 const max=route.startsWith("auth/")?4096:route.endsWith("/ask")?32768:route.includes("/history/")?2048:3*1024*1024;
 let body:Uint8Array<ArrayBuffer>|undefined;
 if(["POST","PATCH"].includes(req.method)&&req.body){
  const reader=req.body.getReader();let size=0;const parts:Uint8Array[]=[];
  while(true){const {done,value}=await reader.read();if(done)break;size+=value.byteLength;if(size>max){await reader.cancel();return Response.json({detail:"Request too large"},{status:413});}parts.push(value);}
  body=new Uint8Array(size);let offset=0;for(const p of parts){body.set(p,offset);offset+=p.length;}
 }
 try{
  const upstream=await fetch((process.env.DOCUMIND_BACKEND_URL||(process.env.VERCEL?"https://documind-api-cyx4.onrender.com":"http://127.0.0.1:8000")).replace(/\/$/,"")+"/api/"+route,{method:req.method,headers,body,cache:"no-store",redirect:"error",signal:AbortSignal.timeout(60000)});
  if(upstream.status>=500&&!(upstream.headers.get("Content-Type")||"").includes("application/json"))return Response.json({detail:"The service is starting up or temporarily unavailable. Please try again shortly."},{status:503});
  if(route==="auth/login"&&upstream.ok){
   const data=await upstream.json();if(typeof data.token!=="string")return Response.json({detail:"Invalid login response"},{status:502});
   const out=NextResponse.json({authenticated:true},{headers:{"Cache-Control":"no-store"}});
   out.cookies.set(SESSION,data.token,{httpOnly:true,secure:req.headers.get("x-forwarded-proto")==="https"||req.nextUrl.protocol==="https:",sameSite:"strict",maxAge:43200,path:"/"});
   return out;
  }
  const out=new NextResponse(upstream.body,{status:upstream.status,headers:{"Content-Type":upstream.headers.get("Content-Type")||"application/json","Cache-Control":"no-store","X-Content-Type-Options":"nosniff"}});
  for(const key of ["Content-Disposition","Retry-After"]){const value=upstream.headers.get(key);if(value)out.headers.set(key,value);}
  if((route==="auth/logout"&&upstream.ok)||(route==="auth/session"&&upstream.status===401))out.cookies.delete(SESSION);
  return out;
 }catch{return Response.json({detail:"Workspace API unavailable. Try again shortly."},{status:503});}
}
export {forward as GET,forward as POST,forward as DELETE,forward as PATCH};
