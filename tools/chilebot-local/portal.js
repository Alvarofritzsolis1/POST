(offer, expectedOrigin, mode='preview') => {
 const origins = [expectedOrigin].flat();
 if(!origins.includes(location.origin) || !location.pathname.startsWith('/empleadores/')) return {waiting:true};
const names={titulo:['Título','Titulo','Título de la oferta'],vacantes:['Vacantes','Número de vacantes','Cantidad de vacantes'],empresa:['Nombre empresa que verán los postulantes','Nombre de la empresa que saldrá en la publicación','Nombre empresa','Nombre de la empresa'],telefono:['Teléfono','Teléfono de contacto','si desea que lo contacten directamente'],email:['Email','Correo electrónico','Correo'],inicio:['Inicio de contratación','Inmediato, Una semana, Un mes'],duracion:['Duración trabajo','Duración del trabajo','Plazo fijo, Indefinido, Por Proyecto'],salario:['Salario $','Salario','Sueldo'],ubicacion:['Ciudad','Comuna','Lugar de trabajo'],categoria:['Categoría','Área'],pais:['País','Pais'],tipo_trabajo:['Tipo Trabajo','Tipo de trabajo'],confidencial:['Oferta Confidencial'],descripcion:['Descripción','Descripción de la oferta','Descripción Oferta']};
const qs={curriculums:['¿Quieres Recibir los Curriculums en tu correo?','¿Recibir currículums en el correo?'],ocultar_email:['Ocultar Email'],inclusion:['¿Oferta elegible ley inclusión?'],pretension:['Solicitar pretensión de renta'],disponibilidad:['Solicitar disponibilidad']};
const portalFields = {
 titulo: 'titulo_oferta',
 vacantes: 'vacantes',
 empresa: 'publicado_por',
 telefono: 'telefono_oferta',
 email: 'email_oferta',
 inicio: 'inicio_oferta',
 duracion: 'duracion_oferta',
 salario: 'salario_oferta',
 ubicacion: 'ciudades',
 categoria: 'categoria_oferta',
 pais: 'pais',
 tipo_trabajo: 'tipo_trabajo',
 confidencial: 'pueden_comentar',
 descripcion: 'desc_of',
 curriculums: 'notycorreo',
 ocultar_email: 'ocultar_email',
 inclusion: 'inclusion',
 pretension: 'salary',
 disponibilidad: 'disponibilidad',
};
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
  const labelIds = (field.getAttribute('aria-labelledby') || '').split(/\s+/);
  const linkedLabels = labelIds.map(id => document.getElementById(id)).filter(Boolean);
  const hints = [field.placeholder, field.getAttribute('aria-label'), ...[...(field.labels || []), ...linkedLabels].map(labelText)];
  return hints.some(hint => expected.includes(norm(hint)));
 });
}
function matchingOption(field, value) {
 const options = [...field.options].filter(option =>
  norm(option.textContent) === norm(value) && !option.disabled && !option.closest('optgroup')?.disabled && option.value
 );
 return new Set(options.map(option => option.value)).size === 1 ? options[0] : null;
}

function hasValue(field, value) {
 if (field.type === 'radio') return field.checked;
 if (field.tagName !== 'SELECT') return field.value === value;
 const option = matchingOption(field, value);
 return option?.value === field.value && norm(field.selectedOptions[0]?.textContent) === norm(value);
}

