(offer, expectedOrigin) => {
 if(location.origin!==expectedOrigin || !location.pathname.startsWith('/empleadores/')) return {waiting:true};
const names={titulo:['Título','Titulo','Título de la oferta'],vacantes:['Vacantes','Número de vacantes','Cantidad de vacantes'],empresa:['Nombre empresa que verán los postulantes','Nombre empresa','Nombre de la empresa'],telefono:['Teléfono','Teléfono de contacto'],email:['Email','Correo electrónico','Correo'],inicio:['Inicio de contratación'],duracion:['Duración trabajo','Duración del trabajo'],salario:['Salario $','Salario','Sueldo'],ubicacion:['Ciudad','Comuna','Lugar de trabajo'],categoria:['Categoría','Área'],pais:['País','Pais'],tipo_trabajo:['Tipo Trabajo','Tipo de trabajo'],confidencial:['Oferta Confidencial'],descripcion:['Descripción','Descripción de la oferta','Descripción Oferta']};
const qs={curriculums:['¿Quieres Recibir los Curriculums en tu correo?','¿Recibir currículums en el correo?'],ocultar_email:['Ocultar Email'],inclusion:['¿Oferta elegible ley inclusión?'],pretension:['Solicitar pretensión de renta'],disponibilidad:['Solicitar disponibilidad']};
const norm=s=>(s||'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().replace(/[¿?*:$]/g,'').replace(/\s+/g,' ').trim();
const visible=e=>!!e.getClientRects().length&&!e.disabled;
const control='input:not([type=hidden]):not([type=submit]):not([type=radio]):not([type=checkbox]):not([type=password]),textarea,select';
function labelText(label) {
 const copy = label.cloneNode(true);
 for (const control of copy.querySelectorAll('input,textarea,select,button')) control.remove();
 return copy.textContent;
}

function matches(labels) {
 const expected = labels.map(norm);
 return [...document.querySelectorAll(control)].filter(field => {
  if (!visible(field)) return false;
  const hints = [field.placeholder, field.getAttribute('aria-label'), ...[...field.labels].map(labelText)];
  return hints.some(hint => expected.includes(norm(hint)));
 });
}
function hasValue(field, value) {
 if (field.type === 'radio') return field.checked;
 if (field.tagName === 'SELECT') {
  return !!field.value && norm(field.selectedOptions[0]?.textContent) === norm(value);
 }
 return field.value === value;
}

function change(field, value) {
 if (field.tagName === 'SELECT') {
  const options = [...field.options].filter(option =>
   norm(option.textContent) === norm(value) && !option.disabled && option.value
  );
  if (options.length !== 1) return false;
  field.value = options[0].value;
 } else {
  const prototype = field.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
  Object.getOwnPropertyDescriptor(prototype, 'value').set.call(field, value);
 }
 field.dispatchEvent(new Event('input', {bubbles: true}));
 field.dispatchEvent(new Event('change', {bubbles: true}));
 return hasValue(field, value);
}

function findRadio(question, value) {
 const matchesQuestion = element => question.some(label => norm(element.textContent) === norm(label));
 const anchors = [...document.querySelectorAll('label,legend,span,p,div')].filter(element =>
  visible(element) && matchesQuestion(element) && ![...element.children].some(matchesQuestion)
 );
 const found = new Set();
 for (const anchor of anchors) {
  let container = anchor.parentElement;
  for (let depth = 0; container && depth < 5; depth++, container = container.parentElement) {
   const radios = [...container.querySelectorAll('input[type=radio]')].filter(radio => !radio.disabled);
   if (!radios.length) continue;
   if (new Set(radios.map(radio => radio.name)).size !== 1) break;
   for (const radio of radios) {
    const labels = [...[...radio.labels].map(label => label.textContent), radio.getAttribute('aria-label'), radio.value];
    if (labels.some(label => norm(label) === norm(value))) found.add(radio);
   }
   break;
  }
 }
 return found.size === 1 ? [...found][0] : null;
}

function freePlan(form){
 const found=new Set();
 for(const e of form.querySelectorAll('label,td,span,div,strong,p')){
  if(!visible(e)||norm(e.textContent)!=='publicacion gratuita'||[...e.children].some(c=>norm(c.textContent)==='publicacion gratuita'))continue;
  let label=e.closest('label');if(label?.control && label.control.type==='radio')if (label.control.form === form && !label.control.disabled) found.add(label.control);
  for(let p=e,depth=0;p&&form.contains(p)&&depth<5;p=p.parentElement,depth++){
   let radios=[...p.querySelectorAll('input[type=radio]')].filter(x=>!x.disabled);
   if(radios.length===1){found.add(radios[0]);break}if(radios.length>1)break;
  }
 }
 if(found.size!==1)return false;
 const r=[...found][0];if(!r.checked)(r.labels?.[0]||r).click();return r.checked;
}
 const title = matches(names.titulo);
 if (title.length !== 1 || !title[0].form) return {waiting: true};
 if (!offer) return {ready: true};

 const form = title[0].form;
 function findField(key, value) {
  const labels = names[key] || qs[key];
  const fields = matches(labels).filter(field => field.form === form);
  if (fields.length === 1) return fields[0];
  if (fields.length > 1) return null;
  const radio = findRadio(labels, value);
  return radio?.form === form ? radio : null;
 }

 const entries = Object.entries(offer).filter(([key, value]) => value && (names[key] || qs[key]));
 const failed = [];
 for (const [key, value] of entries) {
  const field = findField(key, value);
  if (!field) {
   failed.push(key);
  } else if (field.type === 'radio') {
   if (!field.checked) field.click();
  } else if (!change(field, value)) {
   failed.push(key);
  }
 }
 if (failed.length) return {error: 'Campos sin verificar: ' + failed.join(', ')};
 if (!freePlan(form)) return {error: 'No se pudo verificar el plan gratuito.'};

 // Later selections can replace controls or overwrite values filled earlier.
 const changed = entries.filter(([key, value]) => {
  const field = findField(key, value);
  return !field || !hasValue(field, value);
 });
 if (changed.length) return {error: 'Campos modificados por el portal: ' + changed.map(([key]) => key).join(', ')};
 if (!form.checkValidity()) return {error: 'El portal indica que faltan datos válidos.'};
 return {ready: true};
}
