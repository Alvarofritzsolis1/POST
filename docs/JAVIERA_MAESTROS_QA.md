# Javiera: revisión de los once formatos

El reglamento aportado por el propietario se incorpora a partir de su PDF maestro de 109 páginas, sin los datos del contratista original. Su portada dice expresamente que corresponde a empresas de **menos de 10 trabajadores**. El contenido del PDF no constituye un reglamento universal ni una certificación de vigencia normativa; se debe confirmar su aplicabilidad y completar los antecedentes reales de la empresa. No se alteran las disposiciones ni las ilustraciones del cuerpo. Se sustituyen únicamente marcadores de identidad (incluidos cinco marcadores de empresa XXXXX) y se actualizan la portada y los encabezados.

El reglamento completo es un undécimo formato de empresa disponible en la revisión del expediente. Se descarga separado de los diez documentos de emisión histórica; no se registra como recepción ni se firma automáticamente. Los reglamentos y las constancias ya emitidas no se modifican. La constancia de recepción identifica el ejemplar efectivamente entregado.

Los formatos nativos conservan la trazabilidad necesaria del PTS (identificador, revisión y folio vinculante) y el catálogo original IRL. No se depende de Excel ni LibreOffice para renderizarlos. La fecha de ingreso se propone en la zona America/Santiago cuando no existe un dato real anterior; no se cambia la fecha de un contrato existente.

## Reproducción de las muestras

Desde apps/backend:

    python tests/generate_master_samples.py /tmp/javiera-master-samples

La información es ficticia, sin firma ni entrega real. No la utilice para emitir documentos laborales. El IRL mantiene todos los riesgos del cargo de carpintero y las sustancias de referencia; los controles concretos requieren confirmación en faena.

Pruebas de regresión: test_javiera_regulation.py (integridad por página y limitación de dotación), test_javiera_native_issue.py (API), test_javiera_pts_profiles.py y test_javiera_native_25_irls.py (25 cargos). Los resultados locales no sustituyen CI, revisión de interfaz, pruebas de integración, ni revisión profesional aplicable al lugar de trabajo.

Fuentes institucionales de referencia para revisión contractual:
- Dirección del Trabajo: https://dt.gob.cl/portal/1628/w3-article-60800.html
- Dirección del Trabajo: https://www.dt.gob.cl/portal/1628/w3-article-60275.html
