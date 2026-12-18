import {createServer} from 'node:http';
import {spawn} from 'node:child_process';
import {timingSafeEqual} from 'node:crypto';
import {chmod, lstat, mkdir, open, readFile, rename, unlink, writeFile} from 'node:fs/promises';
import {basename,join} from 'node:path';
import {observeSubmission,readFeedback,portalState,diagnostic} from './submission.mjs';
import {connect,evaluate} from '../chilebot-local/cdp.mjs';
import {readPublication} from './listing.mjs';

// Installed releases live under /opt/galant-chiletrabajos/<commit>/tools/.
const revision=basename(new URL('../../',import.meta.url).pathname);
const build=/^[0-9a-f]{40}$/.test(revision)?revision:'unbuilt';
let lastSubmission;
const probing=process.argv[2]==='--check-selected-plan';
const checking=probing||process.argv[2]==='--check-portal';
const site='https://www.chiletrabajos.cl';
const origins=[site,'https://chiletrabajos.cl'];
// Match the host of the employer login form even when its session is host-only.
const employer=site+'/empleadores/';
const hostname=process.env.CHILETRABAJOS_BIND||'127.0.0.1';
const port=Number(process.env.CHILETRABAJOS_PORT||8767);
const secret=process.env.CHILETRABAJOS_WORKER_TOKEN||'';
const dataDir=process.env.CHILETRABAJOS_DATA_DIR;
const chrome=process.env.CHILETRABAJOS_CHROMIUM||'/usr/bin/chromium';
if(typeof WebSocket!=='function')throw Error('El worker requiere Node.js 22 o superior.');
if((!checking&&secret.length<32)||!dataDir||!Number.isInteger(port)||port<1||port>65535){
 throw Error('Configura el directorio, el puerto y el token privado del worker.');
}
const profile=join(dataDir,'profile');
const records=join(dataDir,'attempts');
await mkdir(profile,{recursive:true,mode:0o700});
await mkdir(records,{recursive:true,mode:0o700});
const script=await readFile(new URL('../chilebot-local/portal.js',import.meta.url),'utf8');
const sessionScript=await readFile(new URL('../chilebot-local/session.js',import.meta.url),'utf8');
const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms));
let browser, mainTarget, occupied=false, loginDeadline=0;
// A fresh listing can request login while an old tab still shows a logout link.
let loginRequired=false;

async function browserPort(){
 try{
  const [number,path]=(await readFile(join(profile,'DevToolsActivePort'),'utf8')).trim().split(/\r?\n/);
  if(!/^\d{1,5}$/.test(number)||+number<1||+number>65535||!/^\/devtools\/browser\/[\da-f-]+$/i.test(path))return;
  const data=await fetch('http://127.0.0.1:'+number+'/json/version',{signal:AbortSignal.timeout(1000)}).then(r=>r.json());
  if(data.webSocketDebuggerUrl==='ws://127.0.0.1:'+number+path)return +number;
 }catch{
  return;
 }
}

async function tab(port,id){
 const pages=await fetch('http://127.0.0.1:'+port+'/json/list',{signal:AbortSignal.timeout(2000)}).then(r=>r.json());
 const page=id?pages.find(row=>row.id===id&&row.type==='page'):pages.find(row=>row.type==='page');
 if(!page)throw Error('No se encontró el navegador de empleador.');
 const base='ws://127.0.0.1:'+port+'/devtools/page/';
 if(page.webSocketDebuggerUrl!==base+page.id)throw Error('Destino de navegador inesperado.');
 return {...await connect(page.webSocketDebuggerUrl), id:page.id};
}

