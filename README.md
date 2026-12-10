# Avalúos

Aplicación Django para gestionar los expedientes del esquema PostgreSQL `avaluos`. El identificador visible de cada expediente es `avaluo.id`.

## Ejecución local en Windows

Descomprime la carpeta, abre PowerShell en el directorio que contiene `manage.py` y ejecuta con Python 3.12 instalado.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py preparar_demo
.\.venv\Scripts\python.exe manage.py createsuperuser
.\.venv\Scripts\python.exe manage.py runserver
```

Abre http://127.0.0.1:8000/ e ingresa con el superusuario creado. En **Administración → Usuarios**, crea las cuentas y asígnales uno de los cuatro grupos. Marca **Es staff** en las cuentas que deban entrar al administrador nativo. Para un administrador de gestión asigna el grupo **Administrador** y la marca de staff. El superusuario ya tiene acceso.

En **Administración → Vínculos de avaluador**, vincula la cuenta del grupo Avaluador al profesional correspondiente del catálogo. La relación usa `avaluador.t_id`. La autenticación la gestiona Django. La instalación de prueba incluye un avaluador, un cliente y una combinación entidad–producto. El comando de demo es repetible.

## Perfiles

| Perfil | Trabajo desde la interfaz |
| --- | --- |
| Recepción | Consulta todos los expedientes, radica en RADICADO, lo envía a asignación y marca el envío al cliente. Solo edita los que siguen en RADICADO. |
| Avaluador | Consulta sus encargos, registra visita y concepto, y los envía a revisión; también corrige los devueltos. |
| Revisor | Asigna avaluadores a los expedientes pendientes y revisa los que vuelven de montaje; puede aprobar o devolver para corrección. |
| Administrador | Consulta todos los registros, opera el flujo y gestiona usuarios, vínculos y catálogos desde Django Admin. |

El flujo es RADICADO → PENDIENTE ASIGNACION → MONTAJE → EN REVISION. El revisor puede devolver a CORRECCION, que retorna al avaluador; al aprobar, queda TERMINADO PENDIENTE DE ENVIAR AL CLIENTE en la bandeja de Recepción, y al marcar el envío pasa a ENTREGADO. Las decisiones conservan las observaciones anteriores y registran autor y fecha en `avaluo.observacion`. Además, cada radicación, edición y transición del avalúo genera una versión consultable desde su ficha. Solo el grupo Administrador puede restaurarla; la restauración conserva las versiones anteriores y crea un evento nuevo. Los nuevos estados se guardan en la columna existente `avaluo.estado`; los modelos de negocio son `managed=False`, por lo que `manage.py migrate` no modifica esa tabla.

## Conectar la base existente

La base `default` de Django guarda las cuentas, grupos, sesiones y vínculos en `db.sqlite3`. El alias `origen` dirige los seis modelos de negocio a PostgreSQL. Los modelos tienen `managed=False`. Las migraciones se ejecutan únicamente sobre `default`. Las variables siguientes se configuran en la misma sesión de PowerShell que ejecuta el servidor.

```powershell
$env:AVALUOS_PGHOST = "db.bkcaskyuivkaumqhkrbw.supabase.co"
$env:AVALUOS_PGPORT = "5432"
$env:AVALUOS_PGDATABASE = "postgres"
$env:AVALUOS_PGUSER = "postgres"
$env:AVALUOS_PGPASSWORD = [System.Net.NetworkCredential]::new("", (Read-Host "Contraseña PostgreSQL" -AsSecureString)).Password
.\.venv\Scripts\python.exe manage.py comprobar_origen
.\.venv\Scripts\python.exe manage.py runserver
```

La contraseña se solicita de forma oculta y no se guarda en el código. Antes de ejecutar `comprobar_origen`, crea la tabla de historial en Supabase siguiendo la sección **Historial de avalúos**. Ejecuta los comandos en la misma ventana de PowerShell que usas para iniciar Django.

En el primer arranque con PostgreSQL, ejecuta también `manage.py migrate` y `manage.py createsuperuser` con las variables ya configuradas. Django utiliza entonces `db_cuentas_postgres.sqlite3` para separar las cuentas de las de demostración. Puedes elegir su ruta con `DJANGO_AUTH_DB`.

Usa los parámetros de conexión directa o de sesión de tu instancia y un usuario PostgreSQL dedicado. La conexión usa SSL y el esquema `avaluos`. El rol necesita USAGE del esquema, lectura de los modelos y permisos de escritura sobre las tablas y secuencias de las operaciones habilitadas. Las tablas de negocio tienen RLS activo en el esquema consultado. Las políticas deben permitir esas operaciones para la cuenta técnica. Las sesiones Django no transmiten una identidad Supabase Auth a PostgreSQL. Los permisos de interfaz se aplican en el servidor Django. Para un PostgreSQL local sin TLS configura `AVALUOS_SSLMODE=disable` únicamente en desarrollo local.

### Cambiar `oferta.foto` a binario

La columna `avaluos.oferta.foto` debe ser `bytea` en Supabase. La aplicación recibe imágenes de hasta 5 MB y las guarda como binario. `Oferta` usa `managed=False`, por lo que `manage.py migrate` no altera esta tabla.

### Historial de avalúos

`AvaluoHistorial` también usa `managed=False`. Para crear `avaluos.avaluo_historial` y sus permisos, revisa y ejecuta una sola vez [`origen/sql/avaluo_historial.sql`](./origen/sql/avaluo_historial.sql) como propietario del esquema. Sustituye `avaluos_app` por el rol técnico real de Django, que debe existir y no tener `BYPASSRLS`. La política de historial permite a ese rol consultar e insertar eventos, pero no actualizarlos ni borrarlos; el rol tiene acceso a todo el historial y debe usarse solo desde el servidor. No se crea una FK al usuario Django porque sus cuentas están en otra base; se guardan el ID y el nombre de usuario como valores.

Este SQL configura RLS únicamente para la tabla de historial; no resuelve las políticas faltantes en las tablas de negocio existentes. Verifica los permisos de lectura/escritura requeridos por el flujo en un entorno apropiado antes de desplegar. La demo SQLite crea esta tabla al ejecutar `manage.py preparar_demo`.

Para alternar entre prueba y datos reales, utiliza una base de cuentas Django independiente por entorno. Los vínculos apuntan al identificador numérico del catálogo de cada entorno. Al configurar un nuevo entorno, crea de nuevo los vínculos con los avaluadores correctos. Conserva copias del archivo de cuentas de cada instalación.

## Organización

- `origen/models.py` contiene las entidades Cliente, Avaluador, Entidad, Producto, Relacion y Avaluo. Las claves foráneas reflejan el esquema, en particular `avaluador_asig → avaluador.t_id`. Los campos con enum tienen sus valores reales y el documento numérico conserva su precisión PostgreSQL.
- `gestion/perfiles.py` define el alcance de la bandeja por usuario. `gestion/forms.py` valida la radicación y las decisiones del flujo. `gestion/views.py` coordina las peticiones y las actualizaciones condicionales.
- `templates/components/` contiene la navegación, los campos y la etiqueta de estado. Las pantallas componen estas piezas sobre una plantilla base y comparten estilos en `static/app.css`.
- `config/` contiene ajustes, rutas y las entradas WSGI y ASGI.

## Pruebas

Ejecuta `python manage.py test` en modo demo, sin las variables de conexión PostgreSQL. Las pruebas usan bases temporales. Para un despliegue configura `DJANGO_DEBUG=0`, una `DJANGO_SECRET_KEY` propia y `DJANGO_ALLOWED_HOSTS`, además de HTTPS, servidor WSGI/ASGI y servicio de archivos estáticos.
