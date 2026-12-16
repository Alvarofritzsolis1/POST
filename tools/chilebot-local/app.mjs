import {spawn} from 'node:child_process';
import {createHash,randomBytes} from 'node:crypto';
import {createServer} from 'node:http';
import {existsSync,readFileSync,mkdirSync} from 'node:fs';
import {readFile,mkdir,writeFile} from 'node:fs/promises';
import {join} from 'node:path';
import {homedir} from 'node:os';

const portal='https://www.chiletrabajos.cl';
const origin='http://127.0.0.1:8766';
const token=randomBytes(24).toString('hex');
const html=readFileSync(new URL('./index.html',import.meta.url),'utf8').replace('__TOKEN__',token);
const script=readFileSync(new URL('./portal.js',import.meta.url),'utf8');
const sessionScript=readFileSync(new URL('./session.js',import.meta.url),'utf8');
const demoHtml=readFileSync(new URL('./demo.html',import.meta.url),'utf8');
const demoPath='/empleadores/demo';
const demoOffer={
 titulo:'Carpintero de obra',
 empresa:'Empresa de ejemplo',
 email:'carpintero@example.invalid',
 vacantes:'1',
 ubicacion:'Santiago',
 categoria:'Operarios',
 pais:'Chile',
 tipo_trabajo:'Full-time',
 confidencial:'No',
 descripcion:'Oferta ficticia para probar el rellenado. Funciones de ejemplo: medir, cortar y montar piezas de madera.',
};
const profile=join(process.env.LOCALAPPDATA||homedir(),'ChileBot-CDP');
const marker=join(profile,'DevToolsActivePort');
const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));
let target, prepared, state={busy:false,message:'Listo para preparar un aviso.'};
const previewLifetime=10*60*1000;

function executable(){
 const roots=[process.env['ProgramFiles(x86)'],process.env.ProgramFiles,process.env.LOCALAPPDATA].filter(Boolean);
 return roots.flatMap(root=>['Microsoft/Edge/Application/msedge.exe','Google/Chrome/Application/chrome.exe'].map(app=>join(root,app))).find(existsSync)
   || (process.platform==='win32'?null:'/usr/bin/chromium');
}

async function activePort(){
 try{
  const [port, endpoint]=(await readFile(marker,'utf8')).trim().split(/\r?\n/);
  if(!/^\d{1,5}$/.test(port) || +port<1 || +port>65535 || !/^\/devtools\/browser\/[\da-f-]+$/i.test(endpoint))return null;
  const response=await fetch('http://127.0.0.1:'+port+'/json/version',{signal:AbortSignal.timeout(1000)});
  const {webSocketDebuggerUrl}=await response.json();
  return webSocketDebuggerUrl==='ws://127.0.0.1:'+port+endpoint ? Number(port) : null;
 }catch{
  return null;
 }
}

async function getTab(port,targetId){
 const response=await fetch('http://127.0.0.1:'+port+'/json/list',{signal:AbortSignal.timeout(3500)});
 const pages=(await response.json()).filter(tab=>tab.type==='page');
 if(targetId){
  const page=pages.find(tab=>tab.id===targetId);
  if(!page)throw Error('No se pudo abrir la pestaña de prueba.');
  return {...await connect(page.webSocketDebuggerUrl), id:page.id, port};
 }
 const isPortal=tab=>tab.url.startsWith(portal+'/empleadores/');
 target=pages.find(tab=>tab.id===target?.id && isPortal(tab))||pages.find(isPortal)
  ||pages.find(tab=>tab.id===target?.id)||pages[0];
 if(!target)throw Error('Abre una pestaña en el navegador de ChileBot.');
 return {...await connect(target.webSocketDebuggerUrl), id:target.id, port};
}