async function openBrowser(){
 let port=await browserPort();
 if(!port){
  if(!browser||browser.exitCode!==null||browser.signalCode!==null){
   browser=spawn(chrome,['--no-first-run','--remote-debugging-address=127.0.0.1','--remote-debugging-port=0',
    '--user-data-dir='+profile,'--window-size=1200,900','about:blank'],{stdio:'ignore'});
   browser.on('error',()=>{browser=null});
  }
  for(let i=0;i<40&&!port&&browser;i++){
   await wait(250);
   port=await browserPort();
  }
 }
 if(!port)throw Error('El navegador del servidor no está disponible.');
 const page=mainTarget?await tab(port,mainTarget).catch(()=>tab(port)):await tab(port);
 mainTarget=page.id;
 return {...page,port};
}

const session=page=>evaluate(page,'('+sessionScript+')('+JSON.stringify(origins)+')');
const form=(page,offer,mode)=>evaluate(page,'('+script+')('+JSON.stringify(offer)+','+JSON.stringify(origins)+','+JSON.stringify(mode)+')');
const publicationPage=(page,title,mode)=>evaluate(page,
 '('+readPublication.toString()+')('+JSON.stringify(origins)+','+JSON.stringify(title)+','+JSON.stringify(mode)+')');

// Never log the actual destination, query string or page contents.
function destination(current){
 if(!origins.includes(current.origin))return 'external';
 const path=current.pathname.replace(/\/$/,'');
 if(/^\/empleadores\/(welcome|login)$/.test(path))return 'login';
 if(/^\/empleadores\/(bienvenido|inicio|dashboard)$/.test(path))return 'dashboard';
 if(/^\/empleadores\/(planes|plan|comprar|pago)(\/|$)/.test(path))return 'plans';
 if(/^\/empleadores\/(validar|verificar|validacion|verificacion|activar|confirmar)/.test(path))return 'verification';
 if(/^\/empleadores\/(perfil|empresa|datos|configuracion)/.test(path))return 'profile';
 if(/^\/empleadores\/publicar$/.test(path))return 'publish';
 if(/^\/empleadores\/ofertas$/.test(path))return 'offers';
 return 'other';
}
const redirects={
 login:'Chiletrabajos pidió iniciar sesión de nuevo.',
 dashboard:'Chiletrabajos volvió al panel del empleador. Revisa los avisos de la cuenta en el portal.',
 plans:'Chiletrabajos abrió la pantalla de planes. Revisa la disponibilidad de publicaciones gratuitas.',
 verification:'Chiletrabajos pidió verificar la cuenta de empleador. Completa la verificación en el portal.',
 profile:'Chiletrabajos abrió el perfil de empresa. Revisa los datos pendientes en el portal.',
 external:'Chiletrabajos salió del portal de empleadores.',
 other:'Chiletrabajos abrió otra pantalla. Revisa el panel del empleador.',
};
class RedirectError extends Error {
 constructor(reason){super(redirects[reason]||redirects.other);}
}

// Wait for the requested employer screen, not for every external image or ad.
// A different origin or a redirect to a different action never authorizes a click.
async function navigate(page,url){
 const expected=new URL(url);
 const login=expected.pathname==='/empleadores/welcome';
 const navigation=await page.send('Page.navigate',{url});
 if(navigation.errorText)throw Error('navigation');
 const started=Date.now();
 const deadline=started+(login?9500:15000);
 let lastRoute;
 while(Date.now()<deadline){
  await wait(200);
  const state=await evaluate(page,'[location.href,document.readyState]').catch(()=>null);
  if(!state || state[1]==='loading')continue;
  const current=new URL(state[0]);
  const matched=origins.includes(current.origin)&&current.pathname.replace(/\/$/,'')===expected.pathname;
  const route=matched?'expected':destination(current);
  if(checking&&lastRoute!==route){
   const host=current.origin===site?'www':current.origin===origins[1]?'bare':'other';
   console.log('EMPLOYER_ROUTE='+route+' HOST='+host);
  }
  lastRoute=route;
  if(!origins.includes(current.origin)||!current.pathname.startsWith('/empleadores/'))continue;
  const auth=await session(page).catch(()=>null);
  if(auth==='sign-in'){loginRequired=true;return auth;}
  if(auth==='connected')loginRequired=false;
  if(login&&auth==='connected')return auth;
  if(!matched){
   if(state[1]==='complete'&&['plans','verification','profile'].includes(route))throw new RedirectError(route);
   continue;
  }
  if(login&&state[1]==='complete')return auth;
  if(auth!=='connected')continue;
  if(expected.pathname==='/empleadores/publicar'){
   if(await evaluate(page,"!!document.querySelector('form#detalle_oferta button#botonguardar')"))return auth;
  }else if(expected.pathname==='/empleadores/ofertas'){
   const listing=await publicationPage(page,'','listing');
   if(listing)return auth;
   if(state[1]==='complete' && Date.now()-started>2500)return auth;
  }
 }
 if(lastRoute&&lastRoute!=='expected')throw new RedirectError(lastRoute);
 throw Error('screen');
}

