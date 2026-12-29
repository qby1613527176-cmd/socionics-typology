// Independent recomputation of canonical bytes / Freeze-Hash (Node stdlib only).
// Contract: references/19-typing-workflow.md §21.6.2A. Does not validate schema.
import fs from 'node:fs';
import crypto from 'node:crypto';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
const ROOT = path.dirname(fileURLToPath(import.meta.url));
const EXCLUDED = new Set(['Freeze-Hash','Derived-Views','Storage-Metadata']);
const SORT_ID = { 'Need-IDs':'Need-ID', 'Candidates':'Question-ID', 'Hard-Rejects':'Question-ID' };
const SORT_STR = new Set(['Candidate-Set','Evidence-Domains','Allowed-Responses']);
function cmpCP(a,b){
  const A=Array.from(a, ch=>ch.codePointAt(0)), B=Array.from(b, ch=>ch.codePointAt(0));
  for(let i=0;i<Math.min(A.length,B.length);i++){ if(A[i]!==B[i]) return A[i]-B[i]; }
  return A.length-B.length;
}
function normStr(s){ return s.replace(/\r\n/g,'\n').replace(/\r/g,'\n'); }
function norm(x,key=null){
  if(x===null||typeof x==='boolean'||typeof x==='number'||typeof x==='string'){
    if(typeof x==='string') return normStr(x);
    if(typeof x==='number'&&!Number.isInteger(x)) throw new Error('float forbidden');
    return x;
  }
  if(Array.isArray(x)){
    let arr=x.map(v=>norm(v,key));
    if(SORT_ID[key]){ const idk=SORT_ID[key]; arr.sort((a,b)=>cmpCP(a[idk],b[idk])); }
    else if(SORT_STR.has(key)){ arr.sort(cmpCP); }
    return arr;
  }
  if(typeof x==='object'){
    const out={};
    for(const k of Object.keys(x).sort(cmpCP)) out[normStr(k)]=norm(x[k],k);
    return out;
  }
  throw new Error('unsupported value');
}
const packet=JSON.parse(fs.readFileSync(path.join(ROOT,'freeze-packet.json'),'utf8'));
const payload={};
for(const k of Object.keys(packet).sort(cmpCP)) if(!EXCLUDED.has(k)) payload[k]=norm(packet[k],k);
const bytes=Buffer.from(JSON.stringify(payload),'utf8');
const h='sha256:'+crypto.createHash('sha256').update(bytes).digest('hex');
console.log('canonical_bytes',bytes.length,'hash',h,'match',h===packet['Freeze-Hash'],'canonical_json_match',bytes.equals(fs.readFileSync(path.join(ROOT,'canonical.json'))));
