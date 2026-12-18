// Runs inside the employer tab. Keep the parser tied to the portal's own
// listing and receipt so unrelated links cannot confirm a publication.
export function readPublication(origins, title, mode) {
 const current = new URL(location.href);
 if (!origins.includes(current.origin) || document.readyState === 'loading') return null;
 const clean = value => value.normalize('NFC').replace(/\s+/g, ' ').trim();
 const normalize = value => clean(value).toLowerCase();

 function offerId(url) {
  if (!origins.includes(url.origin)) return null;
  const publicId = url.pathname.match(/^\/trabajo\/(?:[^/]+-)?(\d{1,12})\/?$/)?.[1];
  if (publicId) return publicId;
  const encoded = url.pathname.match(/^\/empleadores\/detalle\/([A-Za-z0-9%_=+-]+)\/?$/)?.[1];
  if (!encoded) return null;
  try {
   const id = atob(decodeURIComponent(encoded).replace(/-/g, '+').replace(/_/g, '/'));
   return /^\d{1,12}$/.test(id) ? id : null;
  } catch { return null; }
 }

 if (mode === 'receipt') {
  return current.pathname.startsWith('/empleadores/detalle/') ? offerId(current) : null;
 }
 if (!/^\/empleadores\/ofertas\/?$/.test(current.pathname)) return null;
 const matches = new Map();
 const wanted = normalize(title);
 let listing = false;
 for (const table of document.querySelectorAll('table')) {
  const headers = [...table.rows].find(row => [...row.cells].some(cell => cell.tagName === 'TH'));
  const columns = [...(headers?.cells ?? [])].map(cell => normalize(cell.innerText));
  const titleIndex = columns.findIndex(label => label === 'título' || label === 'titulo');
  const statusIndex = columns.indexOf('estado');
  const actionsIndex = columns.indexOf('acciones');
  if ([titleIndex, statusIndex, actionsIndex].some(index => index < 0)) continue;
  listing = true;
  for (const row of table.rows) {
   if (row === headers) continue;
   const name = row.cells[titleIndex];
   const status = clean(row.cells[statusIndex]?.innerText ?? '');
   const labels = [name?.innerText.split('\n')[0], ...[...(name?.querySelectorAll('a,div,span,b,strong,h1,h2,h3,h4,h5,h6') ?? [])]
    .map(node => node.innerText)];
   if (!labels.some(label => label && normalize(label) === wanted)) continue;
   // Some layouts put the detail link on the title instead of the actions menu.
   const links = [name, row.cells[actionsIndex]].flatMap(cell => [...(cell?.querySelectorAll('a[href]') ?? [])]);
   const ids = new Set(links.map(link => {
    try { return offerId(new URL(link.href)); } catch { return null; }
   }).filter(Boolean));
   for (const id of ids) {
    const previous = matches.get(id);
    matches.set(id, ids.size > 1 || (previous !== undefined && previous !== status) ? '' : status);
   }
   // A matching row we cannot identify makes the listing unsafe to compare.
   if (!ids.size) return null;
  }
 }
 if (!listing && !/ofertas encontradas\s*:\s*0\b/i.test(document.body.innerText)) return null;
 return [...matches].map(([offerId, portalStatus]) => ({offerId, portalStatus}));
}
