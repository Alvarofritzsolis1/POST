// GALANT: isolated, opt-in SIWC smoke test. Node 20+. No dependencies.
import { randomUUID } from 'node:crypto';
import { pathToFileURL } from 'node:url';

const endpoint = 'https://api.openai.com/v1';
const known = new Set(['subscription_sharing_user_not_eligible','subscription_sharing_usage_limit_exceeded','subscription_sharing_usage_unavailable','subscription_sharing_unsupported_capability','subscription_sharing_route_not_supported','subscription_sharing_invalid_user']);
const failure = (code, extra = {}) => ({status:'not_verified',provider:'chatgpt_plan',code,...extra});
const safeCode = (code) => known.has(code) ? code : 'provider_error';

export async function probe(env = process.env, request = fetch) {
  // Never infer consent or approval from login alone. These flags are operator attestations,
  // not proof of approval; actual OAuth token + completed inference are still required.
  if (env.GALANT_SIWC_APPROVED !== 'true' || env.GALANT_SIWC_NO_PAID_CREDITS !== 'true')
    return failure('approval_or_credit_settings_pending');
  if (!(env.GALANT_SIWC_GRANTED_SCOPES || '').split(/\s+/).includes('chatgpt.tokens.use.direct'))
    return failure('inference_scope_missing');
  const token = env.GALANT_SIWC_ACCESS_TOKEN;
  if (!token || token.startsWith('sk-')) return failure('oauth_token_required');
  const model = env.GALANT_SIWC_MODEL;
  if (!model) return failure('model_selection_required');
  const start = performance.now();
  const headers = {Authorization:'Bearer '+token};
  const signal = AbortSignal.timeout(30000);
  try {
    const catalog = await request(endpoint+'/models',{headers,signal,redirect:'error'});
    if (!catalog.ok) return failure(safeCode((await catalog.json().catch(()=>({}))).error?.code),{http:catalog.status});
    const models = (await catalog.json()).models;
    if (!Array.isArray(models) || !models.some(m=>m.visibility==='list' && m.slug===model))
      return failure('model_not_available');
    const nonce = 'GALANT-'+randomUUID();
    const res = await request(endpoint+'/responses',{method:'POST',headers:{...headers,'Content-Type':'application/json'},signal,redirect:'error',body:JSON.stringify({
      model,store:false,stream:true,input:[{role:'user',content:'Respond exactly with this synthetic test code: '+nonce}]
    })});
    if (!res.ok) return failure(safeCode((await res.json().catch(()=>({}))).error?.code),{http:res.status});
    if (!res.body || !res.headers.get('content-type')?.includes('text/event-stream')) return failure('invalid_stream');
    const decoder = new TextDecoder();
    let buffer='', output='', completed=null, terminalError=null, count=0;
    function handle(block) {
      const data=block.split('\n').filter(l=>l.startsWith('data:')).map(l=>l.slice(5).trimStart()).join('\n');
      if (!data || data==='[DONE]') return;
      const event=JSON.parse(data);
      if (event.type==='response.output_text.delta') output+=event.delta || '';
      if (event.type==='response.failed' || event.type==='response.incomplete' || event.type==='error')
        terminalError=safeCode(event.response?.error?.code || event.code);
      if (event.type==='response.completed') completed=event.response;
    }
    for await (const chunk of res.body) {
      count+=chunk.byteLength;
      if(count>1024*1024) return failure('stream_size_limit');
      buffer+=decoder.decode(chunk,{stream:true});
      let match;
      while((match=/\r?\n\r?\n/.exec(buffer))) {
        handle(buffer.slice(0,match.index).replace(/\r\n/g,'\n'));
        buffer=buffer.slice(match.index+match[0].length);
      }
    }
    buffer+=decoder.decode();
    if(buffer.trim()) handle(buffer.replace(/\r\n/g,'\n'));
    if(terminalError) return failure(terminalError);
    if(!completed || completed.status!=='completed' || typeof completed.id!=='string' || typeof completed.model!=='string')
      return failure('completion_not_confirmed');
    if(output.trim()!==nonce) return failure('synthetic_answer_mismatch');
    return {status:'verified',provider:'chatgpt_plan',requested_model:model,actual_model:completed.model,
      response_id:completed.id,request_id:res.headers.get('x-request-id'),elapsed_ms:Math.round(performance.now()-start),
      checked_at:new Date().toISOString(),fallback:false};
  } catch {
    return failure(signal.aborted?'timeout':'network_or_protocol_error');
  }
}

if(process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href) {
  const result=await probe();
  console.log(JSON.stringify(result,null,2));
  if(result.status!=='verified') process.exitCode=1;
}
