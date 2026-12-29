'use strict';
const $=id=>document.getElementById(id);
const buttons=Array.from(document.querySelectorAll('nav button'));
const cases=[['Normal','normal',1,1,true],['Sin ampliación','peak',6,8,false],
             ['Con ampliación','peak',6,8,true],['Sobrecarga','overload',6,16,true]];
const tbody=document.querySelector('tbody');
let busy=false,current=-1,polling=false,last=null;
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
async function api(url,body){
  const res=await fetch('/api/'+url,{...(body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{}),signal:AbortSignal.timeout(6000)});
  if(!res.ok) throw Error('HTTP '+res.status);
  return res.json();
}
function empty(){
  tbody.replaceChildren();
  for(const [name,mode,k,n] of cases){
    const row=tbody.insertRow();const title=document.createElement('th');
    title.scope='row';title.textContent=name;row.append(title);
    for(const text of [k+' × '+n,'—','—','—','—','—']) row.insertCell().textContent=text;
  }
}
function controls(){
  const blocked=busy||!last||last.loading||last.active.private+last.active.public>0;
  buttons.forEach(b=>b.disabled=blocked);$('clear').disabled=blocked;
}
function render(s){
  last=s;
  const a=s.active;
  const draining=s.burst&&!a.public&&a.private<=s.low_watermark;
  const ended=s.events.some(e=>e.kind==='off')&&!s.burst;
  $('estado').textContent=!s.enabled?'Solo privada':draining?'Esperando '+s.cooldown+' s de baja carga':s.burst?'Ampliación activa':ended?'Retorno confirmado':'Prioridad privada';
  $('tanda').textContent=(s.loading?'En curso':'En reposo')+' · '+s.total+' recibidas';
  for(const c of ['private','public']){
    $(c).replaceChildren();
    for(let i=0;i<s.capacity[c];i++){
      const box=document.createElement('span');box.className=i<a[c]?'on':'';$(c).append(box);
    }
    $(c==='private'?'pA':'uA').textContent=a[c]+'/'+s.capacity[c];
  }
  if(current>=0){
    const p=s.completed.private,u=s.completed.public;
    const values=[p,u,p+u,s.rejected,s.failed];
    values.forEach((v,j)=>{const cell=tbody.rows[current].cells[j+2];cell.textContent=v;cell.classList.toggle('bad',j>2&&v>0);});
  }
  controls();
}
async function poll(){
  if(polling||busy) return;
  polling=true;
  try {const s=await api('status');if(!busy)render(s)}
  catch(e){last=null;$('estado').textContent='Sin conexión. Comprueba el servidor.';controls()}
  finally{polling=false}
}
async function run(i){
  if(busy)return;
  busy=true;current=-1;controls();
  const [name,mode,k,n,enabled]=cases[i];
  for(const row of tbody.rows)row.classList.remove('active');
  buttons.forEach((b,j)=>b.classList.toggle('active',i===j));
  $('msg').textContent=name+' · '+k+' × '+n+' solicitudes. Cada fila usa contadores independientes.';
  try {
    await api('config',{enabled});await api('reset',{});
    await api('load',{mode,seconds:k});
    current=i;tbody.rows[i].classList.add('active');
    let s;const start=Date.now();
    do{await sleep(140);s=await api('status');render(s);
       if(Date.now()-start>45000)throw Error('tiempo de espera agotado');
    }while(s.loading||s.active.private+s.active.public||s.burst);
    const valid=s.total===n*k&&s.total===s.completed.private+s.completed.public+s.failed+s.rejected;
    $('msg').textContent=valid&&!s.failed
      ?name+' · '+(s.completed.private+s.completed.public)+' de '+s.total+' completadas. '+s.rejected+' rechazadas.'
      :'Comprueba la conexión y repite la prueba sin otros clientes.';
  }catch(e){$('msg').textContent='Prueba interrumpida. '+e.message+'. Repite cuando el servidor esté libre.';last=null}
  finally{current=-1;busy=false;buttons[i].classList.remove('active');controls();poll()}
}
buttons.forEach((b,i)=>b.onclick=()=>run(i));
$('clear').onclick=async()=>{busy=true;controls();try{
  await api('config',{enabled:true});await api('reset',{});empty();$('msg').textContent='Todo listo para empezar.';
}catch(e){$('msg').textContent='No se pudo limpiar. '+e.message}
finally{busy=false;poll()}};
empty();poll();setInterval(poll,500);