function change(field, value) {
 if (hasValue(field, value)) return true;
 if (field.readOnly) return false;
 if (field.tagName === 'SELECT') {
  const option = matchingOption(field, value);
  if (!option) return false;
  option.selected = true;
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

function freePlan(form, choose) {
 const radios = [...form.elements].filter(field => field.type === 'radio' && !field.disabled &&
  (form.id !== 'detalle_oferta' || field.name === 'publicacion'));
 const free = radios.filter(radio => {
  const row = radio.closest('tr');
  const labelParts = [...radio.labels].flatMap(label => [label, ...label.querySelectorAll('*')]);
  if (row && row.querySelectorAll('input[type=radio]').length === 1) {
   labelParts.push(...row.querySelectorAll('td, th, label, span, div, strong, p'));
  }
  const inlineLabelText = [...radio.labels].map(label =>
   [...label.childNodes].filter(node => node.nodeType === Node.TEXT_NODE).map(node => node.textContent).join(' '));
  return [radio.getAttribute('aria-label'), ...inlineLabelText, ...labelParts.map(labelText)]
   .some(text => norm(text) === 'publicacion gratuita');
 });
 if (free.length !== 1) return null;
 const radio = free[0];
 if (choose && !radio.checked) radio.click();
 return radio;
}

// Read only the final total owned by this form. A price in the plan table,
// a zero substring, or an amount hidden behind a spinner cannot authorize a click.
function paymentStatus(form) {
 const totals = document.querySelectorAll('#total_pago');
 if (!totals.length) return 'missing';
 if (totals.length !== 1) return 'multiple';
 const total = totals[0];
 if (total.closest('form') !== form) return 'outside';
 if (total.closest('[aria-busy="true"]')) return 'loading';
 if (!total.getClientRects().length || !total.checkVisibility({opacityProperty:true,visibilityProperty:true})
     || total.closest('[hidden],[aria-hidden="true"]')) return 'hidden';
 const clean = text => text.replace(/\s+/g, ' ').trim().toLowerCase();
 const text = clean(total.innerText);
 if (!text || /^(?:calculando|cargando|actualizando)(?:\.{1,3}|…)?$/.test(text)) return 'loading';
 if (total.isContentEditable || total.querySelector('input,select,textarea') ||
     clean(total.textContent).replace(/ /g,'') !== text.replace(/ /g,'')) return 'unknown';
 const amount = text.replace(/^total(?: a pagar)?\s*:\s*/, '');
 if (/^(?:(?:clp\s*)?\$\s*0(?:,00)?(?:\.-| *(?:pesos|clp))?|(?:clp +0|0 +(?:pesos|clp)))$/.test(amount)) return 'zero';
 if (/^(?:(?:clp *)?\$ *[\d.]+(?:,\d+)?(?:\.-| *(?:pesos|clp))?|[\d.]+ +(?:pesos|clp))$/.test(amount)
     && /[1-9]/.test(amount)) return 'nonzero';
 return 'unknown';
}

const paymentErrors = {
 missing: 'Chiletrabajos no muestra el total del plan.',
 multiple: 'Chiletrabajos muestra varios totales. Revisa el plan en el portal.',
 outside: 'El total no pertenece al formulario de la oferta.',
 hidden: 'El total del plan no está visible.',
 loading: 'Chiletrabajos no terminó de calcular el total del plan.',
 nonzero: 'Chiletrabajos muestra un total distinto de $0. Revisa los cupos gratuitos y los servicios adicionales.',
 unknown: 'El formato del total no permite confirmar un costo de $0.',
};
 const knownForm = document.getElementById('detalle_oferta');
 const title = knownForm ? [] : matches(names.titulo);
 const form = knownForm instanceof HTMLFormElement ? knownForm : title.length === 1 ? title[0].form : null;
 if (!form) return {waiting: true};
 const action = new URL(form.getAttribute('action') || location.href, document.baseURI);
 const allowedAction = origins.includes(action.origin) && !action.username && !action.password &&
  !action.search && !action.hash && /^\/empleadores\/publicar\/?$/.test(action.pathname);
 if (knownForm && ((form.getAttribute('method') || '').toLowerCase() !== 'post' || !allowedAction)) {
  return {error: 'Cambió el formulario de publicación de Chiletrabajos.'};
 }
 if (mode === 'audit') {
  if (!knownForm) return {waiting:true};
  const plan = freePlan(form, false);
  return {ready:true, freePlan:!plan ? 'unavailable' : plan.checked ? 'selected' : 'available',
   totalStatus:paymentStatus(form)};
 }
 if (!offer) return {ready: true};
 const preparing = mode === 'preview';

 function findField(key, value) {
  const named = [...form.elements].filter(field => field.name === portalFields[key] && field.matches(control));
  if (named.length > 1) return null;
  if (named.length === 1) return visible(named[0]) ? named[0] : null;
  const labels = names[key] || qs[key];
  const fields = matches(labels).filter(field => field.form === form);
  if (fields.length === 1) return fields[0];
  if (fields.length > 1) return null;
  const radio = findRadio(labels, value);
  return radio?.form === form ? radio : null;
 }

 const entries = Object.entries(offer).filter(([key, value]) => value && (names[key] || qs[key]));
 const failed = [];
 for (const [key, value] of preparing ? entries : []) {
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
 const plan = freePlan(form, preparing);
 if (!plan?.checked) return {error: 'No se pudo verificar el plan gratuito.'};

 // Later selections can replace controls or overwrite values filled earlier.
 const changed = entries.filter(([key, value]) => {
  const field = findField(key, value);
  return !field || !hasValue(field, value);
 });
 if (changed.length) return {error: 'Campos modificados por el portal: ' + changed.map(([key]) => key).join(', ')};
 if (plan.form !== form || !plan.checked) return {error: 'El portal cambió el plan seleccionado.'};
 if (knownForm) {
  const totalStatus = paymentStatus(form);
  if (totalStatus !== 'zero') return {error:paymentErrors[totalStatus], totalStatus};
 }
 if (!form.checkValidity()) return {error: 'El portal indica que faltan datos válidos.'};
 if (!preparing) {
  const buttons = form.querySelectorAll('button#botonguardar');
  const button = buttons[0];
  if (!['https://www.chiletrabajos.cl', 'https://chiletrabajos.cl'].includes(location.origin)
    || !/^\/empleadores\/publicar\/?$/.test(location.pathname)
    || !knownForm || buttons.length !== 1 || !visible(button)
    || norm(button.textContent) !== 'finalizar y publicar oferta') {
   return {error: 'El botón final de Chiletrabajos no está disponible.'};
  }
  if (mode === 'publish') button.click();
 }
 return {ready: true};
}
