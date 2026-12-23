// Execute from repository root: node --test scripts/qa_guia_contratista.mjs
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';
const source=readFileSync(new URL('../apps/frontend/public/contratista/guia.js',import.meta.url),'utf8');
const core=source.split('function syncControls()')[0];
const sandbox=vm.createContext({localStorage:{getItem:()=>null}});
vm.runInContext(core,sandbox);
const run=code=>vm.runInContext(code,sandbox);
test('only known state and valid review dates survive import',()=>{
 assert.equal(run('JSON.stringify(clean({person:"company",team:"staff",address:"rent",done:{clave:true,unknown:true},costs:{pat:"0",wrong:"123",cert:"-1"},review:"2027-02-30"}))'),
 '{"person":"company","team":"staff","address":"rent","done":{"clave":true},"costs":{"pat":"0"},"review":""}');
 assert.equal(run('validDate("2028-02-29")'),true);
});
test('route adapts to RUT, staff, and domicile',()=>{
 run('state=defaults()');
 assert.equal(run('route().find(s=>s.id==="empresa").tasks.length'),0);
 assert.equal(run('route().find(s=>s.id==="contratos").tasks.length'),0);
 run('state=clean({person:"company",team:"staff",address:"rent"})');
 assert.equal(run('route().find(s=>s.id==="empresa").tasks.length'),1);
 assert.equal(run('route().find(s=>s.id==="contratos").tasks.length'),1);
 assert.match(run('route().find(s=>s.id==="domicilio").body.join(" ")'),/prepara el contrato/);
 assert.equal(run('costs().find(c=>c.id==="firma").estimate'),1000);
});
test('no network writes or external credentials in public script',()=>{
 assert.doesNotMatch(source,/\b(?:fetch|XMLHttpRequest|sendBeacon)\s*\(/);
 assert.equal(run('Object.values(urls).every(s=>s.startsWith("https://"))'),true);
});

const guide = new URL('../apps/frontend/public/contratista/',import.meta.url);
const script = name=>readFileSync(new URL(name,guide),'utf8');
vm.runInContext(script('videos.js'),sandbox);

test('all 30 profiles lead to applicable steps with video, links and unique tasks',()=>{
  for(const person of ['personal','company','existing']){
    for(const team of ['solo','staff']){
      for(const address of ['unknown','own','rent','loan','usufruct']){
        run('state=clean('+JSON.stringify({person,team,address})+')');
        assert.equal(run('activeSteps().some(s=>s.id==="empresa")'),person!=="personal");
        assert.equal(run('activeSteps().some(s=>s.id==="contratos")'),team==="staff");
        assert.equal(run('costs().some(c=>c.id==="sueldos")'),team==="staff");
        assert.equal(run('activeSteps().every(s=>videos[s.id] && s.links.every(([,k])=>urls[k]?.startsWith("https://")))'),true);
        assert.equal(run('allTasks().every(t=>knownTasks.has(t.id))'),true);
        assert.equal(run('new Set(allTasks().map(t=>t.id)).size===allTasks().length'),true);
        assert.equal(run('pending()'),'claves');
        run('state.done.clave=true;state.done.tribut=true');
        assert.equal(run('pending()'),person==="personal"?"domicilio":"empresa");
        run('for(const t of allTasks())state.done[t.id]=true');
        assert.equal(run('pending()'),'lista');
      }
    }
  }
});
test('changing address or staff clears obsolete confirmations and keeps valid progress',()=>{
  run('state=clean({done:{clave:true,domicilio:true,sii:true,factura:true,induccion:true,autorizado:true}})');
  assert.equal(run('invalidated({...state,address:"usufruct"}).sort().join()'),'autorizado,domicilio,factura,sii');
  assert.equal(run('invalidated({...state,team:"staff"}).sort().join()'),'autorizado,induccion');
  assert.equal(run('invalidated({...state,person:"company"}).includes("clave")'),false);
  assert.equal(run('invalidated(state).length'),0);
});
test('each lesson has four readable scenes and a local MP4, with no video requested on page load',()=>{
  const data=JSON.parse(run('JSON.stringify(videos)'));
  assert.equal(Object.keys(data).length,12);
  for(const [id,[title,scenes]] of Object.entries(data)){
    assert.ok(title);
    assert.equal(scenes.length,4);
    assert.ok(scenes.every(scene=>scene.length===4 && scene.every(Boolean)));
    const file=readFileSync(new URL('videos/'+id+'.mp4',guide));
    assert.equal(file.toString('ascii',4,8),'ftyp');
    assert.ok(file.includes('avc1') && file.indexOf('moov')<file.indexOf('mdat'));
  }
  const html=script('index.html');
  assert.match(html,/<video controls playsinline preload="none"/);
  for(const [,key] of html.matchAll(/data-video="(\w+)"/g))assert.ok(data[key]);
  const ids=Array.from(html.matchAll(/\sid="([^"]+)"/g),m=>m[1]);
  assert.equal(new Set(ids).size,ids.length);
  for(const [,id] of source.matchAll(/\$\("([\w-]+)"\)/g))assert.ok(ids.includes(id)||id==='ready-note',id);
});


test('three objectives cover each applicable task once, including final admission',()=>{
 for(const person of ['personal','company','existing'])for(const team of ['solo','staff'])for(const address of ['unknown','own','rent','loan','usufruct']){
  run('state=clean('+JSON.stringify({person,team,address})+')');
  assert.equal(run('stageDefinitions.length'),3);
  assert.equal(run('stageDefinitions.flatMap(s=>stageItems(s)).flatMap(s=>s.tasks).map(t=>t.id).sort().join()'),run('allTasks().map(t=>t.id).sort().join()'));
  assert.equal(run('nextStageItem(stageDefinitions[0]).id'),'claves');
  for(const stage of ['negocio','obra']) {
   run('for(const s of stageItems(stageDefinitions.find(x=>x.id==="'+stage+'")))for(const t of s.tasks)state.done[t.id]=true');
   assert.equal(run('nextStageItem(stageDefinitions.find(x=>x.id==="'+stage+'"))'),undefined);
  }
 }
});
test('quote calculates gross labor and margin, not markup; handles incomplete and unsafe input',()=>{
 const x={qcount:'2',qwage:'500000',qcontrib:'100000',qmonths:'2',qmaterials:'400000',qother:'200000',qmargin:'25',qadvance:'1000000'};
 const result=JSON.parse(run('JSON.stringify(quote('+JSON.stringify(x)+',true))'));
 assert.deepEqual(result,{worker:600000,labor:2400000,cost:3000000,price:4000000,profit:1000000,cash:2000000});
 assert.equal(run('quote({qmaterials:"100",qother:"0",qmargin:"20",qadvance:"0"},false).price'),125);
 assert.ok(run('quote({qmaterials:"100",qother:"0",qmargin:"100",qadvance:"0"},false).error'));
 assert.ok(run('quote({},false).error'));
 assert.ok(run('quote({qmaterials:"-1",qother:"0",qmargin:"10",qadvance:"0"},false).error'));
 assert.ok(run('quote({...'+JSON.stringify(x)+',qcount:"999999999999",qwage:"999999999999"},true).error'));
});
