import test from 'node:test';
import assert from 'node:assert/strict';
import {diagnostic, observeSubmission, portalState} from './submission.mjs';

const origin = 'https://www.chiletrabajos.cl';
async function simulate() {
 let emit;
 const watch = await observeSubmission({
  send: async () => ({frameTree:{frame:{id:'main'}}}),
  subscribe: fn => { emit=fn; return () => {}; },
 },[origin]);
 const request = (id, frameId='main', url=origin+'/empleadores/publicar') =>
  emit('Network.requestWillBeSent',{requestId:id, frameId,request:{method:'POST',url}});
 const respond = (id,status) => emit('Network.responseReceived',{requestId:id,response:{status}});
 return {watch,emit,request,respond};
}

test('only the publication POST in the main frame counts, preserving its redirect',async()=>{
 const {watch,emit,request,respond}=await simulate();
 request('frame','iframe');
 request('external','main','https://example.invalid/empleadores/publicar');
 assert.deepEqual(watch.snapshot(),{transport:'unobserved'});
 request('real');
 emit('Network.requestWillBeSent',{requestId:'real',frameId:'main',request:{method:'GET'},redirectResponse:{status:303}});
 respond('real',200);
 assert.deepEqual(watch.snapshot(),{transport:'responded',httpStatus:303});
 request('again');
 assert.deepEqual(watch.snapshot(),{transport:'uncertain'});
});

test('network failures, other endpoints, and blocked responses stay distinguishable',async()=>{
 const {watch,emit,request}=await simulate();
 request('failed');
 emit('Network.loadingFailed',{requestId:'failed'});
 assert.equal(diagnostic(watch.snapshot()),'response_missing');
 request('other','main',origin+'/empleadores/otra');
 assert.equal(diagnostic(watch.snapshot()),'uncertain_post');
 for(const [httpStatus,reason] of [[401,'login'],[403,'forbidden'],[429,'rate_limited'],[500,'http_error']]){
  assert.equal(diagnostic({httpStatus}),reason);
 }
});

test('only explicit active labels authorize a public link',()=>{
 for(const [status,state] of [['Activa','published'],['No publicada','registered'],['Inactiva','inactive'],
  ['En revisión','under_review'],['Rechazado','rejected'],['Activa pendiente','registered']]){
  assert.equal(portalState(status),state);
 }
});