function reference(id){
 if(typeof id!=='string'||!/^[a-z0-9-]{1,100}$/i.test(id))throw Error('Solicitud inválida.');
 return join(records,id+'.json');
}

async function record(id){
 const file=reference(id);
 try{
  const entry=JSON.parse(await readFile(file,'utf8'));
  // Old positive results could come from a title alone. Never trust those
  // as active or release their duplicate lock during an upgrade.
  if(entry.state==='published'&&!entry.receiptId){
   return {state:'verification_pending',attemptedAt:entry.attemptedAt,reason:'legacy_unverified'};
  }
  return entry;
 }
 catch(error){if(error.code==='ENOENT')return {state:'new'};throw error;}
}

async function save(id,value){
 const file=reference(id);
 const tmp=file+'.tmp';
 await writeFile(tmp,JSON.stringify(value),{mode:0o600,flush:true});
 await rename(tmp,file);
 const directory=await open(records,'r');
 try{await directory.sync()}finally{await directory.close()}
}

function publicRecord({state,attemptedAt,url,offerId,portalStatus,reason,checkedAt,transport,httpStatus}){
 return {state,attemptedAt,url,offerId,portalStatus,reason,checkedAt,transport,httpStatus};
}

async function inspectFeedback(page){
 const current=new URL(await evaluate(page,'location.href'));
 const route=destination(current);
 if(['plans','login','profile','verification'].includes(route))return route==='verification'?'challenge':route;
 return evaluate(page,'('+readFeedback.toString()+')('+JSON.stringify(origins)+')');
}

// A title only narrows the listing. Bind to the detail receipt and never
// promote another employer's or an earlier row just because the title matches.
async function evidence(list,pending){
 try{
  if(await navigate(list,employer+'ofertas')!=='connected')return {reason:'login'};
  const matches=await publicationPage(list,pending.title,'listing');
  if(!matches)return {reason:'listing_unreadable'};
  const baseline=new Set(pending.baseline.map(value=>String(value).match(/(\d+)\/?$/)?.[1]));
  if(baseline.has(undefined))return {reason:'missing_baseline'};
  const added=matches.filter(({offerId})=>!baseline.has(offerId));
  const {receiptId,transport,httpStatus}=pending;
  if(!receiptId){
   if(added.length>1)return {reason:'ambiguous'};
   if(added.length)return {reason:'unlinked_match'};
   // A linked 422 and visible field rejection with no new row can be
   // corrected, but never retry on a timeout, a missing event or a 5xx.
   if(transport==='responded'&&httpStatus===422&&pending.feedback==='portal_validation'){
    return {state:'correction_required',reason:'invalid_response'};
   }
   return {reason:diagnostic(pending)};
  }
  // A receipt alone cannot prove an older attempt had a successful response.
  if(!transport)return {reason:'legacy_unverified'};
  if(transport==='responded'&&!Number.isInteger(httpStatus))return {reason:'response_missing'};
  if(transport!=='responded'||!(httpStatus>=200&&httpStatus<400)){
   return {reason:diagnostic(pending)};
  }
  if(baseline.has(receiptId))return {reason:'existing_id'};
  const row=added.find(item=>item.offerId===receiptId);
  if(!row)return {reason:'receipt_pending'};
  if(!row.portalStatus)return {reason:'incomplete'};
  const {offerId,portalStatus}=row;
  const state=portalState(portalStatus);
  return {state,offerId,portalStatus,url:state==='published'?site+'/trabajo/'+offerId:undefined};
 }catch{
  return {reason:'listing_unavailable'};
 }
}