async function openBrowser(){
 let browserPort=await activePort();
 if(!browserPort){
  const exe=executable();
  if(!exe)throw Error('Instala Microsoft Edge o Google Chrome.');
  mkdirSync(profile,{recursive:true});
  const browser=spawn(exe,['--no-first-run','--remote-debugging-port=0','--user-data-dir='+profile,'about:blank'],{stdio:'ignore'});
  let failed=false;
  browser.on('error',()=>{failed=true});
  for(let i=0;i<50&&!failed;i++){
   browserPort=await activePort();
   if(browserPort)break;
   await sleep(200);
  }
  if(!browserPort)throw Error('No se pudo iniciar el navegador de ChileBot. Cierra su ventana y vuelve a intentar.');
 }
 return browserPort;
}

async function openTab(){
 return getTab(await openBrowser());
}

async function connect(url){
 const ws=new WebSocket(url);
 await new Promise((resolve,reject)=>{
  const timer=setTimeout(()=>{ws.close();reject(Error('Se agotó el tiempo de conexión al navegador.'))},5000);
  ws.onopen=()=>{clearTimeout(timer);resolve()};
  ws.onerror=()=>{clearTimeout(timer);reject(Error('No se pudo conectar al navegador.'))};
 });
 let next=0;
 const pending=new Map();
 ws.onmessage=event=>{
  if(typeof event.data!=='string')return;
  let message;
  try{
   message=JSON.parse(event.data);
  }catch{
   return;
  }
  const id=message?.id;
  if(!Number.isSafeInteger(id))return;
  const request=pending.get(id);
  if(!request)return;
  pending.delete(id);
  clearTimeout(request.timer);
  if(message.error)request.reject(Error('El navegador rechazó la operación.'));
  else request.resolve(message.result);
 };
 ws.onclose=()=>{
  for(const request of pending.values()){
   clearTimeout(request.timer);
   request.reject(Error('El navegador se desconectó.'));
  }
  pending.clear();
 };
 function send(method,params={}){
  return new Promise((resolve,reject)=>{
   if(ws.readyState!==WebSocket.OPEN){reject(Error('El navegador se desconectó.'));return}
   const id=++next;
   const timer=setTimeout(()=>{pending.delete(id);reject(Error('El navegador dejó de responder.'))},8000);
   pending.set(id,{timer,resolve,reject});
   ws.send(JSON.stringify({id,method,params}));
  });
 }
 return {send,close:()=>ws.close()};
}

async function evaluate(tab,expression){
 const result=await tab.send('Runtime.evaluate',{expression,returnByValue:true});
 if(result.exceptionDetails)throw Error('El formulario cambió mientras se revisaba.');
 return result.result.value;
}

function inspectForm(tab, offer, expectedOrigin, mode='preview'){
 return evaluate(tab,'('+script+')('+JSON.stringify(offer)+','+JSON.stringify(expectedOrigin)+','+JSON.stringify(mode)+')');
}

function preparedToken(){
 return prepared && Date.now()<prepared.expires ? prepared.token : null;
}

async function publishPrepared(){
 const draft=prepared;
 prepared=null;
 let tab;
 let reserved=false;
 try{
  const port=await activePort();
  if(port!==draft.port)return 'Se cerró el navegador de ChileBot. Prepara una nueva vista previa.';
  tab=await getTab(port,draft.tabId);
  if(await evaluate(tab,sessionExpression)!=='connected')return 'Inicia sesión y prepara una nueva vista previa.';
  const check=await inspectForm(tab,draft.offer,portal,'check');
  if(!check?.ready)return check?.error||'El formulario cambió. Prepara una nueva vista previa.';

  const attempts=join(profile,'chiletrabajos-attempts');
  await mkdir(attempts,{recursive:true});
  const key=createHash('sha256').update(draft.requirementId
   ? 'galant:'+draft.requirementId
   : JSON.stringify(draft.offer)).digest('hex');
  try{
   await writeFile(join(attempts,key),new Date().toISOString(),{flag:'wx'});
   reserved=true;
  }catch(error){
   if(error.code==='EEXIST')return 'Ya se registró un intento para este aviso. Revisa Ofertas creadas antes de volver a enviarlo.';
   throw error;
  }

  await tab.send('Page.bringToFront');
  const result=await inspectForm(tab,draft.offer,portal,'publish');
  if(!result?.ready)return (result?.error||'El formulario cambió.')+' Revisa Ofertas creadas antes de reintentar.';
  return 'Se activó Finalizar y Publicar Oferta. Confirma el resultado y el ID o enlace en Ofertas creadas.';
 }catch(error){
  return reserved?'Resultado del envío pendiente. Revisa Ofertas creadas antes de reintentar.':error.message;
 }finally{
  tab?.close();
 }
}

