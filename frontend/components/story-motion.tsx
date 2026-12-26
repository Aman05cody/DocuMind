"use client";
import {useEffect} from 'react';
export function StoryMotion(){
 useEffect(()=>{
  if(matchMedia('(prefers-reduced-motion: reduce)').matches||matchMedia('(max-width: 600px)').matches)return;
  let disposed=false,revert=()=>{};
  void Promise.all([import('gsap'),import('gsap/ScrollTrigger')]).then(([{gsap},{ScrollTrigger}])=>{
   if(disposed)return;gsap.registerPlugin(ScrollTrigger);
   const context=gsap.context(()=>{
    gsap.utils.toArray<HTMLElement>('.story-reveal').forEach(el=>{gsap.fromTo(el,{y:24,opacity:.72},{y:0,opacity:1,duration:.85,ease:'power2.out',scrollTrigger:{trigger:el,start:'top 94%',end:'top 52%',scrub:.65}})});
    const line=document.querySelector<HTMLElement>('.story-progress');const story=document.querySelector('.pipeline-section');if(line&&story)gsap.fromTo(line,{scaleX:0},{scaleX:1,ease:'none',scrollTrigger:{trigger:story,start:'top 90%',end:'bottom 28%',scrub:.5}});
   });revert=()=>context.revert();
  }).catch(()=>{});return()=>{disposed=true;revert()};
 },[]);return null;
}
