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
test('fixed minimum wage scenario automatically calculates one and four workers',()=>{
 const one=JSON.parse(run('JSON.stringify(minimumExample(1))'));
 const four=JSON.parse(run('JSON.stringify(minimumExample(4))'));
 assert.equal(one.base,553553);
 assert.equal(one.gratification,138388);
 assert.equal(one.gross,691941);
 assert.equal(one.contributions.total,69056);
 assert.equal(one.worker,760997);
 assert.equal(four.total,3043988);
 assert.equal(four.total,one.total*4);
 assert.equal(run('minimumExample(0)'),null);
 assert.equal(run('minimumExample(101)'),null);
});
test('dated December 2026 employer estimate separates contributions, caps and contract',()=>{
 assert.deepEqual(JSON.parse(run('JSON.stringify(contributionEstimate(600000,"fixed",0))')),{pension:21000,afc:18000,accident:5400,sanna:180,total:44580});
 assert.equal(run('contributionEstimate(600000,"indefinite",1).total'),46980);
 assert.equal(run('contributionEstimate(600000,"",0)'),null);
 assert.equal(run('contributionEstimate(600000,"fixed",-1)'),null);
 assert.equal(run('contributionEstimate(6000000,"fixed",0).afc'),169048);
});
test('Chilean peso parser does not silently reinterpret negatives or decimals',()=>{
 for (const input of ['-500','1.5','1,5','12.34','12abc','1e3','1.000.00','1000000000000']){
  assert.equal(run('parseWhole('+JSON.stringify(input)+')'),null,input);
 }
 assert.equal(run('parseWhole("1.500.000")'),'1500000');
 assert.equal(run('parseWhole(" 1000 ")'),'1000');
 assert.equal(run('parseWhole("")'),'');
 assert.equal(run('parseWhole("1.000",false)'),null);
});

test('minimum wage example is date-scoped to December 2026 in Chile',()=>{
 assert.equal(run('isReferenceMonth(new Date("2026-12-23T12:00:00Z"))'),true);
 assert.equal(run('isReferenceMonth(new Date("2027-01-02T12:00:00Z"))'),false);
 assert.equal(run('isReferenceMonth(new Date("2026-11-30T12:00:00Z"))'),false);
});

test('critical DT references and no input fields for labor costs',()=>{
 assert.match(run('urls.f301'),/dt\.gob\.cl.*100359/);
 assert.match(run('urls.reglamentos'),/dt\.gob\.cl.*99186/);
 const html=script('index.html');
 const costs=html.split('<section id="costos"')[1].split('</section>')[0];
 assert.doesNotMatch(costs,/<(?:input|select|textarea)\b/);
});
