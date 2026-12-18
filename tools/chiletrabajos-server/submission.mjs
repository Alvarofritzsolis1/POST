// Observe only the publication tab during an authorized attempt. Never retain
// request bodies, headers, URLs, portal messages or cookies.
export async function observeSubmission(page, origins) {
 const {frameTree} = await page.send('Page.getFrameTree');
 const frameId = frameTree.frame.id;
 await page.send('Network.enable', {maxPostDataSize: 0});
 const posts = new Map();
 let otherPost = false;
 let ambiguous = false;
 const stop = page.subscribe((method, event) => {
  if (!method.startsWith('Network.') || !event?.requestId) return;
  const id = event.requestId;
  const post = posts.get(id);
  if (method === 'Network.requestWillBeSent') {
   // Chrome reuses the request ID for redirects. Keep the original POST status.
   if (post && event.redirectResponse && !post.status) post.status = event.redirectResponse.status;
   if (event.frameId !== frameId || event.request?.method !== 'POST') return;
   // A 307/308 can repeat a POST with the same requestId.
   if (post) { ambiguous = true; return; }
   let url;
   try { url = new URL(event.request.url); } catch { return; }
   if (!origins.includes(url.origin)) return;
   if (!/^\/empleadores\/publicar\/?$/.test(url.pathname)) {
    otherPost = true;
    return;
   }
   // A POST redirected from another endpoint is not proof of a direct form submission.
   if (event.redirectResponse || url.search || url.hash || url.username || url.password) {
    ambiguous = true;
    return;
   }
   posts.set(id, {});
  } else if (post && method === 'Network.responseReceived' && !post.status) {
   post.status = event.response.status;
  } else if (post && method === 'Network.loadingFailed') {
   post.failed = true;
  }
 });
 return {
  stop,
  snapshot() {
   if (posts.size > 1 || ambiguous) return {transport: 'uncertain'};
   const [post] = posts.values();
   if (!post) return {transport: otherPost ? 'uncertain' : 'unobserved'};
   const httpStatus = post.status;
   // Auxiliary requests cannot supply a response or authorize a retry. A
   // successful canonical POST still needs its receipt and a new listing row.
   if (otherPost && (post.failed || !(httpStatus >= 200 && httpStatus < 400))) return {transport: 'uncertain'};
   if (post.failed || !httpStatus) return {transport: 'incomplete', httpStatus};
   return {transport: 'responded', httpStatus};
  }
 };
}

// Executed in the employer tab. Only a fixed diagnostic code leaves the page.
export function readFeedback(origins) {
 if (!origins.includes(location.origin) || !location.pathname.startsWith('/empleadores/')) return;
 const visible = el => el.getClientRects().length && getComputedStyle(el).visibility !== 'hidden';
 if (document.querySelector('form[action*="/empleadores/login"] input[type=password]')) return 'login';
 if ([...document.querySelectorAll('iframe[src*="recaptcha"][src*="bframe"],iframe[src*="hcaptcha"][title*="challenge"]')].some(visible)) return 'challenge';
 const alerts = [...document.querySelectorAll('[role=alert],.alert-danger,.alert-warning,.invalid-feedback,.error,.swal2-popup,.sweet-alert')].filter(visible);
 const text = alerts.map(el => el.innerText).join(' ').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase();
 if (/captcha|verifica tu cuenta|verificacion de seguridad/.test(text)) return 'challenge';
 if (/plan gratuito|publicacion(?:es)? gratuita|limite de (avisos|ofertas)|sin cupos|contratar un plan/.test(text)) return 'plans';
 if (/inicia(r)? sesion|sesion (ha )?(expirado|caducado)/.test(text)) return 'login';
 if (document.querySelector('#detalle_oferta :invalid,#detalle_oferta [aria-invalid=true]') ||
     /obligatori|incomplet|requerid|invalido|invalida|corrige|campo(s)? (con error|faltante)/.test(text)) return 'portal_validation';
 if (alerts.some(el => el.matches('.alert-danger,.error,.invalid-feedback,.swal2-icon-error'))) return 'portal_error';
}

export function portalState(status) {
 const label = status.normalize('NFD').replace(/[\u0300-\u036f]/g,'').trim().toLowerCase();
 if (/^(activa|activo|publicada|publicado|vigente)$/.test(label)) return 'published';
 if (/^(en revision|pendiente|en moderacion|por aprobar|pendiente de (revision|aprobacion))$/.test(label)) return 'under_review';
 if (/^(rechazad[ao]|denegad[ao]|no aprobad[ao])$/.test(label)) return 'rejected';
 if (/^(cerrad[ao]|vencid[ao]|finalizad[ao]|inactiv[ao]|expirad[ao]|pausad[ao])$/.test(label)) return 'inactive';
 return 'registered';
}

export function diagnostic(attempt) {
 const {transport, httpStatus, feedback} = attempt;
 if (feedback === 'login' || httpStatus === 401) return 'login';
 if (['plans','challenge','profile'].includes(feedback)) return feedback;
 if (httpStatus === 422) return 'invalid_response';
 if (httpStatus === 403) return 'forbidden';
 if (httpStatus === 429) return 'rate_limited';
 if (httpStatus >= 400) return 'http_error';
 if (feedback) return feedback;
 if (transport === 'unobserved') return 'no_post';
 if (transport === 'uncertain') return 'uncertain_post';
 if (transport === 'incomplete') return 'response_missing';
 return 'receipt_missing';
}