async function saveResult(id,pending,result){
 const next={...pending,state:'verification_pending',url:undefined,portalStatus:undefined,
  reason:undefined,checkedAt:new Date().toISOString(),...result};
 if(next.reason==='login')loginRequired=true;
 await save(id,next);
 return publicRecord(next);
}

async function openListing(page){
 const {targetId}=await page.send('Target.createTarget',{url:'about:blank',background:true});
 // Chrome can acknowledge a target before it appears in /json/list.
 try{
  for(let attempt=0;attempt<10;attempt++){
   const target=await tab(page.port,targetId).catch(()=>null);
   if(target){
    // A target may already be listed while its first document is still paused.
    // Require a turn of the blank tab's event loop before replacing that document.
    try{
     const ready=await target.send('Runtime.evaluate',{
      expression:"new Promise(resolve=>setTimeout(()=>resolve(location.href==='about:blank'),0))",
      awaitPromise:true,returnByValue:true,
     });
     if(ready.result?.value!==true)throw Error('target');
     return target;
    }catch(error){target.close();throw error;}
   }
   await wait(120);
  }
  throw Error('target');
 }
 catch(error){
  await page.send('Target.closeTarget',{targetId}).catch(()=>{});
  throw error;
 }
}

async function verify(id){
 const pending=await record(id);
 if(pending.state==='new'||pending.state==='correction_required'||pending.reason==='legacy_unverified')return publicRecord(pending);
 if(!Array.isArray(pending.baseline)||!pending.title)return publicRecord({...pending,state:'verification_pending',reason:'missing_baseline'});
 let page,list;
 try{
  page=await openBrowser();
  // A delayed receipt belongs only to the original tab, before any reuse.
  if(!pending.receiptId&&lastSubmission?.id===id&&lastSubmission.target===page.id&&
     lastSubmission.attemptedAt===pending.attemptedAt&&pending.transport==='responded'){
   const receipt=await publicationPage(page,pending.title,'receipt').catch(()=>null);
   if(receipt){pending.receiptId=receipt;await save(id,pending);}
  }
  list=await openListing(page);
  return await saveResult(id,pending,await evidence(list,pending));
 }catch{return publicRecord({...pending,state:'verification_pending',url:undefined,portalStatus:undefined,reason:'verification_unavailable'})}
 finally{
  if(list){await page?.send('Target.closeTarget',{targetId:list.id}).catch(()=>{});list.close();}
  page?.close();
 }
}

const failures={
 browser:'No se pudo abrir el navegador del servidor.',
 form:'No se pudo cargar el formulario de publicación de Chiletrabajos.',
 preview:'No se pudo completar el formulario de Chiletrabajos.',
 check:'No se pudo validar el formulario y el plan gratuito.',
 tab:'No se pudo abrir una segunda pestaña para revisar Ofertas creadas.',
 listing:'No se pudo cargar Ofertas creadas para comprobar duplicados.',
 record:'No se pudo guardar el registro de envío en el servidor.',
};

// Re-read without rewriting fields, changing plans or clicking. The portal
// may replace its initial $0 while the duplicate check is running.
const calculating = result => ['loading','missing','hidden','busy','empty'].includes(result?.totalStatus);
async function settledForm(page,offer){
 const deadline=Date.now()+3500;
 let since, last;
 do{
  last=await form(page,offer,'check');
  if(last?.ready){
   since??=Date.now();
   if(Date.now()-since>=600)return last;
  }else{
   if(!calculating(last))return last;
   since=undefined;
  }
  await wait(200);
 }while(Date.now()<deadline);
 return {error:last?.error||'El total del plan no se mantuvo en $0.'};
}

