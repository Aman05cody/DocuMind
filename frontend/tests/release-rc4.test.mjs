import test from "node:test";
import assert from "node:assert/strict";
import vm from "node:vm";
import {validateCredentials,accountReady,readinessDelay,READINESS_WINDOW_MS} from "../lib/auth-utils.mjs";
import {preferredTheme,toggleTheme,themeBootScript,THEME_KEY} from "../lib/theme.mjs";
import {demoDocument,searchDemo,defaultQuestion} from "../lib/demo-data.mjs";

test("empty fields and malformed emails receive inline validation",()=>{
 assert.ok(validateCredentials("","",true).email);
 assert.ok(validateCredentials("not-an-email","",true).email);
 assert.ok(validateCredentials("a@b.test","short",true).password);
 assert.ok(validateCredentials("a@b.test","short",false).password);
 assert.deepEqual(validateCredentials("a@b.test","a long password",true),{email:"",password:""});
});
test("readiness is bounded and does not accept a demo configuration",()=>{
 assert.equal(accountReady({private_configured:true,auth_mode:"accounts"}),true);
 assert.equal(accountReady({private_configured:false,auth_mode:"accounts"}),false);
 assert.equal(accountReady({private_configured:true,auth_mode:"demo"}),false);
 assert.equal(READINESS_WINDOW_MS,85000);
 assert.ok(readinessDelay(10)<=12000);
});
test("theme persists and startup respects saved and system settings",()=>{
 const store=new Map(),root={dataset:{theme:"light"}};
 const storage={getItem:k=>store.get(k),setItem:(k,v)=>store.set(k,v)};
 assert.equal(toggleTheme(root,storage),"dark");
 assert.equal(store.get(THEME_KEY),"dark");
 const reloaded={dataset:{}};
 vm.runInNewContext(themeBootScript,{localStorage:storage,document:{documentElement:reloaded},matchMedia:()=>({matches:false})});
 assert.equal(reloaded.dataset.theme,"dark");
 assert.equal(preferredTheme(null,true),"dark");
 assert.equal(preferredTheme("light",true),"light");
});
test("guest demo retrieves real fictional passages without auth or a network call",()=>{
 const hits=searchDemo(defaultQuestion);
 assert.ok(hits.length);
 assert.equal(hits[0].id,"S2");
 assert.equal(hits[0].text,demoDocument.sections.find(s=>s.id==="S2").text);
 assert.ok(hits[0].text.includes("every Monday"));
 assert.deepEqual(searchDemo("What is the orbital mass of Neptune?"),[]);
 assert.deepEqual(searchDemo(""),[]);
});

import {readRetrievalPreference,writeRetrievalPreference,effectiveRetrieval,RETRIEVAL_MODES} from "../lib/retrieval-preference.mjs";
test("retrieval preference survives temporary unavailability and reload",()=>{
 const memory=new Map(),storage={getItem:k=>memory.get(k),setItem:(k,v)=>memory.set(k,v)};
 assert.equal(readRetrievalPreference(storage),"keyword");
 writeRetrievalPreference(storage,"hybrid");
 assert.equal(readRetrievalPreference(storage),"hybrid");
 assert.equal(effectiveRetrieval(readRetrievalPreference(storage),RETRIEVAL_MODES,false),"keyword");
 assert.equal(effectiveRetrieval(readRetrievalPreference(storage),RETRIEVAL_MODES,true),"hybrid");
 assert.equal(effectiveRetrieval("dense",["keyword"],true),"keyword");
 writeRetrievalPreference(storage,"invalid");assert.equal(readRetrievalPreference(storage),"hybrid");
});
test("retrieval preferences are nonessential when browser storage is blocked",()=>{
 const storage={getItem(){throw Error("blocked")},setItem(){throw Error("blocked")}};
 assert.equal(readRetrievalPreference(storage),"keyword");assert.doesNotThrow(()=>writeRetrievalPreference(storage,"dense"));
});

import {graphicsEligible} from "../lib/graphics-policy.mjs";
test("graphics policy preserves fallback for reduced motion, data saver and low-power devices",()=>{
 const capable={reducedMotion:false,saveData:false,cores:8,memory:8};
 assert.equal(graphicsEligible(capable),true);
 for(const hints of [{reducedMotion:true},{saveData:true},{cores:2},{memory:2}])assert.equal(graphicsEligible({...capable,...hints}),false);
});

import {passageLabel} from "../lib/result-labels.mjs";
test("empty retrieval receives an explicit no-match message",()=>{
 assert.equal(passageLabel({status:"insufficient_evidence",sources:[]}),"No matching passages found.");
 assert.equal(passageLabel({status:"retrieval_only",sources:[]}),"No matching passages found.");
});
test("abstention and retrieval-only results never imply answer evidence",()=>{
 assert.match(passageLabel({status:"insufficient_evidence",sources:[{}]}),/insufficient evidence.*do not establish an answer/);
 assert.match(passageLabel({status:"retrieval_only",sources:[{}]}),/no AI-generated answer/);
 assert.match(passageLabel({status:"answered",sources:[{}],answer:"A [S1]"}),/citations in the answer/);
});