async function runDemo(){
 let source, demo;
 try{
  const port=await openBrowser();
  source=await getTab(port);
  const {targetId}=await source.send('Target.createTarget',{url:origin+demoPath});
  demo=await getTab(port,targetId);
  await demo.send('Page.bringToFront');
  for(let attempt=0;attempt<20;attempt++){
   const probe=await inspectForm(demo,null,origin).catch(()=>null);
   if(probe?.ready){
    const result=await inspectForm(demo,demoOffer,origin);
    if(!result?.ready)return result?.error||'No se completó la prueba local.';
    await evaluate(demo,"document.querySelector('#demo-status').textContent='Prueba completada · Publicación Gratuita · $0'");
    return 'Ejemplo completado en una pestaña local. No se envió ninguna oferta.';
   }
   if(probe?.error)return probe.error;
   await sleep(225);
  }
  return 'No se abrió el formulario de prueba local.';
 }catch(error){
  return error.message;
 }finally{
  source?.close();
  demo?.close();
 }
}

const sessionExpression='('+sessionScript+')('+JSON.stringify(portal)+')';
async function connectionStatus(){
 const port=await activePort();
 if(!port)return 'closed';
 let tab;
 try{
  tab=await getTab(port);
  return await evaluate(tab,sessionExpression);
 }catch{
  return 'unknown';
 }finally{
  tab?.close();
 }
}

const required=['titulo','vacantes','empresa','email','ubicacion','categoria','pais','tipo_trabajo','confidencial','descripcion'];
function validate(data){
 if(!data || typeof data!=='object' || Array.isArray(data))throw Error('Datos inválidos.');
 const allowed=[...required,'telefono','inicio','duracion','salario','curriculums','ocultar_email','inclusion','pretension','disponibilidad'];
 const offer=Object.fromEntries(allowed.filter(key=>typeof data[key]==='string').map(key=>[key,data[key].trim()]));
 if(required.some(key=>!offer[key]))throw Error('Completa todos los datos obligatorios.');
 if(!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(offer.email)||!/^[1-9]\d{0,3}$/.test(offer.vacantes))throw Error('Revisa el correo y la cantidad de vacantes.');
 if(/\b(prueba|fictici[ao]s?)\b/i.test([offer.titulo,offer.empresa,offer.descripcion].join(' '))||/\.invalid$/i.test(offer.email))throw Error('Las ofertas ficticias no se publican.');
 return offer;
}

async function run(offer,requirementId){
 let tab;
 try{
  tab=await openTab();
  await tab.send('Page.bringToFront');
  if(!offer){
   if(await evaluate(tab,sessionExpression)==='unknown'){
    await tab.send('Page.navigate',{url:portal+'/empleadores/bienvenido'});
   }
   return 'Chiletrabajos abierto en el navegador de ChileBot.';
  }
  const location=await evaluate(tab,'location.href');
  if(!location?.startsWith(portal+'/empleadores/'))
    await tab.send('Page.navigate',{url:portal+'/empleadores/publicar'});
  else {
   const onForm=await inspectForm(tab,null,portal);
   if(!onForm?.ready)await tab.send('Page.navigate',{url:portal+'/empleadores/publicar'});
  }
  state.message='Esperando el formulario. Si el portal pide acceso, inicia sesión y abre Publicar Oferta.';
  const deadline=Date.now()+120000;
  while(Date.now()<deadline){
   try{
    const probe=await inspectForm(tab,null,portal);
    if(probe?.ready)break;
   }catch(error){if(!error.message.includes('formulario cambió'))throw error}
   await sleep(750);
  }
  const result=await inspectForm(tab,offer,portal);
  if(!result?.ready){
   return result?.error || 'El formulario de publicación no estuvo disponible. Revisa la sesión.';
  }
  const available=await inspectForm(tab,offer,portal,'check');
  if(available?.ready&&await evaluate(tab,sessionExpression)==='connected'){
   prepared={token:randomBytes(24).toString('hex'), offer, requirementId, tabId:tab.id, port:tab.port, expires:Date.now()+previewLifetime};
  }
  return 'Vista previa preparada en Chiletrabajos. Revisa los datos y el plan gratuito antes de confirmar.';
 }catch(error){
  return error.message;
 }finally{tab?.close()}
}

