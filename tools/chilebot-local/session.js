(portal) => {
 if (location.origin !== portal || !location.pathname.startsWith('/empleadores/')) return 'unknown';
 const login = [...document.forms].some(form =>
  form.action === portal + '/empleadores/login' && form.querySelector('input[type="password"]'));
 if (login) return 'sign-in';
 const signOut = [...document.querySelectorAll('a[href]')].some(link =>
  link.href === portal + '/empleadores/salir');
 return signOut ? 'connected' : 'unknown';
}
