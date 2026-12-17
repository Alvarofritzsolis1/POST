(portal) => {
 const origins = [portal].flat();
 if (!origins.includes(location.origin) || !location.pathname.startsWith('/empleadores/')) return 'unknown';
 const pathIs = (href, path) => {
  try {
   const url = new URL(href);
   return origins.includes(url.origin) && url.pathname.replace(/\/$/, '') === path;
  } catch { return false; }
 };
 const login = [...document.forms].some(form =>
  pathIs(form.action, '/empleadores/login') && form.querySelector('input[type="password"]'));
 if (login) return 'sign-in';
 const links = [...document.querySelectorAll('a[href]')];
 const signOut = links.some(link => pathIs(link.href, '/empleadores/salir') || pathIs(link.href, '/empleadores/logout'));
 const dashboard = ['/empleadores/publicar', '/empleadores/ofertas']
  .every(path => links.some(link => pathIs(link.href, path)));
 return signOut || dashboard ? 'connected' : 'unknown';
}
