// Local-only, interactive authentication test. Node 20+. No token persistence.
import {createServer} from 'node:http';
import {spawn} from 'node:child_process';
import {randomBytes,randomUUID,createHash,createPublicKey,verify,timingSafeEqual} from 'node:crypto';
import {mkdir,readFile,writeFile,rename} from 'node:fs/promises';
import {homedir} from 'node:os';
import {join} from 'node:path';
import {pathToFileURL} from 'node:url';
import {createInterface} from 'node:readline/promises';
import {probe} from './qa_chatgpt_plan_probe.mjs';

const issuer='https://auth.openai.com',resource='https://api.openai.com/v1';
const scopes='openid profile email offline_access resource.invoke chatgpt.tokens.use.direct';
const random=()=>randomBytes(32).toString('base64url');
const hash=s=>createHash('sha256').update(s).digest('base64url');
const same=(a,b)=>typeof a==='string'&&typeof b==='string'&&Buffer.byteLength(a)===Buffer.byteLength(b)&&timingSafeEqual(Buffer.from(a),Buffer.from(b));
const insist=(ok,code)=>{if(!ok)throw new Error(code)};
const parse=s=>JSON.parse(Buffer.from(s,'base64url').toString('utf8'));
export function authorization({host,client,state,nonce,verifier,redirect}){
  const url=new URL(issuer+'/api/accounts/authorize');
  url.search=new URLSearchParams({client_id:client||'dynamic_agent_client',ext_agent_host_id:host,response_type:'code',
    redirect_uri:redirect,scope:scopes,resource,state,nonce,code_challenge_method:'S256',code_challenge:hash(verifier),
    ...(!client?{agent_name_hint:'GALANT Personal Lab'}:{})}).toString();
  return url.href;
}
// No shell interpolation. Only open the expected official authorization URL.
export function browserCommand(url,platform=process.platform){
  const u=new URL(url);
  insist(u.origin===issuer&&u.pathname==='/api/accounts/authorize'&&!u.username&&!u.password,'invalid_browser_url');
  if(platform==='win32')return ['rundll32.exe',['url.dll,FileProtocolHandler',u.href]];
  if(platform==='darwin')return ['/usr/bin/open',[u.href]];
  if(platform==='linux')return ['xdg-open',[u.href]];
  throw new Error('unsupported_platform');
}
async function openBrowser(url){
  const [cmd,args]=browserCommand(url);
  return new Promise((resolve,reject)=>{
    const child=spawn(cmd,args,{shell:false,stdio:'ignore',windowsHide:true});
    child.once('error',reject);
    child.once('exit',code=>code===0?resolve():reject(new Error('browser_open_failed')));
  });
}
export function callback(url,state,client){
  const q=url.searchParams;
  insist(q.getAll('state').length===1&&same(q.get('state'),state),'invalid_state');
  insist(!q.has('error'),'consent_denied');
  insist(q.getAll('code').length===1&&q.get('code'),'missing_code');
  const issued=q.get('client_id')||client;
  insist(q.getAll('client_id').length<=1&&issued&&/^oaiapp_[A-Za-z0-9_-]+$/.test(issued)&&(!client||issued===client),'invalid_client');
  return {code:q.get('code'),client:issued};
}
export function validateIdToken(token,keys,client,nonce,expectedSubjectHash){
  insist(typeof token==='string'&&token.length<65536,'invalid_id_token');
  const parts=token.split('.');
  insist(parts.length===3,'invalid_id_token');
  const h=parse(parts[0]),p=parse(parts[1]);
  insist(h.alg==='RS256'&&typeof h.kid==='string'&&h.kid.length>0,'invalid_algorithm');
  const matching=keys.filter(k=>k.kid===h.kid);
  insist(matching.length===1,'invalid_signing_key');
  const k=matching[0];
  insist(k.kty==='RSA'&&(!k.alg||k.alg==='RS256')&&(!k.use||k.use==='sig'),'invalid_signing_key');
  insist(verify('RSA-SHA256',Buffer.from(parts[0]+'.'+parts[1]),createPublicKey({key:k,format:'jwk'}),Buffer.from(parts[2],'base64url')),'invalid_signature');
  const now=Math.floor(Date.now()/1000),aud=Array.isArray(p.aud)?p.aud:[p.aud];
  insist(p.iss===issuer&&aud.includes(client)&&(aud.length===1||p.azp===client)&&(!p.azp||p.azp===client),'invalid_issuer_or_audience');
  insist(Number.isFinite(p.exp)&&p.exp>now&&Number.isFinite(p.iat)&&p.iat<=now+5&&(!('nbf' in p)||Number.isFinite(p.nbf)&&p.nbf<=now+5),'invalid_token_time');
  insist(same(p.nonce,nonce)&&typeof p.sub==='string'&&p.sub.length>0,'invalid_nonce_or_subject');
  const subjectHash=hash(p.sub);
  insist(!expectedSubjectHash||same(expectedSubjectHash,subjectHash),'account_mismatch');
  return subjectHash;
}
async function json(url,options={}){
  const res=await fetch(url,{...options,redirect:'error',signal:AbortSignal.timeout(15000)});
  insist(res.ok,'provider_http_'+res.status);
  const raw=await res.text();insist(raw.length<=1048576,'response_too_large');return JSON.parse(raw);
}
async function main(){
  insist(process.stdin.isTTY&&process.stdout.isTTY,'interactive_local_terminal_required');
  const rl=createInterface({input:process.stdin,output:process.stdout});
  let server;
  try{
    const consent=await rl.question('Solo en tu PC personal, no en VPS compartido. ¿Confirmas uso exclusivo y elegibilidad oficial? Escribe SI: ');
    insist(consent==='SI','cancelled');
    const dir=join(homedir(),'.galant-personal-lab'),file=join(dir,'registration.json');
    await mkdir(dir,{recursive:true,mode:0o700});
    let reg;
    try{reg=JSON.parse(await readFile(file,'utf8'))}catch(e){if(e.code!=='ENOENT')throw e;reg={host:'urn:uuid:'+randomUUID()};await writeFile(file,JSON.stringify(reg),{flag:'wx',mode:0o600});}
    insist(/^urn:uuid:[a-f0-9-]{36}$/i.test(reg.host),'invalid_registration');
    const state=random(),nonce=random(),verifier=random();
    let resolveCode,rejectCode;
    const result=new Promise((resolve,reject)=>{resolveCode=resolve;rejectCode=reject;});
    // Avoid unhandled rejection while startup is in progress.
    result.catch(()=>{});
    let redirect;
    server=createServer((req,res)=>{
      const url=new URL(req.url,'http://127.0.0.1');
      res.setHeader('Cache-Control','no-store');res.setHeader('Referrer-Policy','no-referrer');
      res.setHeader('Content-Type','text/plain; charset=utf-8');
      if(req.method!=='GET'||url.pathname!=='/auth/callback'||req.headers.host!==new URL(redirect).host){res.writeHead(404).end('No disponible');return;}
      try{const value=callback(url,state,reg.client);res.end('Autorización recibida. Continúa en el terminal de GALANT.');resolveCode(value);}
      catch(e){res.writeHead(400).end('Autorización no válida. Revisa el terminal.');if(e.message==='consent_denied')rejectCode(e);}
    });
    await new Promise((resolve,reject)=>{server.once('error',reject);server.listen(0,'127.0.0.1',resolve)});
    redirect='http://127.0.0.1:'+server.address().port+'/auth/callback';
    const authUrl=authorization({host:reg.host,client:reg.client,state,nonce,verifier,redirect});
    console.log('Abriendo autorización oficial en tu navegador. No cierres esta ventana.');
    // Do not print the authorization URL unless automatic browser launch fails.
    void openBrowser(authUrl).catch(()=>console.log('No se abrió el navegador; abre en este PC (no compartas):\n'+authUrl));
    const timer=setTimeout(()=>rejectCode(new Error('authorization_timeout')),180000);
    let received;
    try{received=await result}finally{clearTimeout(timer);server.close();}
    const tokens=await json(issuer+'/api/accounts/oauth/token',{method:'POST',headers:{'Content-Type':'application/x-www-form-urlencoded'},body:new URLSearchParams({grant_type:'authorization_code',client_id:received.client,code:received.code,code_verifier:verifier,redirect_uri:redirect,resource})});
    const keys=await json(issuer+'/.well-known/jwks.json');
    const subjectHash=validateIdToken(tokens.id_token,keys.keys,received.client,nonce,reg.subjectHash);
    // Persist only registration identifiers, never ID/access/refresh tokens.
    const tmp=file+'.'+randomUUID();await writeFile(tmp,JSON.stringify({host:reg.host,client:received.client,subjectHash}),{flag:'wx',mode:0o600});await rename(tmp,file);
    const granted=(typeof tokens.scope==='string'?tokens.scope:'').split(/\s+/);
    console.log('Identidad OAuth verificada. Permiso de plan: '+(granted.includes('chatgpt.tokens.use.direct')?'otorgado':'no otorgado'));
    insist(granted.includes('chatgpt.tokens.use.direct')&&granted.includes('resource.invoke')&&typeof tokens.access_token==='string'&&tokens.token_type?.toLowerCase()==='bearer','inference_permission_missing');
    console.log('No se ha hecho ninguna inferencia. Verifica en ChatGPT que no se usarán créditos adicionales.');
    if(await rl.question('¿Confirmas que no hay créditos de pago ni recarga y quieres probar UNA respuesta ficticia? Escribe SI: ')!=='SI')return;
    const catalog=await json(resource+'/models',{headers:{Authorization:'Bearer '+tokens.access_token}});
    const models=catalog.models.filter(m=>m.visibility==='list'&&typeof m.slug==='string');
    models.forEach((m,i)=>console.log((i+1)+'. '+JSON.stringify(m.display_name||m.slug)));
    const index=Number(await rl.question('Número de modelo: '))-1;
    insist(Number.isInteger(index)&&models[index],'model_selection_required');
    const out=await probe({GALANT_SIWC_APPROVED:'true',GALANT_SIWC_NO_PAID_CREDITS:'true',GALANT_SIWC_GRANTED_SCOPES:granted.join(' '),GALANT_SIWC_ACCESS_TOKEN:tokens.access_token,GALANT_SIWC_MODEL:models[index].slug});
    console.log(JSON.stringify(out,null,2));if(out.status!=='verified')process.exitCode=1;
  }finally{server?.close();rl.close();}
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href)main().catch(e=>{console.error('No verificado: '+(/^[a-z_0-9]+$/.test(e.message)?e.message:'local_or_provider_error'));process.exitCode=1;});
