# LookByDJ

Aplicación web construida con Django y PostgreSQL para la gestión de locales, servicios, profesionales, citas, productos, inventario, pedidos, pagos y calificaciones.

## Preparación local

1. Crear y activar un entorno virtual.
2. Instalar dependencias: `pip install -r requirements.txt`.
3. Configurar las variables de entorno tomando `.env.example` como referencia.
4. Crear la base de datos PostgreSQL indicada en la configuración.
5. Desde `lookby_proyecto/`, ejecutar `python manage.py migrate` y luego `python manage.py runserver`.

Consulta `docs/SEGURIDAD_Y_CONFIGURACION.md` para los detalles de configuración y `docs/PLAN_PRUEBAS.md` para el plan de validación.

## Versión

Esta copia se entrega como **LookByDJ 1.0 RC1 (candidata de estabilización)**. Antes de desplegar con datos reales, es obligatorio leer `docs/RELEASE_NOTES_1.0_RC1.md`, especialmente las advertencias sobre migraciones históricas y relaciones de datos.

## Pruebas

Desde `lookby_proyecto/`, con las dependencias y PostgreSQL configurados:

```powershell
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
```

Los resultados de pruebas consignados en informes anteriores pertenecen a la versión y entorno allí descritos; deben volver a ejecutarse sobre esta candidata.
