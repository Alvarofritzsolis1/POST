export async function connect(url){
 const ws=new WebSocket(url);
 await new Promise((resolve,reject)=>{
  const timer=setTimeout(()=>{ws.close();reject(Error('Se agotó el tiempo de conexión al navegador.'))},5000);
  ws.onopen=()=>{clearTimeout(timer);resolve()};
  ws.onerror=()=>{clearTimeout(timer);reject(Error('No se pudo conectar al navegador.'))};
 });
 let next=0;
 const pending=new Map();
 const listeners=new Set();
 ws.onmessage=event=>{
  if(typeof event.data!=='string')return;
  let message;
  try{
   message=JSON.parse(event.data);
  }catch{
   return;
  }
  if(message?.method){
   for(const listener of listeners)listener(message.method,message.params);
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
 return {send,subscribe(listener){listeners.add(listener);return ()=>listeners.delete(listener)},close:()=>ws.close()};
}

export async function evaluate(tab,expression){
 const result=await tab.send('Runtime.evaluate',{expression,returnByValue:true});
 if(result.exceptionDetails)throw Error('El formulario cambió mientras se revisaba.');
 return result.result.value;
}