async function publish(body){
 const {id,offer}=body;
 const existing=await record(id);
 const correcting=existing.state==='correction_required'&&existing.attemptedAt&&body.retryOf===existing.attemptedAt;
 if(!correcting&&existing.state!=='new')return publicRecord(existing);
 if(existing.state==='new'&&body.retryOf)return {state:'validation_error',message:'Recarga el estado de la solicitud.'};
 lastSubmission=undefined;
 let page,list;
 let reserved=false, stage='browser';
 try{
  page=await openBrowser();
  stage='form';
  if(await navigate(page,employer+'publicar')!=='connected')return {state:'not_connected'};
  stage='preview';
  const prepared=await form(page,offer,'preview');
  if(!prepared?.ready&&!calculating(prepared))return {state:'validation_error',message:(prepared?.error||'No se encontró el formulario de Chiletrabajos.')+' No se envió el aviso.'};
  stage='check';
  const checked=await form(page,offer,'check');
  if(!checked?.ready&&!calculating(checked))return {state:'validation_error',message:(checked?.error||'El botón de publicación no está disponible.')+' No se envió el aviso.'};

  stage='tab';
  list=await openListing(page);
  stage='listing';
  if(await navigate(list,employer+'ofertas')!=='connected')return {state:'not_connected'};
  const before=await publicationPage(list,offer.titulo,'listing');
  if(!before)return {state:'validation_error',message:'No se pudo leer Ofertas creadas antes de publicar.'};

  if(correcting){
   const prior=new Set(existing.baseline);
   const rows=await publicationPage(list,existing.title,'listing');
   if(!rows||rows.some(row=>!prior.has(row.offerId))){
    return await saveResult(id,existing,{reason:'unlinked_match'});
   }
  }
  stage='check';
  const finalCheck=await settledForm(page,offer);
  if(!finalCheck?.ready)return {state:'validation_error',message:(finalCheck?.error||failures.check)+' No se envió el aviso.'};
  stage='record';
  const attemptedAt=new Date().toISOString();
  const pending={state:'verification_pending',attemptedAt,title:offer.titulo,baseline:before.map(row=>row.offerId)};
  const watch=await observeSubmission(page,origins);
  if(correcting){
   await save(id,pending);
  }else try{
   await writeFile(reference(id),JSON.stringify(pending),{flag:'wx',mode:0o600,flush:true});
   const directory=await open(records,'r');
   try{await directory.sync()}finally{await directory.close()}
  }catch(error){
   if(error.code==='EEXIST')return publicRecord(await record(id));
   throw error;
  }
  reserved=true;
  // portal.js only returns error/waiting BEFORE button.click(). An exception
  // or lost reply could follow a click and must never release the reservation.
  const result=await form(page,offer,'publish').catch(()=>null);
  if((result?.error||result?.waiting)&&watch.snapshot().transport==='unobserved'){
   watch.stop();
   if(correcting)await save(id,existing);
   else await unlink(reference(id));
   return {state:'validation_error',message:(result.error||'Cambió el formulario de Chiletrabajos.')+' No se envió el aviso.'};
  }
  lastSubmission={id,target:page.id,attemptedAt};
  const deadline=Date.now()+12000;
  // Observe the tab, not a new copy of the form. Do not repeat the click.
  let lastSnapshot='';
  do{
   await wait(350);
   const snapshot=watch.snapshot();
   const receipt=await publicationPage(page,offer.titulo,'receipt').catch(()=>null);
   if(receipt)pending.receiptId=receipt;
   const feedback=await inspectFeedback(page).catch(()=>undefined);
   if(feedback)pending.feedback=feedback;
   Object.assign(pending,snapshot);
   const key=JSON.stringify([snapshot,pending.receiptId,pending.feedback]);
   if(lastSnapshot!==key){await save(id,pending);lastSnapshot=key;}
   if(pending.receiptId&&pending.transport==='responded')break;
   if(pending.httpStatus>=400&&pending.feedback)break;
  }while(Date.now()<deadline);
  watch.stop();
  let outcome=await evidence(list,pending);
  if(outcome.reason==='receipt_pending'&&Date.now()<deadline){
   await wait(1200);
   outcome=await evidence(list,pending);
  }
  return await saveResult(id,pending,outcome);
 }catch(error){
  if(reserved)return publicRecord({...await record(id),reason:'verification_unavailable'});
  const reason=error instanceof RedirectError?error.message:failures[stage];
  return {state:'validation_error',stage,message:reason+' No se envió el aviso.'};
 }finally{
  if(list){await page?.send('Target.closeTarget',{targetId:list.id}).catch(()=>{});list.close();}
  page?.close();
 }
}

