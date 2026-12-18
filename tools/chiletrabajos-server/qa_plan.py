"""Exercise the selected-plan diagnostic in a disposable, intercepted Chromium profile."""

import json
import os
import shutil
import subprocess
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright


WORKER = Path(__file__).with_name("worker.mjs")
PUBLISH = "https://www.chiletrabajos.cl/empleadores/publicar"
DRAFT = "private-draft-qa-only"
MARKER = "private-page-qa-only"


def editor(existing, amount, write=None):
    total = ('<input id="total_pago" readonly value="$0">' if existing
             else '<div id="total_pago" hidden></div>')
    return f"""
    <a href="/empleadores/salir">Salir</a>
    <form id="detalle_oferta" action="/empleadores/publicar" method="post">
      <input name="titulo_oferta" value="{DRAFT if existing else ''}">
      <input name="email_oferta" type="email">
      <textarea name="desc_of"></textarea>
      <label><input name="publicacion" type="radio" value="1">Publicación Oro</label>
      <label><input name="publicacion" type="radio" value="3"
        {'checked' if existing else ''}>Publicación Gratuita</label>
      {total}
      <button id="botonguardar" type="submit">Finalizar y Publicar Oferta</button>
    </form>
    <p>{MARKER}</p>
    <script>
      const form = document.forms[0];
      const total = document.getElementById('total_pago');
      const existing = {json.dumps(existing)};
      const write = {json.dumps(write)};
      const note = key => localStorage.events += key + ',';
      for (const event of ['click','input','change','submit']) {{
        document.addEventListener(event, e => {{
          if (event === 'submit' && write === 'submit') return;
          if (existing || e.target !== form.elements.publicacion[1]) note('unexpected-' + event);
        }}, true);
      }}
      form.elements.publicacion[1].onchange = () => {{
        note('free');
        const data = new FormData(form);
        if (['titulo_oferta','email_oferta','desc_of'].some(key => data.get(key))) note('filled');
        total.hidden = false;
        // A transient zero may disappear or turn into a price after the radio changes.
        total.textContent = {json.dumps('' if amount == '$0' else '$0')};
        setTimeout(() => {{
          total.textContent = {json.dumps(amount)};
          note('settled');
        }}, 300);
        if (write) {{
          note('write-test');
          if (write === 'fetch') fetch('/empleadores/publicar', {{method:'POST'}}).catch(() => {{}});
          if (write === 'submit') form.requestSubmit();
        }}
      }};
    </script>
    """


class SelectedPlanTest(unittest.TestCase):
    def test_plan_diagnostic_is_isolated(self):
        with TemporaryDirectory(dir=Path.cwd()) as root, sync_playwright() as pw:
            with pw.chromium.launch_persistent_context(
                Path(root) / "profile",
                executable_path=os.environ.get("CHILEBOT_TEST_CHROMIUM") or shutil.which("chromium"),
                service_workers="block",
                args=[
                    "--remote-debugging-port=0",
                    "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
                ],
            ) as browser:
                writes, visits = [], []
                page = browser.pages[0]
                fixture = editor(True, "$0")

                def intercept(route):
                    request = route.request
                    if request.method not in ("GET", "HEAD"):
                        writes.append(request.method)
                    if request.method == "GET" and request.url == PUBLISH:
                        visits.append(request.url)
                        return route.fulfill(body=fixture, content_type="text/html; charset=utf-8")
                    return route.abort()

                browser.route("**/*", intercept)
                page.goto(PUBLISH)
                page.evaluate("window.originalTab = true")
                before = page.evaluate("Array.from(new FormData(document.forms[0]))")
                for amount, status, write in [
                    ("$0", "zero", None),
                    ("", "empty", None),
                    ("$5.990", "nonzero", None),
                    ("$0", None, "fetch"),
                    ("$0", None, "submit"),
                ]:
                    with self.subTest(status=status, write=write):
                        visits.clear()
                        page.evaluate("localStorage.events = ''")
                        fixture = editor(False, amount, write)
                        result, log = self.run_probe(root, page)
                        self.assertEqual(writes, [])
                        self.assertEqual(visits, [PUBLISH])
                        self.assertTrue(page.evaluate("window.originalTab"))
                        self.assertEqual(page.evaluate("Array.from(new FormData(document.forms[0]))"), before)
                        events = page.evaluate("localStorage.events")
                        self.assertEqual(browser.pages, [page])
                        self.assertIn("PLAN_EXISTING=selected TOTAL=zero NODE=input SOURCE=value", log)
                        self.assertIn("PLAN_DEFAULT=available TOTAL=hidden", log)
                        if write:
                            self.assertIn(events, ("free,write-test,", "free,write-test,settled,"))
                            self.assertIn("PLAN_SELECTED_CHECK=failed STAGE=blocked_write", log)
                        else:
                            self.assertEqual(events, "free,settled,")
                            self.assertIn("PLAN_PROBE=selected TOTAL=" + status, log)
                        self.assertEqual("PLAN_SELECTED_CHECK=verified_zero" in log, status == "zero")
                        self.assertEqual(result, 0 if status == "zero" else 1, log)

    def run_probe(self, root, page):
        with subprocess.Popen(
            ["node", str(WORKER), "--check-selected-plan"],
            env={"PATH": os.environ["PATH"], "CHILETRABAJOS_DATA_DIR": root},
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        ) as proc:
            try:
                deadline = time.monotonic() + 30
                while proc.poll() is None and time.monotonic() < deadline:
                    page.wait_for_timeout(50)
                log = proc.communicate(timeout=2)[0]
            finally:
                if proc.poll() is None:
                    proc.kill()
            self.assertFalse(any(secret in log for secret in (DRAFT, MARKER, "$5.990")))
            return proc.returncode, log


if __name__ == "__main__":
    unittest.main()
