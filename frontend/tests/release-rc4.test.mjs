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
