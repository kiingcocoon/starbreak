const build='2965c1179e7b92',key='mf-starbreak-'+build;
const href=s=>new URL(s,self.registration.scope).href;
const root=href('./'),assets=['manifest.webmanifest','mark-180.png','mark-192.png','mark-512.png'].map(href);
const files=[root,...assets];
self.addEventListener('install',e=>e.waitUntil((async()=>{
  const store=await caches.open(key);
  await Promise.all(files.map(async u=>{
    const res=await fetch(u,{cache:'reload',credentials:'same-origin',redirect:'follow'});
    if(u===root&&!(await res.clone().text()).includes('content="'+build+'"'))throw Error('Release pending');if(!res.ok)throw Error('Resource unavailable');
    await store.put(u,res);
  }));
  await self.skipWaiting();
})()));
self.addEventListener('activate',e=>e.waitUntil((async()=>{
  await self.clients.claim();
  for(const k of await caches.keys())if(k.startsWith('mf-starbreak-')&&k!==key)await caches.delete(k);
})()));
self.addEventListener('fetch',e=>{
  const req=e.request;if(req.method!=='GET')return;
  const url=new URL(req.url);if(url.origin!==self.location.origin)return;
  const nav=req.mode==='navigate'&&(url.href===root||url.href===href('index.html'));
  if(!nav&&!assets.includes(url.href))return;
  e.respondWith((async()=>{
    const store=await caches.open(key),saved=await store.match(nav?root:req.url);
    if(!saved)return fetch(req);
    if(nav&&self.navigator.onLine!==false){
      try{
        const response=await fetch(req,{cache:'no-store',signal:AbortSignal.timeout(2600)});
        if(response.ok&&response.type==='basic'&&!response.redirected){
          const html=await response.clone().text();
          if(html.includes('name="starbreak-release"'))return response;
        }
      }catch{}
    }
    return saved;
  })())
});
self.addEventListener('message',e=>{
  if(e.data!=='verify-offline'||!e.ports[0])return;
  e.waitUntil((async()=>{
    const store=await caches.open(key);
    const ready=(await Promise.all(files.map(u=>store.match(u)))).every(Boolean);
    e.ports[0].postMessage({ready,build});
  })())
})