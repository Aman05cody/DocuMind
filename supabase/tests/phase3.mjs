import { PGlite } from '@electric-sql/pglite';
import { vector } from '@electric-sql/pglite/vector';
import { readFile, readdir } from 'node:fs/promises';
import assert from 'node:assert/strict';

const db=await PGlite.create({extensions:{vector}});
let passes=0;
const check=(condition,msg)=>{assert.ok(condition,msg);++passes;console.log('PASS',msg)};
const denied=async (fn,msg)=>{await assert.rejects(fn);++passes;console.log('PASS',msg)};
const a='11111111-1111-4111-8111-111111111111', b='22222222-2222-4222-8222-222222222222';
const wa='33333333-3333-4333-8333-333333333333',wb='44444444-4444-4444-8444-444444444444';
const da='55555555-5555-4555-8555-555555555555',dbid='66666666-6666-4666-8666-666666666666';
const ca='77777777-7777-4777-8777-777777777777',cb='88888888-8888-4888-8888-888888888888';
const hash='a'.repeat(64),unit=JSON.stringify([1,...Array(383).fill(0)]),other=JSON.stringify([0,1,...Array(382).fill(0)]);
// Only Auth and Storage table interfaces emulated. Actual policies run in Postgres WASM.
await db.exec(`
 create role anon nologin; create role authenticated nologin;
 create schema auth; create table auth.users(id uuid primary key);
 create function auth.uid() returns uuid language sql stable as $$ select nullif(current_setting('request.jwt.claim.sub',true),'')::uuid $$;
 grant usage on schema auth to authenticated,anon; grant execute on function auth.uid() to authenticated,anon;
 create schema storage;
 create table storage.buckets(id text primary key,name text,public boolean,file_size_limit bigint,allowed_mime_types text[]);
 create table storage.objects(id uuid primary key default gen_random_uuid(),bucket_id text references storage.buckets(id),name text);
 alter table storage.objects enable row level security;
 grant usage on schema storage to authenticated; grant select,insert,delete on storage.objects to authenticated;
 insert into auth.users values ('${a}'),('${b}');
`);
const dir=new URL('../migrations/',import.meta.url);
const migration=(await readdir(dir)).find(x=>x.endsWith('phase03_vectors.sql'));
await db.exec(await readFile(new URL(migration,dir),'utf8'));
const phase4=process.argv.includes('--phase4');
if(phase4){
 const next=(await readdir(dir)).find(x=>x.endsWith('phase04_retrieval.sql'));
 await db.exec(await readFile(new URL(next,dir),'utf8'));
}
check((await db.query("select extversion from pg_extension where extname='vector'")).rows.length===1,'pgvector extension installed');
check((await db.query("select public from storage.buckets where id='documind-private'")).rows[0].public===false,'private bucket');
async function user(id){await db.exec("reset role; set role authenticated");await db.query("select set_config('request.jwt.claim.sub',$1,false)",[id]);}
async function setup(owner,w,d,c,vec){
 await user(owner);
 await db.query("insert into public.documind_workspaces(id,name) values($1,'Test')",[w]);
 const path=`${owner}/${w}/${d}/original`;
 await db.query("insert into public.documind_documents(id,workspace_id,name,mime,byte_size,sha256,storage_path,status,version) values($1,$2,'demo.txt','text/plain',10,$3,$4,'processing',1)",[d,w,hash,path]);
 await db.query("insert into storage.objects(bucket_id,name) values('documind-private',$1)",[path]);
 await db.query("insert into public.documind_chunks(id,workspace_id,document_id,version,ordinal,block_index,text,char_start,char_end,token_count,text_sha256) values($1,$2,$3,1,0,0,'demo text',0,9,2,$4)",[c,w,d,hash]);
 await db.query("insert into public.documind_embeddings(workspace_id,document_id,version,chunk_id,model_key,embedding) values($1,$2,1,$3,'model',$4::extensions.vector)",[w,d,c,vec]);
 await db.query("update public.documind_documents set status='ready' where id=$1",[d]);
}
await setup(a,wa,da,ca,unit);
await setup(b,wb,dbid,cb,other);
await user(a);
for (const table of ['workspaces','documents','chunks','embeddings']){
 check((await db.query(`select count(*)::int as n from public.documind_${table}`)).rows[0].n===1,`owner isolation: ${table}`);
}
check((await db.query("select count(*)::int as n from storage.objects")).rows[0].n===1,'owner storage isolation');
const match=(w)=>db.query("select * from public.documind_match_vectors($1,'model',$2::extensions.vector,5)",[w,unit]);
const own=await match(wa);
check(own.rows.length===1 && Math.abs(own.rows[0].score-1)<1e-6,'actual pgvector cosine similarity');
check((await match(wb)).rows.length===0,'cross-workspace RPC empty');
if(phase4){
 const candidates=(w,strategy,docs=null,mime=null,page=null,section=null)=>db.query("select * from public.documind_candidates($1,'model',$2::extensions.vector,'demo',$3,12,$4::uuid[],$5,$6,$7)",[w,unit,strategy,docs,mime,page,section]);
 check((await candidates(wa,'dense')).rows[0].chunk_id===ca,'phase4 dense result');
 check((await candidates(wa,'keyword')).rows[0].chunk_id===ca,'phase4 actual FTS result');
 check((await candidates(wb,'dense')).rows.length===0,'phase4 foreign dense denied');
 check((await candidates(wb,'keyword')).rows.length===0,'phase4 foreign FTS denied');
 check((await candidates(wa,'keyword',[dbid])).rows.length===0,'phase4 document filter');
 check((await candidates(wa,'keyword',null,'application/pdf')).rows.length===0,'phase4 MIME filter');
 check((await candidates(wa,'keyword',null,null,1)).rows.length===0,'phase4 page filter excludes null');
 check((await candidates(wa,'keyword',null,null,null,'absent')).rows.length===0,'phase4 section filter');
 await db.query("update public.documind_documents set status='processing' where id=$1",[da]);
 check((await candidates(wa,'keyword')).rows.length===0,'phase4 nonready excluded');
 await db.query("update public.documind_documents set status='ready' where id=$1",[da]);
}
await denied(()=>db.query("insert into public.documind_workspaces(owner_id,name) values($1,'spoof')",[b]),'owner spoof blocked');
await denied(()=>db.query("insert into public.documind_chunks(id,workspace_id,document_id,version,ordinal,block_index,text,char_start,char_end,token_count,text_sha256) values(gen_random_uuid(),$1,$2,1,1,0,'x',0,1,1,$3)",[wa,dbid,hash]),'composite FK blocks cross-workspace chunk');
await denied(()=>db.query("insert into storage.objects(bucket_id,name) values('documind-private',$1)",[`${b}/${wb}/${dbid}/original`]),'foreign storage insert blocked');
await denied(()=>db.query("insert into public.documind_embeddings(workspace_id,document_id,version,chunk_id,model_key,embedding) values($1,$2,1,$3,'bad','[1,2]'::extensions.vector)",[wa,da,ca]),'wrong vector dimension blocked');
await denied(()=>db.query("insert into public.documind_embeddings(workspace_id,document_id,version,chunk_id,model_key,embedding) values($1,$2,1,$3,'bad',$4::extensions.vector)",[wa,da,ca,JSON.stringify(Array(384).fill(0))]),'non-unit vector blocked');
check((await db.query("delete from public.documind_documents where id=$1 returning id",[dbid])).rows.length===0,'foreign delete blocked');
check((await db.query("update public.documind_documents set status='failed' where id=$1 returning id",[dbid])).rows.length===0,'foreign update blocked');
await db.query("update public.documind_documents set status='processing' where id=$1",[da]);
check((await match(wa)).rows.length===0,'non-ready document excluded');
await db.query("update public.documind_documents set status='ready' where id=$1",[da]);
await db.query("delete from storage.objects where name=$1",[`${a}/${wa}/${da}/original`]);
await db.query("delete from public.documind_documents where id=$1",[da]);
check((await db.query("select count(*)::int n from public.documind_chunks")).rows[0].n===0,'chunk cascade');
check((await db.query("select count(*)::int n from public.documind_embeddings")).rows[0].n===0,'vector cascade');
await user(b);
check((await match(wb)).rows.length===1,'other owner unaffected');
await db.exec("reset role; set role anon");
await denied(()=>db.query("select * from public.documind_documents"),'anonymous table denied');
await denied(()=>match(wa),'anonymous RPC denied');
if(phase4)await denied(()=>db.query("select * from public.documind_candidates($1,'model',null,'demo','keyword')",[wa]),'phase4 anonymous RPC denied');
console.log(`${passes} assertions passed (PGlite PostgreSQL WASM, simulated Supabase Auth/Storage catalog only)`);
await db.close();
