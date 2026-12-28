const build='c614dda6efdb0f',key='mf-starbreak-'+build;
const href=s=>new URL(s,self.registration.scope).href;
const root=href('./'),assets=['manifest.webmanifest','mark-180.png','mark-192.png','mark-512.png'].map(href);
const files=[root,...assets];
async function validated(res){
 if(!res.ok||res.redirected)throw Error('unavailable');
 const reader=res.clone().body.getReader();
 let head='';
 try{while(head.length<8192){const {done,value}=await reader.read();if(done)break;head+=new TextDecoder().decode(value);if(head.includes('name="starbreak-release" content="'+build+'"'))return res}}
 finally{reader.cancel().catch(()=>{})}
 throw Error('wrong release')
}
self.addEventListener('install',e=>e.waitUntil((async()=>{
 const store=await caches.open(key);
 await Promise.all(files.map(async u=>{
  const res=await fetch(u===root?root+'?release='+build:u,{cache:'no-store',credentials:'same-origin'});
  if(!res.ok)throw Error('unavailable');
  await store.put(u,u===root?await validated(res):res)
 }));
 await self.skipWaiting()
})()));
self.addEventListener('activate',e=>e.waitUntil((async()=>{
 await self.clients.claim();
 for(const k of await caches.keys())if(k.startsWith('mf-starbreak-')&&k!==key)await caches.delete(k)
})()));
self.addEventListener('fetch',e=>{
 const req=e.request;if(req.method!=='GET')return;
 const url=new URL(req.url),base=url.origin+url.pathname;
 const nav=req.mode==='navigate'&&(base===root||base===href('index.html'));
 if(!nav&&!assets.includes(url.href))return;
 e.respondWith((async()=>{
  const store=await caches.open(key),saved=await store.match(nav?root:req.url);
  if(nav&&url.searchParams.has('release')&&url.searchParams.get('release')!==build){try{const r=await fetch(req,{cache:'no-store'});if(r.ok&&r.headers.get('content-type')?.includes('text/html')){const html=await r.clone().text();if(html.includes('name="starbreak-release" content="'+url.searchParams.get('release')+'"'))return r}}catch{}}
  return saved||fetch(req)
 })())
});
self.addEventListener('message',e=>{
 if(e.data!=='verify-offline'||!e.ports[0])return;
 e.waitUntil((async()=>{
  const store=await caches.open(key);
  const ready=(await Promise.all(files.map(u=>store.match(u)))).every(Boolean);
  e.ports[0].postMessage({ready,build})
 })())
})