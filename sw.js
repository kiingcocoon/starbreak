const build='290f5b15d362e2',key='mf-starbreak-'+build;
const href=s=>new URL(s,self.registration.scope).href;
const root=href('./'),assets=['manifest.webmanifest','mark-180.png','mark-192.png','mark-512.png'].map(href);
const files=[root,...assets];
self.addEventListener('install',e=>e.waitUntil((async()=>{
  const store=await caches.open(key);
  await Promise.all(files.map(async u=>{
    const res=await fetch(u,{cache:'no-store',credentials:'same-origin',redirect:'error'});
    if(!res.ok||res.type!=='basic')throw Error('Resource unavailable');
    if(u===root){
      if(!(await res.clone().text()).includes('name="starbreak-release" content="'+build+'"'))throw Error('Incorrect build');
    }else if(u.endsWith('.png')){
      if(!res.headers.get('Content-Type')?.includes('image/png'))throw Error('Missing icon');
    }else if((await res.clone().json()).short_name!=='机甲熔炉')throw Error('Missing manifest');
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