const loginURLs=new Set(origins.flatMap(origin=>['/empleadores/welcome','/empleadores/login'].map(path=>origin+path)));
function safeLoginInput(value){
 if(value?.kind==='click')return Number.isInteger(value.x)&&Number.isInteger(value.y)&&value.x>=0&&value.y>=0&&value.x<1200&&value.y<900;
 if(value?.kind==='text')return typeof value.text==='string'&&value.text.length>0&&value.text.length<=256;
 return value?.kind==='key'&&['Tab','Enter','Backspace','Escape'].includes(value.key);
}

async function login(action,input){
 lastSubmission=undefined;
 const page=await openBrowser();
 try{
  if(!loginRequired&&await session(page)==='connected'){loginDeadline=0;return {state:'connected'};}
  if(action==='open'){
   loginDeadline=Date.now()+10*60*1000;
   await page.send('Emulation.setDeviceMetricsOverride',{width:1200,height:900,deviceScaleFactor:1,mobile:false});
   await navigate(page,employer+'welcome');
  }
  if(await session(page)==='connected'){loginRequired=false;loginDeadline=0;return {state:'connected'};}
  if(Date.now()>loginDeadline||!loginURLs.has(await evaluate(page,'location.origin+location.pathname')))return {state:'not_connected'};
  if(action==='input'&&safeLoginInput(input)){
   if(input.kind==='click'){
    const point={x:input.x,y:input.y,button:'left',clickCount:1};
    for(const type of ['mousePressed','mouseReleased'])await page.send('Input.dispatchMouseEvent',{...point,type});
   }else if(input.kind==='text'){
    await page.send('Input.insertText',{text:input.text});
   }else{
    const windowsVirtualKeyCode={Tab:9,Enter:13,Backspace:8,Escape:27}[input.key];
    for(const type of ['keyDown','keyUp'])await page.send('Input.dispatchKeyEvent',{type,key:input.key,code:input.key,windowsVirtualKeyCode});
   }
  }
  if(await session(page)==='connected'){loginRequired=false;loginDeadline=0;return {state:'connected'};}
  if(!loginURLs.has(await evaluate(page,'location.origin+location.pathname')))return {state:'not_connected'};
  const image=await page.send('Page.captureScreenshot',{format:'jpeg',quality:65});
  return {state:'login',image:image.data};
 }finally{page.close()}
}

function json(response,status,data){
 response.writeHead(status,{'Content-Type':'application/json','Cache-Control':'no-store'});
 response.end(JSON.stringify(data));
}

function authorized(request){
 const given=Buffer.from(request.headers.authorization||'');
 const expected=Buffer.from('Bearer '+secret);
 return given.length===expected.length&&timingSafeEqual(given,expected);
}

