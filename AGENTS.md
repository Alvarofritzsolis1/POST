# GALANT — coordinación de cambios y publicaciones

Estas instrucciones aplican a todas las ramas y agentes de trabajo del repositorio.

- Los chats de INE, Galancito, MAX POWER, Red de Obras y otros módulos trabajan en ramas funcionales independientes. No cambian los archivos de versión ni reservan números.
- Los PR funcionales se validan antes de integrarse en main. No integrar cambios en main durante una publicación VPS activa: el despliegue exige el SHA exacto.
- Una publicación se prepara exclusivamente mediante el coordinador descrito en docs/COORDINACION_PUBLICACIONES.md. No crear ramas alternativas con el mismo número; si existe una reserva, reutilizarla tras verificar su estado.
- No desactivar validadores, protección de credenciales, respaldo o rollback. No afirmar que una versión llegó al VPS sin evidencia del despliegue y revisión exacta.
- Antes de fusionar un PR de publicación, consultar main y el estado de los despliegues nuevamente. Si main avanzó, detener y reconciliar la reserva con el nuevo SHA.
