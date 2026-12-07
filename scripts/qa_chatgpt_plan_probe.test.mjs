import {test} from 'node:test';
import assert from 'node:assert/strict';
import {probe} from './qa_chatgpt_plan_probe.mjs';

const env={GALANT_SIWC_APPROVED:'true',GALANT_SIWC_NO_PAID_CREDITS:'true',GALANT_SIWC_GRANTED_SCOPES:'chatgpt.tokens.use.direct',GALANT_SIWC_ACCESS_TOKEN:'test-only-not-real',GALANT_SIWC_MODEL:'test-model'};
function mock(mode='ok') {
  return async (url,opts)=>{
    if(url.endsWith('/models')) return Response.json({models:[{visibility:'list',slug:'test-model'}]});
    const body=JSON.parse(opts.body);
    assert.equal(body.store,false); assert.equal(body.stream,true);
    const nonce=body.input[0].content.split(' ').at(-1);
    const events=[{type:'response.output_text.delta',delta:nonce}];
    if(mode==='limit') events.push({type:'response.failed',response:{error:{code:'subscription_sharing_usage_limit_exceeded'}}});
    if(mode==='ok') events.push({type:'response.completed',response:{status:'completed',id:'synthetic-id',model:'test-model'}});
    return new Response(events.map(e=>'data: '+JSON.stringify(e)+'\n\n').join(''),{headers:{'content-type':'text/event-stream'}});
  };
}
test('no network before approval',async()=>{assert.equal((await probe({},()=>assert.fail('network'))).code,'approval_or_credit_settings_pending');});
test('no network without inference scope',async()=>{assert.equal((await probe({...env,GALANT_SIWC_GRANTED_SCOPES:''},()=>assert.fail('network'))).code,'inference_scope_missing');});
test('no traditional API key',async()=>{assert.equal((await probe({...env,GALANT_SIWC_ACCESS_TOKEN:'sk-fake'},()=>assert.fail('network'))).code,'oauth_token_required');});
test('completed synthetic inference',async()=>{assert.equal((await probe(env,mock())).status,'verified');});
test('partial stream cannot verify',async()=>{assert.equal((await probe(env,mock('partial'))).status,'not_verified');});
test('quota error after text cannot verify',async()=>{assert.equal((await probe(env,mock('limit'))).code,'subscription_sharing_usage_limit_exceeded');});