async function body(request){
 let size=0;
 const chunks=[];
 for await(const chunk of request){
  size+=chunk.length;
  if(size>100000)throw Error('Solicitud demasiado grande.');
  chunks.push(chunk);
 }
 return JSON.parse(Buffer.concat(chunks).toString('utf8')||'{}');
}

// Private operator check. Never fill a field, click a button or disclose page data.
async function checkPortal(){
 let main, editor, list, stage='browser';
 try{
  const port=await browserPort();
  if(!port)throw Error();
  main={...await tab(port),port};
  const current=await session(main);
  console.log('EMPLOYER_SESSION='+(current==='connected'?'connected':current==='sign-in'?'login':'unknown'));
  stage='tab';
  editor=await openListing(main);
  stage='form';
  if(await navigate(editor,employer+'publicar')!=='connected')throw Error();
  const audit=await form(editor,null,'audit');
  if(!audit?.ready)throw Error();
  console.log('EMPLOYER_FREE_PLAN='+audit.freePlan+' INITIAL_TOTAL='+audit.totalStatus);
  console.log('EMPLOYER_FORM=ready');
  stage='tab';
  list=await openListing(main);
  stage='listing';
  if(await navigate(list,employer+'ofertas')!=='connected')throw Error();
  if(!await publicationPage(list,'','listing'))throw Error();
  console.log('EMPLOYER_LISTING=ready');
  // The default price can change while the second tab loads. This probe
  // deliberately leaves the default selection and every field untouched.
  stage='plan';
  await wait(750);
  const after=await form(editor,null,'audit');
  if(!after?.ready)throw Error();
  console.log('EMPLOYER_FREE_PLAN='+after.freePlan+' AFTER_LISTING_TOTAL='+after.totalStatus);
 }catch{
  console.error('EMPLOYER_CHECK_FAILED='+stage);
  process.exitCode=1;
 }finally{
  for(const target of [editor,list]){
   if(!target)continue;
   await main.send('Target.closeTarget',{targetId:target.id}).catch(()=>{});
   target.close();
  }
  main?.close();
 }
}

// Gate a change of the price reader on the real, authenticated portal.
// Never navigate or edit the original tab. Only select a plan in the
// disposable tab after disabling its network and blocking form submissions.
function logPlan(label,report){
 if(!report?.ready){console.log(label+'=unavailable');return;}
 const fields=['freePlan','totalStatus','node','source','row','adjacent','raw'];
 if(!fields.every(k=>typeof report[k]==='string'&&/^[a-z_]{1,18}$/.test(report[k])))throw Error();
 console.log(label+'='+report.freePlan+' TOTAL='+report.totalStatus+
  ' NODE='+report.node+' SOURCE='+report.source+' ROW='+report.row+' ADJACENT='+report.adjacent+
  ' RAW='+report.raw+' EXTRA='+!!report.extra+' BUTTON='+!!report.button+' PAYMENT='+!!report.pay+' BUSY='+!!report.busy+
  ' CHOICE='+!!report.checked+' LIMIT='+!!report.limit+' ALERT='+!!report.alerts+' ZERO_META='+!!report.meta+
  ' BLANK='+!!report.emptyText+' ROW_FREE='+!!report.rowFree+' LEAF='+!!report.primary);
}
async function checkSelectedPlan(){
 let main,editor,stage='browser',wrote=false;
 try{
  const port=await browserPort();
  if(!port)throw Error();
  main={...await tab(port),port};
  const existing=await form(main,null,'audit').catch(()=>null);
  logPlan('PLAN_EXISTING',existing);
  stage='editor';
  editor=await openListing(main);
  if(await navigate(editor,employer+'publicar')!=='connected')throw Error();
  await wait(800);
  const before=await form(editor,null,'audit');
  logPlan('PLAN_DEFAULT',before);
  if(!before?.ready||before.freePlan==='unavailable')throw Error();
  stage='isolate';
  await editor.send('Network.enable',{maxPostDataSize:0});
  await editor.send('Network.setBypassServiceWorker',{bypass:true});
  await editor.send('Network.setBlockedURLs',{urls:['*']});
  editor.subscribe((method,params)=>{
   if(method==='Network.requestWillBeSent'&&!['GET','HEAD','OPTIONS'].includes(params.request?.method))wrote=true;
  });
  stage='selection';
  let report=await form(editor,null,'probe-plan');
  logPlan('PLAN_IMMEDIATE',report);
  let since;
  const deadline=Date.now()+5500;
  do{
   if(!report?.ready||report.freePlan!=='selected'||wrote||report.blocked)break;
   if(report.totalStatus==='zero'){
    since??=Date.now();
    if(Date.now()-since>=1500)break;
   }else{
    if(!calculating(report))break;
    since=undefined;
   }
   await wait(200);
   report=await form(editor,null,'audit');
  }while(Date.now()<deadline);
  logPlan('PLAN_PROBE',report);
  if(wrote||report?.blocked){stage='blocked_write';throw Error();}
  stage='price';
  if(report?.freePlan!=='selected'||report.totalStatus!=='zero'||!since||Date.now()-since<1500)throw Error();
  if(existing?.freePlan==='selected'&&existing.totalStatus!=='zero'){stage='existing_total';throw Error();}
  console.log('PLAN_SELECTED_CHECK=verified_zero');
 }catch{
  console.error('PLAN_SELECTED_CHECK=failed STAGE='+stage);
  process.exitCode=1;
 }finally{
  if(editor){await main.send('Target.closeTarget',{targetId:editor.id}).catch(()=>{});editor.close();}
  main?.close();
 }
}

