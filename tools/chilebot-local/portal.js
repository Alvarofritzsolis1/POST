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

function displayed(element) {
 return !element.closest('[hidden],[aria-hidden="true"],[inert]') &&
  element.checkVisibility({opacityProperty:true, visibilityProperty:true}) &&
  [...element.getClientRects()].some(rect => rect.width > 0 && rect.height > 0);
}

// Keep punctuation meaningful on controls that can authorize an action.
const actionText = text => text.normalize('NFD').replace(/[\u0300-\u036f]/g,'')
 .toLowerCase().replace(/\s+/g,' ').trim();

function freePlan(form, choose) {
 const fields = [...form.elements];
 const free = fields.filter(radio => {
  if (radio.type !== 'radio' || radio.form !== form || !form.contains(radio) ||
      !radio.name || !radio.getAttribute('value')?.trim() ||
      (form.id === 'detalle_oferta' && radio.name !== 'publicacion') ||
      radio.matches(':disabled') || radio.closest('datalist,[inert],[hidden],[aria-disabled="true"]')) return false;
  // A custom radio can be styled via its label. Require a rendered title,
  // never an aria-label or text from a hidden descendant alone.
  const labels = [...radio.labels].filter(label => form.contains(label) && label.control === radio);
  const row = radio.closest('tr');
  if (!labels.some(label => label.textContent.trim()) && displayed(radio) && row &&
      row.querySelectorAll('input[type=radio]').length === 1) {
   labels.push(...row.cells);
  }
  return labels.some(label => [label, ...label.querySelectorAll('span,div,strong,p,b')].some(part => {
   if (!displayed(part) || part.closest('[aria-disabled="true"]')) return false;
   const title = [...part.childNodes].filter(node => node.nodeType === Node.TEXT_NODE)
    .map(node => node.textContent).join(' ');
   return actionText(title) === 'publicacion gratuita' ||
    (actionText(part.innerText) === 'publicacion gratuita' &&
     [...part.querySelectorAll('*')].every(child => !child.textContent.trim() || displayed(child)));
  }));
 });
 if (free.length !== 1) return null;
 const radio = free[0];
 // Reading form controls directly avoids firing the portal's formdata handlers.
 // Other choices in this group must not submit a second value for the plan.
 if (fields.some(field => field !== radio && !field.matches(':disabled') &&
     (field.name === radio.name || field.name?.startsWith(radio.name + '[')) &&
     !(field.type === 'radio' && field.name === radio.name && field.value !== radio.value &&
       (!radio.checked || !field.checked)))) return null;
 if (choose && !radio.checked) {
  radio.click();
  if (freePlan(form, false) !== radio) return null;
 }
 return radio;
}

// Only an explicit, fully matched amount in the final payment control
// authorizes a click. Never infer a price from the plan name, id or a blank.
const clean = text => (text || '').replace(/\s+/g, ' ').trim().toLowerCase();
function amountState(raw) {
 const amount = clean(raw).replace(/^total(?: a pagar)?\s*:\s*/, '');
 if (!amount) return 'empty';
 if (/^(?:calculando|cargando|actualizando)(?:\.{1,3}|…)?$/.test(amount)) return 'loading';
 if (/^(?:(?:clp\s*)?\$\s*0(?:,00)?(?:\.-| *(?:pesos|clp))?|(?:clp +0|0 +(?:pesos|clp)))$/.test(amount)) return 'zero';
 if (/^(?:(?:clp *)?\$ *[\d.]+(?:,\d+)?(?:\.-| *(?:pesos|clp))?|[\d.]+ +(?:pesos|clp))$/.test(amount)
     && /[1-9]/.test(amount)) return 'nonzero';
 return 'unknown';
}

function hasGeneratedAmount(total) {
 return ['::before','::after'].some(part =>
  !['none','normal','""',"''"].includes(getComputedStyle(total,part).content));
}

function paymentStatus(form) {
 const totals = document.querySelectorAll('#total_pago');
 if (!totals.length) return 'missing';
 if (totals.length !== 1) return 'multiple';
 const total = totals[0];
 if (total.closest('form') !== form) return 'outside';
 if (total.closest('[aria-busy="true"]')) return 'busy';
 if (!total.getClientRects().length || !total.checkVisibility({opacityProperty:true,visibilityProperty:true})
     || total.closest('[hidden],[aria-hidden="true"]')) return 'hidden';
 if (total.isContentEditable || total.querySelector('select,textarea') || hasGeneratedAmount(total)) return 'unknown';
 const text = clean(total.innerText);
 const inputs = total.matches('input') ? [total] : [...total.querySelectorAll('input')];
 if (inputs.length) {
  if (inputs.length !== 1 || text || clean(total.textContent)) return 'unknown';
  const field = inputs[0];
  if (field.type !== 'text' || !field.readOnly || field.form !== form || !displayed(field)) return 'unknown';
  return amountState(field.value);
 }
 if (clean(total.textContent).replace(/ /g,'') !== text.replace(/ /g,'')) return 'unknown';
 // Some widgets keep the original span empty and render the amount
 // next to it. Only an entire labelled final-total line can stand in.
 if (!text && !total.children.length) {
  const parent = total.parentElement;
  const line = clean(parent.innerText);
  if (parent !== form && displayed(parent) && !parent.isContentEditable && !hasGeneratedAmount(parent)
      && !parent.querySelector('input,textarea,select,button,a,[hidden],[aria-hidden=true]')
      && clean(parent.textContent).replace(/ /g,'') === line.replace(/ /g,'')
      && /^total(?: a pagar)?\s*:?\s+\$/.test(line)) {
   return amountState(line.replace(/^total(?: a pagar)?\s*:?\s+/, ''));
  }
 }
 return amountState(text);
}

