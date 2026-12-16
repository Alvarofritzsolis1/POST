import {spawn} from 'node:child_process';
import {randomBytes} from 'node:crypto';
import {createServer} from 'node:http';
import {existsSync,readFileSync,mkdirSync} from 'node:fs';
import {join} from 'node:path';
import {homedir} from 'node:os';

const portal='https://www.chiletrabajos.cl';
const origin='http://127.0.0.1:8766';
const token=randomBytes(24).toString('hex');
const html=readFileSync(new URL('./index.html',import.meta.url),'utf8').replace('__TOKEN__',token);
const script=readFileSync(new URL('./portal.js',import.meta.url),'utf8');
const profile=join(process.env.LOCALAPPDATA||homedir(),'ChileBot-CDP');
const marker=join(profile,'DevToolsActivePort');
const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));
let browser, browserPort, target, state={busy:false,message:'Listo. Abre Chiletrabajos e inicia sesión.'};

function executable(){
 const roots=[process.env['ProgramFiles(x86)'],process.env.ProgramFiles,process.env.LOCALAPPDATA].filter(Boolean);
 return roots.flatMap(root=>['Microsoft/Edge/Application/msedge.exe','Google/Chrome/Application/chrome.exe'].map(app=>join(root,app))).find(existsSync)
   || (process.platform==='win32'?null:'/usr/bin/chromium');
}

async function openTab(){
 if(browser?.exitCode!==null || !browserPort){
  const exe=executable();
  if(!exe)throw Error('Instala Microsoft Edge o Google Chrome.');
  mkdirSync(profile,{recursive:true});
  const previous=existsSync(marker)?readFileSync(marker,'utf8'):'';
  browser=spawn(exe,['--no-first-run','--remote-debugging-port=0','--user-data-dir='+profile,'about:blank'],{stdio:'ignore'});
  browser.on('error',()=>{browserPort=null});
  browserPort=null;
  for(let i=0;i<50;i++){
   const current=existsSync(marker)?readFileSync(marker,'utf8'):'';
   if(current && current!==previous){
    browserPort=Number(current.split('\n')[0]);
    break;
   }
   await sleep(200);
  }
  if(!browserPort)throw Error('No se pudo iniciar el navegador de ChileBot. Cierra su ventana y vuelve a intentar.');
 }
 const response=await fetch('http://127.0.0.1:'+browserPort+'/json/list',{signal:AbortSignal.timeout(3500)});
 const pages=(await response.json()).filter(tab=>tab.type==='page');
 target=pages.find(tab=>tab.id===target?.id)||pages.find(tab=>tab.url.startsWith(portal+'/empleadores/'))||pages[0];
 if(!target)throw Error('Abre una pestaña en el navegador de ChileBot.');
 return connect(target.webSocketDebuggerUrl);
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
  const message=JSON.parse(event.data);
  pending.get(message.id)?.(message);
 };
 function send(method,params={}){
  return new Promise((resolve,reject)=>{
   if(ws.readyState!==WebSocket.OPEN){reject(Error('El navegador se desconectó.'));return}
   const id=++next;
   const timer=setTimeout(()=>{pending.delete(id);reject(Error('El navegador dejó de responder.'))},8000);
   pending.set(id,message=>{
    clearTimeout(timer);
    pending.delete(id);
    if(message.error)reject(Error('El navegador rechazó la operación.'));
    else resolve(message.result);
   });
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

async function run(offer){
 let tab;
 try{
  tab=await openTab();
  await tab.send('Page.bringToFront');
  if(!offer){
   await tab.send('Page.navigate',{url:portal+'/empleadores/index'});
   return 'Portal abierto. Inicia sesión en el navegador de ChileBot.';
  }
  const location=await evaluate(tab,'location.href');
  if(!location?.startsWith(portal+'/empleadores/'))
    await tab.send('Page.navigate',{url:portal+'/empleadores/publicar'});
  else {
   const onForm=await evaluate(tab,'('+script+')(null,'+JSON.stringify(portal)+')');
   if(!onForm?.ready)await tab.send('Page.navigate',{url:portal+'/empleadores/publicar'});
  }
  state.message='Esperando el formulario. Si el portal pide acceso, inicia sesión y abre Publicar Oferta.';
  const deadline=Date.now()+120000;
  while(Date.now()<deadline){
   try{
    const probe=await evaluate(tab,'('+script+')(null,'+JSON.stringify(portal)+')');
    if(probe?.ready)break;
   }catch(error){if(!error.message.includes('formulario cambió'))throw error}
   await sleep(750);
  }
  const result=await evaluate(tab,'('+script+')('+JSON.stringify(offer)+','+JSON.stringify(portal)+')');
  if(!result?.ready){
   return result?.error || 'El formulario de publicación no estuvo disponible. Revisa la sesión.';
  }
  return 'Vista previa preparada en Chiletrabajos. Revisa allí los datos y el plan gratuito. La oferta todavía no se ha enviado.';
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
 if(request.method==='GET'&&request.url==='/status')return json(response,200,state);
 if(request.method!=='POST'||!['/open','/preview'].includes(request.url))return json(response,404,{message:'Ruta no disponible.'});
 if(request.headers.origin!==origin||request.headers['x-chilebot']!==token)return json(response,403,{message:'Solicitud no autorizada.'});
 try{
  let body='';
  for await(const chunk of request){body+=chunk;if(body.length>30000)throw Error('Los datos superan el tamaño permitido.')}
  const offer=request.url==='/preview'?validate(JSON.parse(body)):null;
  if(state.busy)return json(response,409,{message:'Hay una operación en curso.'});
  state={busy:true,message:'Abriendo el navegador…'};
  json(response,202,state);
  run(offer).then(message=>{state={busy:false,message}});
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
