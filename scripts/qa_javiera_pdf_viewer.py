"""Exercise the actual PDF viewer with a synthetic two-page PDF on local Vite."""
import argparse
import base64
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urlparse

import fitz
from playwright.sync_api import expect, sync_playwright


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--url', default='http://127.0.0.1:18612')
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    if urlparse(args.url).hostname not in ('localhost', '127.0.0.1'):
        raise SystemExit('Use an isolated local Vite server.')
    args.output.mkdir(parents=True, exist_ok=True)
    with fitz.open() as pdf:
        for number in (1, 2):
            page = pdf.new_page(width=612 if number == 1 else 842, height=792 if number == 1 else 595)
            page.insert_text((50, 70), f'JAVIERA QA - Pagina {number}')
        encoded = base64.b64encode(pdf.tobytes()).decode()
    frontend = Path(__file__).resolve().parents[1] / 'apps/frontend'
    entry = '''import React from 'react';
import {createRoot} from 'react-dom/client';
import Viewer from './src/JavieraPdfViewer';
import Notice from './src/JavieraNotice';
import './src/javiera-simple.css';
const bytes=Uint8Array.from(atob(ENCODED),c=>c.charCodeAt(0));
const url=URL.createObjectURL(new Blob([bytes],{type:'application/pdf'}));
function QA(){
 const [current,setCurrent]=React.useState(url);
 const [ready,setReady]=React.useState(false);
 const [error,setError]=React.useState('');
 const onReady=React.useCallback(()=>setReady(true),[]);
 const dismiss=React.useCallback(()=>setError(''),[]);
 return <><button onClick={()=>setCurrent(URL.createObjectURL(new Blob(['invalid PDF'],{type:'application/pdf'})))}>QA invalid</button>
 <button onClick={()=>setCurrent(url)}>QA restore</button>
 <Notice message={error} error={true} onDismiss={dismiss}/>
 <div className="jsm-preview" data-ready={ready}><Viewer url={current} title="QA" onReady={onReady} onError={setError}
 warnings={['Página 2: revisar superposición.']}
 pageDetails={[{page:2,possible_overlap:true,min_font_pt:6,text_margins_pt:[5,20,20,20]}]}/></div></>;
}
createRoot(document.getElementById('root')).render(<React.StrictMode><QA/></React.StrictMode>);
'''.replace('ENCODED', json.dumps(encoded))
    with NamedTemporaryFile(mode='w', suffix='.tsx', prefix='qa-viewer-', dir=frontend, delete=False) as handle:
        handle.write(entry)
        entry_path = Path(handle.name)
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True,
                channel=None if os.getenv('GALANT_QA_BROWSER_EXECUTABLE') else 'chromium',
                executable_path=os.getenv('GALANT_QA_BROWSER_EXECUTABLE') or None)
            page = browser.new_page(viewport={'width':1280, 'height':900})
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.route('**/__viewer_qa.html', lambda route: route.fulfill(content_type='text/html', body=
                '''<div id="root"></div><script type="module">
import RefreshRuntime from '/@react-refresh';
RefreshRuntime.injectIntoGlobalHook(window);
window.$RefreshReg$=()=>{}; window.$RefreshSig$=()=>type=>type;
window.__vite_plugin_react_preamble_installed__=true;
</script><script type="module" src="/@vite/client"></script>'''
                f'<script type="module" src="/{entry_path.name}"></script>'))
            page.goto(args.url + '/__viewer_qa.html')
            expect(page.get_by_role('button', name='Ir a página 2')).to_be_visible(timeout=20000)
            expect(page.locator('.jsm-preview')).to_have_attribute('data-ready', 'true')
            expect(page.get_by_role('img', name='Página 1 de 2').last).to_be_visible()
            page.get_by_role('button', name='Siguiente', exact=True).click()
            expect(page.get_by_label('Página del PDF')).to_have_value('2')
            expect(page.get_by_text('Posible superposición de texto. Revisa la presentación.')).to_be_visible()
            expect(page.get_by_text('Texto inferior a 7 puntos. Comprueba su legibilidad.')).to_be_visible()
            page.get_by_label('Zoom del PDF').select_option('1.5')
            expect(page.locator('.jv-pdf-page canvas')).to_have_css('width', '1263px')
            page.get_by_label('Zoom del PDF').select_option('fit')
            page.get_by_role('button', name='Ir a página 1', exact=True).click()
            expect(page.get_by_label('Página del PDF')).to_have_value('1')
            expect(page.get_by_role('button', name='Anterior', exact=True)).to_be_disabled()
            page.get_by_label('Página del PDF').fill('999')
            expect(page.get_by_label('Página del PDF')).to_have_value('2')
            with page.expect_download() as download:
                page.get_by_role('link', name='Descargar borrador').click()
            assert download.value.suggested_filename == 'QA.pdf'
            assert Path(download.value.path()).read_bytes() == base64.b64decode(encoded)
            expect(page.get_by_role('button', name='Imprimir', exact=True)).to_be_enabled()
            page.locator('.jv-pdf-print').evaluate('(frame)=>{frame.contentWindow.print=()=>{frame.dataset.printCalled="true"}}')
            page.get_by_role('button', name='Imprimir', exact=True).click()
            expect(page.locator('.jv-pdf-print')).to_have_attribute('data-print-called', 'true')
            page.get_by_role('button', name='Pantalla completa', exact=True).click()
            expect(page.get_by_role('button', name='Salir de pantalla completa', exact=True)).to_be_visible()
            page.get_by_role('button', name='Salir de pantalla completa', exact=True).click()
            expect(page.get_by_role('button', name='Pantalla completa', exact=True)).to_be_visible()
            body = page.locator('.jv-pdf-body').bounding_box()
            review = page.locator('.jv-pdf-review').first.bounding_box()
            assert body and review and body['y'] + body['height'] <= review['y'] + 1
            page.screenshot(path=str(args.output / 'viewer-desktop.png'), full_page=True)
            page.set_viewport_size({'width':390, 'height':844})
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            page.screenshot(path=str(args.output / 'viewer-mobile.png'), full_page=True)
            page.get_by_role('button', name='QA invalid', exact=True).click()
            toast = page.get_by_role('alert')
            expect(toast).to_have_count(1)
            expect(toast).to_contain_text('No se pudo cargar el visor. Abre o descarga el PDF para revisarlo.')
            bounds = toast.bounding_box()
            assert bounds and bounds['x'] <= 24 and 800 <= bounds['y'] + bounds['height'] <= 836
            toast.get_by_role('button', name='Cerrar aviso').click()
            expect(toast).to_have_count(0)
            page.get_by_role('button', name='QA restore', exact=True).click()
            expect(page.get_by_role('button', name='Ir a página 2')).to_be_visible()
            expect(page.get_by_label('Página del PDF')).to_have_value('1')
            assert not errors, errors
            from qa_javiera_studio import check_studio
            check_studio(browser, args.url, args.output, frontend)
            browser.close()
        (args.output / 'report.json').write_text(json.dumps({'status':'PASS', 'pages':2,
            'checks':['navigation','thumbnails','zoom','fit','page warnings','download bytes','print control','mobile overflow','browser errors','ready callback','bottom-left viewer failure']}, indent=2))
        print('PASS Javiera PDF viewer')
    finally:
        entry_path.unlink(missing_ok=True)


if __name__ == '__main__':
    main()
