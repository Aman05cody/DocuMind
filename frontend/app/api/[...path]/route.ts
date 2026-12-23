import {NextRequest} from "next/server";
export const runtime="nodejs";
async function forward(req:NextRequest,{params}:{params:Promise<{path:string[]}>}){
 const {path}=await params;
 const route=path.join("/");
 if(!/^(config|evaluation|auth\/(signup|login|logout)|(demo|private)\/(history|ask|documents(\/[a-f0-9-]{36}(\/(reprocess|download))?)?))$/.test(route))return Response.json({detail:"Unknown route"},{status:404});
 const headers=new Headers();
 for(const n of ["authorization","content-type","x-document-name"]) {const v=req.headers.get(n);if(v)headers.set(n,v);}
 const max=route.startsWith("auth/")?4096:route.endsWith("/ask")?32768:5*1024*1024;
 let body:Uint8Array<ArrayBuffer>|undefined;
 if(req.method==="POST"&&req.body){
  const reader=req.body.getReader();let size=0;const parts:Uint8Array[]=[];
  while(true){const {done,value}=await reader.read();if(done)break;size+=value.byteLength;if(size>max){await reader.cancel();return Response.json({detail:"Request too large"},{status:413});}parts.push(value);}
  body=new Uint8Array(size);let offset=0;for(const p of parts){body.set(p,offset);offset+=p.length;}
 }
 try{
  const upstream=await fetch((process.env.DOCUMIND_BACKEND_URL||"http://127.0.0.1:8000")+"/api/"+route,{method:req.method,headers,body,cache:"no-store",redirect:"error",signal:AbortSignal.timeout(60000)});
  if(upstream.status>=500&&!(upstream.headers.get("Content-Type")||"").includes("application/json"))return Response.json({detail:"Backend unavailable; a free instance may be starting. Try again shortly."},{status:503});
  const out=new Headers({"Content-Type":upstream.headers.get("Content-Type")||"application/json","Cache-Control":"no-store","X-Content-Type-Options":"nosniff"});
  for(const key of ["Content-Disposition","Retry-After"]){const value=upstream.headers.get(key);if(value)out.set(key,value);}
  return new Response(upstream.body,{status:upstream.status,headers:out});
 }catch{return Response.json({detail:"Workspace API unavailable. Start the FastAPI backend."},{status:503});}
}
export {forward as GET,forward as POST,forward as DELETE};
