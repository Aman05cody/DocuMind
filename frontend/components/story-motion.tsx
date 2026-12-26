"use client";
import {useEffect} from 'react';
export function StoryMotion(){
 useEffect(()=>{
  const motion=matchMedia('(prefers-reduced-motion: reduce)'),mobile=matchMedia('(max-width: 600px)');
  let disposed=false,revert=()=>{},generation=0;
  const update=()=>{const run=++generation;revert();revert=()=>{};if(motion.matches||mobile.matches)return;
  void Promise.all([import('gsap'),import('gsap/ScrollTrigger')]).then(([{gsap},{ScrollTrigger}])=>{
   if(disposed||run!==generation)return;gsap.registerPlugin(ScrollTrigger);
   const context=gsap.context(()=>{
    gsap.utils.toArray<HTMLElement>('.story-reveal').forEach(el=>{gsap.fromTo(el,{y:24,opacity:.72},{y:0,opacity:1,duration:.85,ease:'power2.out',scrollTrigger:{trigger:el,start:'top 94%',end:'top 52%',scrub:.65}})});
    const line=document.querySelector<HTMLElement>('.story-progress');const story=document.querySelector('.pipeline-section');if(line&&story)gsap.fromTo(line,{scaleX:0},{scaleX:1,ease:'none',scrollTrigger:{trigger:story,start:'top 90%',end:'bottom 28%',scrub:.5}});
   });revert=()=>context.revert();
  }).catch(()=>{});};update();motion.addEventListener("change",update);mobile.addEventListener("change",update);return()=>{disposed=true;motion.removeEventListener("change",update);mobile.removeEventListener("change",update);revert()};
 },[]);return null;
}
