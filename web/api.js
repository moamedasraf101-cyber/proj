// ======= BACKEND ADAPTER =======
// The UI only talks to VyraAPI. mode 'demo' (no backend / file://) returns clearly labelled simulated data.
// mode 'live' calls the Gradio server's /api routes, which use your RAG adapter, SQLite and ChromaDB.
const J=async r=>{if(!r.ok){let m=r.statusText;try{m=(await r.json()).detail||m}catch(e){}if(r.status===401)window.dispatchEvent(new Event('vyra-unauth'));const er=new Error(m);er.status=r.status;throw er}return r.json()};
window.VyraAPI={
 mode:'demo',auth:{required:false,authed:true,user:null},
 async init(){try{const r=await fetch('/api/health',{cache:'no-store'});if(r.ok){const h=await r.json();this.mode=h.mode;this.auth={required:!!h.auth_required,authed:!!h.authed,user:h.user||null}}}catch(e){this.mode='demo';this.auth={required:false,authed:true}}},
 login:(email,password)=>fetch('/api/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({email,password})}).then(J),
 register:(name,email,password)=>fetch('/api/register',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name,email,password})}).then(J),
 logout:()=>fetch('/api/logout',{method:'POST'}).then(J),
 delConv:id=>fetch('/api/conversations/'+id,{method:'DELETE'}).then(J),
 state:()=>fetch('/api/state',{cache:'no-store'}).then(J),
 status:()=>fetch('/api/status',{cache:'no-store'}).then(J),
 conversation:id=>fetch('/api/conversations/'+id).then(J),
 upload(file){const f=new FormData();f.append('file',file);return fetch('/api/kb/upload',{method:'POST',body:f}).then(J)},
 remove:n=>fetch('/api/kb/'+encodeURIComponent(n),{method:'DELETE'}).then(J),
 async ask(question,{lang,key,cid}){
  if(this.mode==='live'){
   const r=await J(await fetch('/api/chat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({question,lang,conversation_id:cid||null})}));
   return{answer:r.answer,sources:r.sources,conversation_id:r.conversation_id,demo:false};
  }
  await new Promise(r=>setTimeout(r,2900));
  const a=key&&VYRA_DEMO.answers[key];
  if(!a)return{answer:VYRA_I18N[lang].demo_generic,sources:[],demo:true};
  const x=a[lang];return{answer:x.a,sources:x.s.map(s=>({doc:s.doc,page:s.page,excerpt:s.ex,score:s.score})),demo:true};
 }
};
