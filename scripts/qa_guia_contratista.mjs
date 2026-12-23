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