if(checking){
 if(probing)await checkSelectedPlan();
 else await checkPortal();
 process.exit(process.exitCode||0);
}

const server=createServer(async(request,response)=>{
 if(!authorized(request))return json(response,403,{state:'forbidden'});
 const url=new URL(request.url,'http://localhost');
 if(request.method==='GET'&&url.pathname==='/revision')return json(response,200,{build,occupied});
 if(request.method==='GET'&&url.pathname==='/record'){
  try{return json(response,200,publicRecord(await record(url.searchParams.get('id'))));}
  catch{return json(response,400,{state:'unavailable'});}
 }
 if(request.method==='GET'&&url.pathname==='/status'){
  const port=await browserPort();
  if(!port||loginRequired)return json(response,200,{state:'not_connected'});
  let page;
  try{
   page=await tab(port,mainTarget);
   return json(response,200,{state:await session(page)==='connected'?'connected':'not_connected'});
  }catch{return json(response,200,{state:'not_connected'});}
  finally{page?.close();}
 }
 if(request.method!=='POST'||!['/publish','/verify','/login/open','/login/frame','/login/input'].includes(url.pathname)){
  return json(response,404,{state:'unavailable'});
 }
 if(occupied)return json(response,409,{state:'busy'});
 occupied=true;
 try{
  const input=await body(request);
  if(['/publish','/verify'].includes(url.pathname)&&build!=='unbuilt'&&input.build!==build){
   return json(response,200,{state:'outdated'});
  }
  const result=url.pathname==='/publish'?await publish(input)
   :url.pathname==='/verify'?await verify(input.id)
    :await login(url.pathname.split('/').at(-1),input);
  return json(response,200,result);
 }catch{
  return json(response,400,{state:'unavailable'});
 }finally{occupied=false;}
});

// The VPS runs one systemd unit. Remove only a stale socket after a restart.
const socketPath=process.env.CHILETRABAJOS_SOCKET;
if(socketPath){
 try{
  if(!(await lstat(socketPath)).isSocket())throw Error('Ruta de socket ocupada.');
  await unlink(socketPath);
 }catch(error){if(error.code!=='ENOENT')throw error;}
 server.listen(socketPath,async()=>{await chmod(socketPath,0o660);});
}else{
 server.listen(port,hostname);
}
