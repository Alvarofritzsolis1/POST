# Editor maestro de Javiera

Entrada: Configuración de automatización → Matrices y diagnóstico.

- La aplicación no pide ni abre un Excel. El catálogo nativo ya distribuido en el repositorio sirve como contenido inicial en los cargos sin revisión administrada.
- Las matrices de la organización se guardan en la tabla existente `javiera_matrices`. Se muestran separadamente el contenido inicial, los borradores y la revisión aprobada.
- Los documentos nativos nuevos preferirán las revisiones aprobadas por cargo y tipo de matriz. Los documentos ya emitidos y los borradores existentes conservan su contenido. No se cambia ningún archivo de versión ni el despliegue.
- La detección es estructural: apartados o campos ausentes, marcadores pendientes, registros de origen distintos y relación faltante. La validación profesional de la prevención y de las HDS continúa siendo necesaria. La revisión de dibujo no certifica la impresión.

## Edición masiva con IA

1. Desde el editor, Exportar para revisión descarga un JSON de datos técnicos, sin expedientes ni trabajadores.
2. Para modificar, devuelve un archivo JSON de este esquema:
```json
{
  "schema": "javiera-matrices-v1",
  "changes": [
    {
      "cargo": "CARGO EXACTO DEL ARCHIVO",
      "kind": "PERFILES",
      "token": "COPIAR EL TOKEN DE LA CELDA",
      "base_id": "COPIAR EL ID DE current O DE LA VARIANTE ELEGIDA; null SI NO EXISTE",
      "sections": ["Texto revisado"]
    }
  ]
}
```
3. Importar cambios muestra la comparación antes/después. El sistema no publica desde el archivo. Los tokens están ligados al estado de origen y a la organización; una edición concurrente impide guardar el lote completo.
4. Guardar borradores crea revisiones nuevas en una transacción, respetando las revisiones vigentes. El flujo preventivo existente es responsable de aprobarlas.

No inventar productos, HDS, tareas ni controles. No copiar matrices entre cargos por semejanza de nombre. Si falta evidencia, dejar el dato pendiente y revisarlo con prevención.

## Pruebas

`apps/backend/tests/test_javiera_master_matrices.py`: diagnóstico sobre catálogo real, lote atómico, bloqueo de versiones antiguas, conservación de fuentes y selección de revisión aprobada para generación nativa.
