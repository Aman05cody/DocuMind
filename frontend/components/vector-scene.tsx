"use client";
import {useEffect,useRef,useState} from "react";
import type {WebGLRenderer} from "three";
import {graphicsEligible} from "@/lib/graphics-policy.mjs";

// An original illustrative projection, never actual account embeddings or documents.
const labels=["Document","Passages","Semantic space","Source evidence"];
const count=216;
// Stable deterministic coordinates for the no-WebGL visual; not derived from documents.
function fallbackPoint(i:number,stage:number){
 const g=i%3,rand=(n:number)=>{const v=Math.sin((n+7)*127.1+311.7)*43758.5453;return v-Math.floor(v)};
 const theta=rand(i*3)*Math.PI*2,r=Math.sqrt(rand(i*3+1));
 const centers=[[31,33],[72,37],[56,70]],center=centers[g];
 const palettes=["#a48aff","#53e7d4","#ffc778"];
 if(stage===0)return {left:`${18+(i%12)*2.05}%`,top:`${28+Math.floor(i/12)*8}%`,background:palettes[g],opacity:.16};
 if(stage===1)return {left:`${24+g*26+(rand(i*3)-.5)*16}%`,top:`${24+rand(i*3+2)*53}%`,background:palettes[g],opacity:.8};
 return {left:`${center[0]+Math.cos(theta)*r*12}%`,top:`${center[1]+Math.sin(theta)*r*13}%`,background:palettes[g],opacity:stage===3&&g!==1?.32:.9,transform:`scale(${.75+rand(i*3+2)*.8})`};
}
function eligible(){
 const hints=navigator as Navigator & {deviceMemory?:number;connection?:{saveData?:boolean}};
 return graphicsEligible({reducedMotion:matchMedia("(prefers-reduced-motion: reduce)").matches,saveData:hints.connection?.saveData,cores:navigator.hardwareConcurrency,memory:hints.deviceMemory});
}
export default function VectorScene({stage,onStage}:{stage:number;onStage:(stage:number)=>void}){
 const host=useRef<HTMLDivElement>(null),sceneHost=useRef<HTMLDivElement>(null),stageRef=useRef(stage);
 const [active,setActive]=useState(false),[ready,setReady]=useState(false);
 useEffect(()=>{stageRef.current=stage},[stage]);
 useEffect(()=>{
  if(!host.current)return;
  const motion=matchMedia("(prefers-reduced-motion: reduce)");
  let observer:IntersectionObserver|undefined;
  const update=()=>{observer?.disconnect();if(!eligible()){setActive(false);setReady(false);return}
   observer=new IntersectionObserver(entries=>{if(entries.some(e=>e.isIntersecting)){setActive(true);observer?.disconnect()}},{rootMargin:"100px"});
   if(host.current)observer.observe(host.current);
  };
  update();motion.addEventListener("change",update);
  return()=>{observer?.disconnect();motion.removeEventListener("change",update)};
 },[]);
 useEffect(()=>{
  if(!active||!sceneHost.current)return;
  let cancelled=false,cleanup=()=>{};
  const mount=sceneHost.current;
  const begin=async()=>{
   const T=await import("three"); if(cancelled)return;
   let renderer:WebGLRenderer;
   try{
    // Probe the actual context once; unavailable WebGL stays on the existing illustration.
    const canvas=document.createElement("canvas");
    const context=canvas.getContext("webgl2",{alpha:true,antialias:true,powerPreference:"low-power"});
    if(!context)return;
    renderer=new T.WebGLRenderer({canvas,context,alpha:true,antialias:true,powerPreference:"low-power"});
   }catch{return}
   if(cancelled){renderer.dispose();return}
   renderer.setPixelRatio(Math.min(devicePixelRatio,1.5));renderer.setClearColor(0x081225,0);renderer.outputColorSpace=T.SRGBColorSpace;
   const scene=new T.Scene(),camera=new T.PerspectiveCamera(42,1,.1,60);camera.position.set(0,0,10.2);
   const world=new T.Group();scene.add(world);
   const disposable:Array<{dispose:()=>void}>=[];
   const addLine=(pts:number[],color:number,opacity=.38)=>{const geo=new T.BufferGeometry();geo.setAttribute("position",new T.Float32BufferAttribute(pts,3));const mat=new T.LineBasicMaterial({color,transparent:true,opacity});disposable.push(geo,mat);const line=new T.LineSegments(geo,mat);world.add(line);return line;};
   // Ground plane and orthogonal coordinate frame communicate dimensionality.
   const grid=new T.GridHelper(11,22,0x514485,0x252b4b);grid.position.y=-2.05;grid.material.transparent=true;grid.material.opacity=.24;world.add(grid);disposable.push(grid.geometry,grid.material);
   const frame=addLine([-4,-1.75,0,4,-1.75,0, -4,-1.75,0,-4,1.75,0, -4,-1.75,0,-4,-1.75,-2.2],0x8ca9dc,.38);
   const docs=new T.Group();world.add(docs);
   for(let j=0;j<3;j++){
    const geo=new T.PlaneGeometry(1.9,2.7),mat=new T.MeshBasicMaterial({color:j===2?0x171b43:0x293052,transparent:true,opacity:j===2?.92:.45,side:T.DoubleSide});disposable.push(geo,mat);const sheet=new T.Mesh(geo,mat);sheet.position.set(-2.0+.17*j,.1+.12*j,-.12*j);sheet.rotation.z=.07*(j-1);docs.add(sheet);
    const edge=new T.EdgesGeometry(geo),em=new T.LineBasicMaterial({color:j===2?0xb9acff:0x8278b6,transparent:true,opacity:.65});disposable.push(edge,em);sheet.add(new T.LineSegments(edge,em));
    if(j===2){for(let row=0;row<9;row++){const len= .75+((row*13)%7)*.11;const lineGeo=new T.BufferGeometry().setFromPoints([new T.Vector3(-.72,1.03-row*.23,.015),new T.Vector3(-.72+len,1.03-row*.23,.015)]);const lm=new T.LineBasicMaterial({color:row===0?0xc5b7ff:0x8996ca,transparent:true,opacity:row===0?.95:.55});sheet.add(new T.LineSegments(lineGeo,lm));disposable.push(lineGeo,lm)}}
   }
   const pos=new Float32Array(count*3),color=new Float32Array(count*3);const starts=new Float32Array(count*3),chunks=new Float32Array(count*3),vectors=new Float32Array(count*3),evidence=new Float32Array(count*3);
   const colors=[new T.Color(0x9b8aff),new T.Color(0x4ce7d3),new T.Color(0xf9bd76)];
   const rand=(i:number)=>{const x=Math.sin((i+13)*127.1+311.7)*43758.5453;return x-Math.floor(x)};
   for(let i=0;i<count;i++){
    const k=i*3,g=i%3,row=Math.floor(i/24),col=i%24;const palette=colors[g];color.set([palette.r,palette.g,palette.b],k);
    starts.set([-2.26+col*.061,1.04-row*.25,.34],k);
    chunks.set([-1.75+g*1.55+(rand(k)-.5)*.9,.25+(rand(k+1)-.5)*1.8,(rand(k+2)-.5)*.25],k);
    const theta=rand(k)*Math.PI*2,phi=Math.acos(2*rand(k+1)-1),radius=Math.pow(rand(k+2),.42)*.96;
    const centers=[[-1.3,.66,.65],[1.65,1.0,-.5],[1.0,-.9,.7]];
    vectors.set([centers[g][0]+radius*Math.sin(phi)*Math.cos(theta),centers[g][1]+radius*Math.cos(phi),centers[g][2]+radius*Math.sin(phi)*Math.sin(theta)],k);
    evidence.set(g===1?[1.65+(rand(k)-.5)*1.25,.5+(rand(k+1)-.5)*.85,(rand(k+2)-.5)*.3]:[vectors[k]-.55,vectors[k+1]-.2,vectors[k+2]],k);
   }
   pos.set(starts);const geo=new T.BufferGeometry();geo.setAttribute("position",new T.BufferAttribute(pos,3));geo.setAttribute("color",new T.BufferAttribute(color,3));
   const textureCanvas=document.createElement("canvas");textureCanvas.width=textureCanvas.height=32;const ctx=textureCanvas.getContext("2d");if(ctx){const gradient=ctx.createRadialGradient(16,16,0,16,16,16);gradient.addColorStop(0,"rgba(255,255,255,1)");gradient.addColorStop(.18,"rgba(255,255,255,.95)");gradient.addColorStop(.5,"rgba(255,255,255,.21)");gradient.addColorStop(1,"rgba(255,255,255,0)");ctx.fillStyle=gradient;ctx.fillRect(0,0,32,32)}
   const tex=new T.CanvasTexture(textureCanvas),mat=new T.PointsMaterial({size:.105,vertexColors:true,map:tex,transparent:true,depthWrite:false,blending:T.AdditiveBlending});const particles=new T.Points(geo,mat);world.add(particles);disposable.push(geo,tex,mat);
   const targets=[starts,chunks,vectors,evidence];const query=new T.Mesh(new T.SphereGeometry(.12,16,12),new T.MeshBasicMaterial({color:0xffffff}));query.position.set(1.7,.55,.22);world.add(query);disposable.push(query.geometry,query.material);query.visible=false;
   const ray=addLine([1.7,.55,.22,1.65,1.0,-.5,1.7,.55,.22,1.0,-.9,.7,1.7,.55,.22,-1.3,.66,.65],0x71f4da,.6);ray.visible=false;
   mount.appendChild(renderer.domElement);renderer.domElement.setAttribute("aria-hidden","true");
   let raf=0,visible=true,width=0,height=0,pointerX=0,pointerY=0,last=0;const resize=()=>{const rect=mount.getBoundingClientRect();width=Math.max(1,rect.width);height=Math.max(1,rect.height);renderer.setSize(width,height,false);camera.aspect=width/height;camera.position.z=camera.aspect<1.15?13.3:10.2;camera.updateProjectionMatrix()};
   const ro=new ResizeObserver(resize);ro.observe(mount);resize();
   const updatePointer=(e:PointerEvent)=>{if(e.pointerType==="touch"&&e.buttons===0)return;const r=mount.getBoundingClientRect();pointerX=((e.clientX-r.left)/r.width-.5)*.75;pointerY=((e.clientY-r.top)/r.height-.5)*.42;};
   const resetPointer=()=>{pointerX=0;pointerY=0;};mount.addEventListener("pointermove",updatePointer,{passive:true});mount.addEventListener("pointerleave",resetPointer);
   const draw=(now:number)=>{raf=0;if(cancelled||!visible||document.hidden)return;const dt=Math.min((now-(last||now))/1000,.05);last=now;const activeStage=stageRef.current;const target=targets[activeStage]||starts;const ease=1-Math.exp(-dt*4.5);for(let i=0;i<pos.length;i++)pos[i]+=(target[i]-pos[i])*ease;geo.attributes.position.needsUpdate=true;docs.scale.lerp(new T.Vector3(activeStage===0?1:.001,activeStage===0?1:.001,activeStage===0?1:.001),ease);frame.visible=activeStage>=2;query.visible=activeStage===3;ray.visible=activeStage===3;world.rotation.y+=(pointerX+Math.sin(now*.00038)*.08-world.rotation.y)*.045;world.rotation.x+=(-pointerY-world.rotation.x)*.045;renderer.render(scene,camera);raf=requestAnimationFrame(draw)};
   const start=()=>{if(!raf&&!cancelled&&visible&&!document.hidden){last=0;raf=requestAnimationFrame(draw)}};const stop=()=>{if(raf)cancelAnimationFrame(raf);raf=0};const visibility=()=>{if(document.hidden)stop();else start()};const io=new IntersectionObserver(entries=>{visible=entries[0]?.isIntersecting??false;if(visible)start();else stop()});io.observe(mount);document.addEventListener("visibilitychange",visibility);
   const contextLost=(e:Event)=>{e.preventDefault();stop();if(!cancelled)setReady(false)};renderer.domElement.addEventListener("webglcontextlost",contextLost);
   cleanup=()=>{stop();ro.disconnect();io.disconnect();document.removeEventListener("visibilitychange",visibility);mount.removeEventListener("pointermove",updatePointer);mount.removeEventListener("pointerleave",resetPointer);renderer.domElement.removeEventListener("webglcontextlost",contextLost);renderer.domElement.remove();disposable.forEach(d=>d.dispose());renderer.dispose();};
   setReady(true);start();
  };void begin().catch(()=>{if(!cancelled)setReady(false)});
  return()=>{cancelled=true;cleanup()};
 },[active]);
 return <div className="vector-console" ref={host}>
  <div className="vector-console-top"><span><i/> DOCUMENT → VECTOR</span><span>Illustrative projection</span></div>
  <div className="vector-viewport" aria-label={`${labels[stage]} — illustrative document-to-vector transformation`}>
   <div className={"vector-static stage-"+stage+(ready?" vector-hidden":"")} aria-hidden="true"><div className="static-doc"><b/><i/><i/><i/><i/><i/></div><div className="static-axis"/><div className="static-points">{Array.from({length:84},(_,i)=><i key={i} style={fallbackPoint(i,stage)}/>)}</div></div>
   <div className={"vector-renderer"+(ready?" ready":"")} ref={sceneHost}/>
   <div className="vector-stage-name"><i/>{labels[stage]}</div>
   {stage>=2&&<div className="vector-axis-caption">{ready?"3D projection":"2D illustration"} · 384-dimensional vectors</div>}
  </div>
  <div className="vector-controls" role="group" aria-label="Explore neural retrieval stages">{labels.map((label,i)=><button key={label} type="button" aria-pressed={stage===i} onClick={()=>onStage(i)}><small>0{i+1}</small>{label}</button>)}</div>
  <p className="vector-caption">{["A document begins as structured text.","Overlapping passages preserve local context.","MiniLM encodes passages into 384 normalized values. Related meanings can be nearby in vector space.","A query retrieves ranked passages. Citations link the answer to the original evidence."][stage]}</p>
 </div>
}
