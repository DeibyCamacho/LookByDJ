# LookByDJ 1.0 — candidata de estabilización (RC1)

Fecha de preparación: 2 de diciembre de 2026

## Alcance de esta entrega

Esta candidata parte del ZIP `LookByDJ-base` entregado para revisión. No es una reconstrucción desde cero: conserva los módulos, modelos, vistas, plantillas, migraciones y documentación que venían en esa copia.

### Cambio de código aplicado en RC1

- Se endureció `pedidos.services.cancelar_pedido()` para volver a consultar y bloquear la fila del pedido dentro de la transacción antes de comprobar el estado.
- La reposición de inventario se hace después de bloquear los inventarios en orden ascendente de ID, reduciendo el riesgo de interbloqueos.
- Se agregó una prueba para verificar que una instancia de pedido desactualizada no permite reponer existencias por segunda vez.
- No se agregó ninguna migración de base de datos para este cambio.

## Hallazgos que impiden declarar producción lista

### 1. Migraciones históricas con asignaciones predeterminadas

Las migraciones `inventario.0002_conectar_fks`, `pedidos.0002_conectar_fks` y `calificaciones.0002_conectar_fks` incorporan claves foráneas usando `default=1` y, en algunos casos, eliminan primero los campos enteros originales. Si esas migraciones ya se ejecutaron sobre datos reales, las relaciones asignadas pueden ser incorrectas y los IDs originales podrían haberse perdido.

**No ejecutar reinicios ni volver a aplicar migraciones sobre una base con datos reales.** Antes de producción, se debe restaurar una copia de seguridad previa a esas migraciones o construir un procedimiento de conciliación con evidencia externa (exportaciones, respaldos o registros originales). No se debe asignar automáticamente todo al usuario/local 1.

### 2. Elegibilidad de calificaciones

`calificaciones.forms.PERMITIR_DATOS_LEGACY_SIN_FINALIZAR` continúa en `True`. La propia documentación funcional explica que no hay un flujo web para finalizar citas y entregar pedidos. No se cambió a `False` porque bloquearía el uso de calificaciones sin proporcionar antes esos flujos de negocio.

### 3. Transiciones de estados

Los modelos tienen estados `COMPLETADA` para citas y `ENTREGADO` para pedidos, pero el flujo web revisado no expone acciones de finalización/entrega con autorización de rol. Los estados no deben cambiarse manualmente en producción sin un procedimiento autorizado y auditado.

### 4. Verificación de entorno

El entorno de preparación no cuenta con Django/PostgreSQL instalados para ejecutar la suite. Por tanto, los resultados históricos de 195 pruebas que aparecen en documentos heredados no se presentan como una ejecución realizada sobre esta RC1.

## Pasos obligatorios antes de producción

1. Identificar la versión exacta de la base de datos y obtener un respaldo verificable.
2. Auditar las relaciones `idCliente`, `idLocal`, `idProfesional`, `idProducto` e `idInventario` en los datos históricos y conciliar registros incorrectos.
3. Implementar y probar las transiciones autorizadas de cita completada y pedido entregado; después activar la elegibilidad estricta de calificaciones.
4. Instalar dependencias en un entorno limpio y ejecutar `python manage.py check`, `python manage.py makemigrations --check --dry-run` y `python manage.py test` contra PostgreSQL.
5. Ejecutar pruebas de concurrencia reales con transacciones y conexiones separadas.
6. Revisar secretos, correo, HTTPS, `DEBUG=False`, `ALLOWED_HOSTS`, archivos estáticos, copias de seguridad y restauración.

## Estado

**RC1: corrección puntual aplicada; no certificada para producción.** La etiqueta 1.0 definitiva debe asignarse únicamente después de cerrar los bloqueos anteriores y ejecutar las pruebas en el entorno objetivo.

### Documento PDF heredado

`docs/INFORME_FINAL_LookBy.pdf` se conserva como antecedente recibido, pero fue generado antes de esta RC1 y contiene afirmaciones de cierre que no han sido revalidadas sobre este paquete. No debe utilizarse como certificación de la versión 1.0 definitiva. Debe regenerarse cuando se cierren los bloqueos de este documento.