// Only closed categories leave the page, including when a previous attempt
// is still in the employer tab. Do not return text, form values or markup.
function planReport(form, plan) {
 const el = form.querySelector('#total_pago');
 const kind = el?.localName;
 const nearby = el?.parentElement;
 const row = plan?.closest('tr') || plan?.labels?.[0];
 const prices = node => {
  const text = clean(node?.innerText);
  if (/\$\s*[\d.]*[1-9]/.test(text)) return 'priced';
  if (/\$\s*0\b|\b0\s*(?:pesos|clp)\b/.test(text)) return 'zero';
  return 'none';
 };
 const generated = el && hasGeneratedAmount(el);
 const buttons = form.querySelectorAll('button#botonguardar');
 const notices = [...form.querySelectorAll('.alert,[role=alert],.invalid-feedback')].filter(displayed);
 const words = norm(notices.map(node=>node.innerText).join(' '));
 const freeChoices = [...form.elements].filter(e=>e.name==='publicacion' && e.type==='radio');
 return {
  ready:true, freePlan:!plan?'unavailable':plan.checked?'selected':'available',
  totalStatus:paymentStatus(form),
  node:!el?'missing':['input','span','div','td','strong','b','p','label','output'].includes(kind)?kind:'other',
  source:!el?'missing':el.matches('input')?'value':el.querySelector('input')?'nested_input':
   generated?'css':clean(el.innerText)?'text':el.children.length?'children':'blank',
  row:prices(row), adjacent:prices(nearby), raw:amountState(el?.textContent),
  extra:[...form.elements].some(e=>e.type==='checkbox'&&e.checked&&!e.disabled),
  button:buttons.length===1 && buttons[0].matches(':enabled') && displayed(buttons[0]),
  checked:freeChoices.some(field=>field.checked),
  limit:/sin cupos|limite de (avisos|ofertas)|agotad|no (tienes|quedan) publicaciones/.test(words),
  alerts:notices.length>0,
  // Price metadata is diagnostic only. Never use it to authorize publication.
  meta:!!plan && [...plan.attributes].some(a => /^data-(precio|valor|costo|price|monto)$/.test(a.name)
    && /^(?:0|0[.,]00)$/.test(a.value.trim())),
  emptyText:!!el && !clean(el.innerText),
  rowFree:/gratis|gratuita|sin costo/.test(norm(row?.innerText)),
  primary:!!el && el.childElementCount===0,
  pay:!!form.querySelector('input[type="radio"]:checked[name*="pago" i]'),
  busy:!!el?.closest('[aria-busy="true"]'),
 };
}

const paymentErrors = {
 empty: 'Chiletrabajos dejó vacío el total después de seleccionar la opción gratuita. No se pudo confirmar $0.',
 busy: 'Chiletrabajos sigue actualizando el precio. No se pudo confirmar $0.',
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
 if (mode === 'audit' || mode === 'probe-plan') {
  if (!knownForm || !/^\/empleadores\/publicar\/?$/.test(location.pathname)) return {waiting:true};
  if (mode === 'probe-plan') {
   // Called only on a new, network-isolated page. Never fill an offer.
   const radio = freePlan(form, false);
   if (!radio || offer || form.querySelector('[name="titulo_oferta"]')?.value) return {error:'probe'};
   window.addEventListener('submit', event => {
    event.preventDefault();
    event.stopImmediatePropagation();
    form.dataset.galantBlocked = 'true';
   }, true);
   window.addEventListener('click', event => {
    if (event.target !== radio) {
     event.preventDefault();
     event.stopImmediatePropagation();
    }
   }, true);
   if (!radio.checked) radio.click();
  }
  const result = planReport(form, freePlan(form, false));
  result.blocked = form.dataset.galantBlocked === 'true';
  return result;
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
  const buttons = document.querySelectorAll('#botonguardar');
  const button = buttons[0];
  const target = form.getAttribute('target') || document.querySelector('base[target]')?.getAttribute('target');
  if (!['https://www.chiletrabajos.cl', 'https://chiletrabajos.cl'].includes(location.origin)
    || !/^\/empleadores\/publicar\/?$/.test(location.pathname)
    || !knownForm || buttons.length !== 1 || !(button instanceof HTMLButtonElement)
    || !form.contains(button) || button.form !== form || !displayed(button)
    || !['button','submit'].includes(button.type)
    || button.matches(':disabled,[formaction],[formmethod],[formtarget],[formenctype],[formnovalidate]')
    || button.closest('[aria-disabled="true"]') || (target && target.toLowerCase() !== '_self')
    || actionText(button.innerText) !== 'finalizar y publicar oferta') {
   return {error: 'El botón final de Chiletrabajos no está disponible.'};
  }
  if (mode === 'publish') button.click();
 }
 return {ready: true};
}
