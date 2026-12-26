// Dedicated local test transport only; no TCP/Unix sockets or production data.
import { PGlite } from '@electric-sql/pglite'
import { vector } from '@electric-sql/pglite-pgvector'
import { createInterface } from 'node:readline'
const db = new PGlite(process.argv[2], {extensions:{vector}})
await db.waitReady
function pack(x) {
  if (x instanceof Uint8Array) return {__bytes__:Buffer.from(x).toString('hex')}
  if (typeof x==='bigint') return Number(x)
  if(Array.isArray(x)) return x.map(pack)
  if(x && typeof x==='object') return Object.fromEntries(Object.entries(x).map(([k,v])=>[k,pack(v)]))
  return x
}
function unpack(x) {
  if(x && typeof x==='object' && x.__bytes__!==undefined) return Uint8Array.from(Buffer.from(x.__bytes__,'hex'))
  if(Array.isArray(x)) return x.map(unpack)
  return x
}
console.log(JSON.stringify({ready:true}))
for await(const line of createInterface({input:process.stdin,crlfDelay:Infinity})) {
  try {
    const req=JSON.parse(line)
    if(req.close){await db.close();await new Promise(resolve=>process.stdout.write(JSON.stringify({closed:true})+'\n',resolve));process.exit(0)}
    const result=await db.query(req.sql,req.args.map(unpack))
    console.log(JSON.stringify({rows:pack(result.rows),rowcount:result.affectedRows??0}))
  }catch(e){console.log(JSON.stringify({error:String(e.message),code:e.code}))}
}
