# Verificación del informe de calidad — LookByDJ (01/12/2026)

**Rama:** `feature/conectar-fks` · **Base revisada:** `d329845` · **Documento origen:** `informe.docx`

Se revisaron los hallazgos del informe de pruebas de calidad y se contrastaron con
el código, las migraciones y las pruebas automatizadas de la rama. **No quedaron
errores pendientes**: todos los hallazgos ya estaban corregidos en la versión
`d329845` (26/11/2026). Por eso este commit solo agrega la constancia de la
verificación; no modifica la lógica de la aplicación.

## Resultado por hallazgo

| # | Hallazgo del informe | Estado | Dónde se corrigió / prueba |
|---|---|---|---|
| 1 | Registro: el apellido acepta números y caracteres especiales | Corregido | `usuarios/validators.py` (`ValidarNombrePersona`), modelo y formularios. `test_apellido_rechaza_numeros_signos_vacio_y_largo` |
| 2 | Registro: el teléfono permite guardar letras | Corregido | `ValidarTelefono` (7–15 dígitos). `test_telefono_rechaza_letras_corto_y_fijo_colombiano_de_10` |
| 3 | No existe recuperación de contraseña | Corregido | Rutas `/usuarios/recuperar/…`, vistas y plantillas. `RecuperacionClaveTests` |
| 4 | Registro de local: el teléfono permite letras | Corregido | `locales/models.py` y `locales/forms.py`. `test_telefono_con_letras_rechazado` |
| 5 | Local: máximo de caracteres exagerado | Corregido | Nombre 80, dirección 150, ciudad 100, descripción 500, teléfono 20. `test_longitudes_maximas_rechazadas` |
| 6 | Local: descripción demasiado larga y se sale del diseño | Corregido | Límite 500, `maxlength` y contador de caracteres. `test_contador_de_caracteres_esta_en_la_base` |
| 7 | Editar local con exceso de información muestra error técnico | Corregido | Límites de POST y middleware que devuelve la página `413.html`. `test_request_data_too_big_devuelve_413` |
| 8 | Crear profesional: biografía larga produce `STATUS_BREAKPOINT` | Corregido | Biografía ≤500 con `maxlength`, contador y manejo 413. `test_biografia_no_puede_superar_500_caracteres` |
| 9 | Pedido con dirección inválida sin validación adecuada | Corregido | `validadores_direccion()` en formulario, modelo y servicio. `test_form_exige_direccion_y_rechaza_texto_sin_numero` |
| 10 | Calificación: comentario demasiado largo y se sale del diseño | Corregido | Comentario ≤300, `maxlength` y clase `.linea-limitada`. `test_modelo_rechaza_comentario_mayor_a_300` |
| 11 | Mapa: error 403 / “Access blocked” al cargar los tiles | Corregido | `referrerPolicy: 'no-referrer'`, manejo de `tileerror`, listado de respaldo y estados de error. `test_plantilla_tiene_referrer_policy_y_respaldo_seguro` |
| 12 | Control de stock por local | Corregido | `pedidos/services.py` usa transacción y `select_for_update`, y rechaza inventario de otro local; permisos de inventario por local. `test_form_rechaza_inventario_de_otro_local`, `test_admin_de_otro_local_no_puede_gestionar_inventario` |

## Verificación ejecutada

- 87 pruebas de las clases que cubren directamente el informe: **OK**.
- 9 pruebas de inventario y stock por local: **OK**.
- Suite completa: **195/195 pruebas OK**.
- `manage.py check`: sin problemas.
- `makemigrations --check --dry-run`: sin cambios pendientes.
- Comprobación en navegador de `/mapas/`: tiles cargando sin 403 y sin errores de consola.
- Todas las rutas principales responden HTTP 200.

## Observaciones

- El documento original incluye 8 capturas sin texto extraíble; la última sección
  (“Control de stock por local”) solo contenía una imagen. Se contrastó con la
  documentación y las pruebas del proyecto.
- La norma vigente de nombres de persona es de **3 a 30 caracteres, solo letras y
  espacios** (`usuarios/validators.py`). El informe de calidad no solicitó cambiar
  esa longitud.
- El PR #1 sigue abierto para integrar esta rama en `main`.