function json(response,status,data){
 response.writeHead(status,{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store'});
 response.end(JSON.stringify(data));
}
const server=createServer(async(request,response)=>{
 if(request.headers.host!=='127.0.0.1:8766')return json(response,403,{message:'Solo acceso local.'});
 if(request.method==='GET'&&request.url==='/'){
  response.writeHead(200,{'Content-Type':'text/html; charset=utf-8','Cache-Control':'no-store'});return response.end(html);
 }
 if(request.method==='GET'&&request.url===demoPath){
  response.writeHead(200,{
   'Content-Type':'text/html; charset=utf-8',
   'Cache-Control':'no-store',
   'Content-Security-Policy':"default-src 'none'; style-src 'unsafe-inline'; form-action 'none'; frame-ancestors 'none'",
  });
  return response.end(demoHtml);
 }
 if(request.method==='GET'&&request.url==='/status'){
  const connection=await connectionStatus();
  return json(response,200,{...state,connection,preparedToken:preparedToken()});
 }
 if(request.method!=='POST'||!['/open','/preview','/demo','/publish'].includes(request.url))return json(response,404,{message:'Ruta no disponible.'});
 if(request.headers.origin!==origin||request.headers['x-chilebot']!==token)return json(response,403,{message:'Solicitud no autorizada.'});
 try{
  let body='';
  for await(const chunk of request){body+=chunk;if(body.length>30000)throw Error('Los datos superan el tamaño permitido.')}
  if(state.busy)return json(response,409,{message:'Hay una operación en curso.'});
  const input=request.url==='/preview'?JSON.parse(body):null;
  const offer=input?validate(input):null;
  if(request.url==='/preview'&&!offer)throw Error('Datos inválidos.');
  const requirementId=typeof input?.requirementId==='string'&&/^[a-z0-9-]{1,100}$/i.test(input.requirementId)
   ? input.requirementId
   : null;
  if(request.url==='/publish'){
   const confirmation=JSON.parse(body);
   const ready=preparedToken();
   if(!ready||confirmation?.token!==ready||confirmation?.confirmed!==true){
    return json(response,409,{message:'Revisa una vista previa vigente y vuelve a confirmar el envío.'});
   }
  }
  if(request.url==='/preview')prepared=null;
  state={busy:true,message:'Abriendo el navegador…'};
  json(response,202,state);
  const operation=request.url==='/publish'?publishPrepared():request.url==='/demo'?runDemo():run(offer,requirementId);
  operation.then(message=>{state={busy:false,message}});
 }catch(error){json(response,400,{message:error.message})}
});
server.listen(8766,'127.0.0.1',()=>{
 console.log('Abre '+origin+' para usar ChileBot. Mantén abierta esta consola.');
 if(process.platform==='win32'){
  const panel=spawn('explorer.exe',[origin],{stdio:'ignore'});
  panel.on('error',()=>{});
 }
});
server.on('error',error=>{console.error(error.code==='EADDRINUSE'?'Cierra la versión anterior de ChileBot. El puerto 8766 está ocupado.':error.message);process.exitCode=1});
