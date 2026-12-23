// Regeneración opcional con Node, @napi-rs/canvas, DejaVu Sans y ffmpeg (libx264).
const {createCanvas} = require('@napi-rs/canvas');
const {readFileSync, writeFileSync} = require('node:fs');
const {spawn} = require('node:child_process');
const {once} = require('node:events');
const path = require('node:path');
const root = path.resolve(__dirname, '../apps/frontend/public/contratista');
const videos = JSON.parse(readFileSync(path.join(root,'videos.js'),'utf8')
  .split('const videos = ')[1].trim().slice(0,-1).replace(/^  (\w+):/gm,'  "$1":'));
const canvas = createCanvas(800, 500), ctx = canvas.getContext('2d');
const ink='#192b40', white='#ffffff', gold='#ffbc32', orange='#f17732', blue='#457bea', mint='#00886a', red='#eb3840';
const colors={key:'#ffedbf',house:'#d6f3ed',screen:'#dceaff',helmet:'#ffedce',id:'#e6e2ff',lock:'#ffe1dd',list:'#dff4ef',folder:'#ffebcd',coins:'#dcf4e5'};
function rect(x,y,w,h,r,color,stroke=0){
  ctx.beginPath();ctx.roundRect(x,y,w,h,r);ctx.fillStyle=color;ctx.fill();
  if(stroke){ctx.strokeStyle=ink;ctx.lineWidth=stroke;ctx.stroke();}
}
function dot(x,y,r,color,stroke=0){rect(x-r,y-r,2*r,2*r,r,color,stroke);}
function line(points,color=ink,width=5){
  ctx.beginPath();ctx.moveTo(...points[0]);
  for(const xy of points.slice(1))ctx.lineTo(...xy);
  ctx.strokeStyle=color;ctx.lineWidth=width;ctx.stroke();
}
function text(str,x,y,size,color=ink,max=754){
  ctx.textAlign='center';ctx.textBaseline='middle';ctx.fillStyle=color;
  ctx.font='bold '+size+'px "DejaVu Sans"';ctx.fillText(str,x,y,max);
}
const ease=x=>1-(1-Math.min(1,Math.max(x,0)))**3;
function art(kind,t){
  const a=ease(t*1.6), b=ease(t-0.65), c=ease(t-1.6);
  ctx.lineCap=ctx.lineJoin='round';
  ctx.fillStyle='#142e441a';ctx.beginPath();ctx.ellipse(0,85,109,10,0,0,2*Math.PI);ctx.fill();
  ctx.save();ctx.translate(0, -35*(1-a));ctx.rotate(-.11*(1-a));
  switch(kind){
    case 'key':
      ctx.rotate(.5-b);rect(-25,-14,125,31,6,gold,6);
      rect(61,5,13,29,3,gold,5);rect(86,5,13,36,3,gold,5);
      dot(-51,0,48,gold,6);dot(-63,0,15,white,5);line([[3,-3],[83,-3]],white,5);break;
    case 'lock':
      rect(-43,-78-22*(1-b),86,108,42,ink);rect(-27,-62-22*(1-b),54,91,27,white);
      rect(-65,-23,130,92,16,gold,6);dot(0,13,12,ink);line([[0,18],[0,40]],ink,12);break;
    case 'id':
      ctx.rotate(-.11);rect(-109,-66,218,132,17,white,6);
      rect(-88,-42,67,84,10,'#dfeaff');dot(-55,-13,17,ink);rect(-81,8,52,30,[26,26,4,4],blue);
      for(let i=0;i<3;i++)rect(-3,-27+i*23,(i===1?57:86)*ease(t*1.6-.5*i),10,5,i===0?blue:ink);
      break;
    case 'screen':
      rect(-102,-77,204,140,12,white,6);rect(-118,56,236,18,9,blue,6);
      for(let i=0;i<3;i++)dot(-84+i*14,-60,4,[red,gold,mint][i]);
      rect(-82,-40,164,9,4,'#c6d6ec');rect(-82,-22,102,9,4,'#c6d6ec');
      rect(-60,2,120,38,10,b>.92?mint:blue);text(b>.92?'Listo':'Entrar',0,21,22,white);
      ctx.translate(101-b*71,63-b*45);
      line([[0,0],[13,38],[20,24],[32,38],[39,31],[27,18],[41,14],[0,0]],ink,6);
      ctx.fillStyle=white;ctx.fill();break;
    case 'helmet':
      rect(-92,-69,184,127,[92,92,6,6],gold,6);
      rect(-21,-78,42,101,[12,12,5,5],orange,6);
      line([[-53,-32],[-60,-10],[-60,9]],white,8);
      rect(-112,32,224,31,12,gold,6);rect(-97,41,164,6,3,white);break;
    case 'house':
      rect(-74,-22,148,94,6,white,6);rect(-46,0,44,43,3,'#a4d7ff',5);
      line([[-24,0],[-24,43]],ink,4);rect(18,4,38,68,4,gold,5);dot(43,38,4,ink);
      ctx.translate(0,-27*(1-b));line([[-95,-9],[0,-86],[95,-9]],ink,24);
      line([[-95,-9],[0,-86],[95,-9]],red,13);break;
    case 'folder':
      rect(-96,-55,107,60,11,orange,6);rect(-96,-39,193,107,9,orange,6);
      ctx.save();ctx.translate(0,-46*(1-b));ctx.rotate(-.09);
      rect(-67,-66,133,126,8,white,5);
      for(let i=0;i<3;i++)rect(-48,-43+i*19,94-i*10,7,3,blue);ctx.restore();
      rect(-103,-4,208,79,12,gold,6);rect(-82,13,59,9,4,white);break;
    case 'coins':
      for(let i=0;i<4;i++)rect(-89,46-i*25-65*(1-ease(2*t-i*.6)),111,26,10,gold,5);
      ctx.translate(42,-6-54*(1-c));dot(0,0,67,gold,6);dot(0,0,52,orange);
      text('$',0,0,72,white);break;
    case 'list':
      ctx.rotate(.07);rect(-72,-85,144,169,12,blue,5);rect(-60,-70,120,143,6,white);
      rect(-31,-92,62,32,10,gold,5);
      for(let i=0;i<3;i++){
        const y=i*35-33;rect(-9,y,54,8,4,ink);
        if(t>i*.55+.35)line([[-46,y],[-39,y+9],[-25,y-9]],mint,6);
      }break;
  }
  ctx.restore();
  for(const [x,y,r] of [[-133,-58,11],[122,-88,15],[149,6,8]]){
    const s=r*ease(t-1)*(.85+.15*Math.cos(t*3));
    line([[x-s,y],[x+s,y]],ink,4);line([[x,y-s],[x,y+s]],ink,4);
  }
}
function frame(scenes,n){
  const i=Math.floor(n/60),t=(n%60)/12,[kind,label,first,second]=scenes[i];
  rect(0,0,800,500,0,colors[kind]);
  ctx.save();ctx.translate(400,128);ctx.scale(1.1,1.1);art(kind,t);ctx.restore();
  text(label,400,265,36);
  rect(0,303,800,197,0,ink);
  text(first,400,345,29,white);text(second,400,385,29,white);
  for(let j=0;j<4;j++){
    rect(82+j*161,432,151,7,3,'#536375');
    if(j<=i)rect(82+j*161,432,j<i?151:151*t/5,7,3,gold);
  }
}
async function render(id){
  const file=path.join(root,'videos',id+'.mp4');
  const ff=spawn('ffmpeg',['-loglevel','error','-y','-f','rawvideo','-pix_fmt','rgba','-s','800x500','-r','12','-i','-','-an','-vcodec','libx264','-threads','3','-crf','24','-preset','fast','-pix_fmt','yuv420p','-movflags','+faststart',file],{stdio:['pipe','inherit','inherit']});
  for(let n=0;n<240;n++){
    frame(videos[id][1],n);
    if(!ff.stdin.write(canvas.data()))await once(ff.stdin,'drain');
  }
  ff.stdin.end();const [code]=await once(ff,'close');if(code)throw Error(file);
  console.log(id);
}
(async()=>{
  for(const [id,kind] of Object.entries({claves:'key',sii:'screen',ingreso:'helmet'})){
    ctx.save();ctx.clearRect(0,0,800,500);ctx.translate(400,250);ctx.scale(2.25,2.25);
    art(kind,3);ctx.restore();
    writeFileSync(path.join(root,'videos',id+'.webp'),canvas.toBuffer('image/webp',93));
  }
  for(const id of Object.keys(videos))await render(id);
})();
