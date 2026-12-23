# Activación de cuenta contra el padrón del ERP (CUIT/DNI + OTP)

## Objetivo

Cualquier cliente habilitado del ERP puede registrarse en el portal, tenga o no
facturas, demostrando quién es con su **CUIT o DNI**. Ninguna cuenta (`User` ni
`Cliente`) se crea hasta que confirma el código recibido y elige su contraseña.

## Flujo

1. `POST /api/activacion/iniciar/` `{codigo_cliente, documento}`
   - Valida el código (5 dígitos) y busca el cliente en el padrón.
   - Verifica que el CUIT/DNI corresponda al cliente.
   - `200 {numero_cliente, nombre}`. El nombre solo se devuelve con documento correcto.
2. `POST /api/activacion/enviar/` `{codigo_cliente, documento, email, whatsapp}`
   - Mismas validaciones. Guarda email y WhatsApp **en la solicitud** (no en
     `User`/`Cliente`), invalida el código anterior y envía uno nuevo.
   - Si la solicitud estaba consumida y no hay cuenta activa (cuenta borrada o
     sin contraseña), la reabre (`consumida_at` nula) y empieza un período nuevo.
   - `202 {expira_en, canales, email_enmascarado, whatsapp_enmascarado}`.
3. `POST /api/activacion/reenviar/` `{codigo_cliente}`
   - Reenvía a los contactos guardados. Cooldown 60 s. Se permite aunque el
     código haya vencido, hasta 24 h después del primer envío al mismo contacto;
     una solicitud consumida sigue respondiendo 409.
   - Máximo 6 códigos por número cada 24 h, sumando `enviar` y `reenviar` y
     aunque cambie el contacto: el séptimo responde 429 `bloqueado` sin enviar.
     La ventana se renueva a las 24 h del primer envío del período.
4. `POST /api/activacion/verificar/` `{codigo_cliente, otp}`
   - Valida el código sin consumirlo (suma intentos fallidos, 5 máximos).
5. `POST /api/activacion/confirmar/` `{codigo_cliente, otp, username, password1, password2}`
   - Valida todo antes de escribir y después crea/completa `User` + `Cliente`
     en una sola transacción, consume la solicitud y devuelve JWT (login
     automático) + `RegistroSesion` + bienvenida.

`/api/activacion/*` mantiene el throttle de 10 pedidos por hora.

## Respuestas de error

| Caso | HTTP | code |
| --- | --- | --- |
| Código inválido (no numérico o más de 5 dígitos) | 400 | |
| `Cliente` con contraseña utilizable | 409 | `ya_activa` |
| Padrón no disponible | 503 | `padron_no_disponible` |
| Código inexistente en el padrón | 404 | |
| Inhabilitado, sin documento utilizable, usuario desactivado/staff/superusuario o `User` con ese username y contraseña pero sin ficha | 409 | `requiere_ventas` |
| Número bloqueado por intentos de documento | 429 | `bloqueado` |
| Se superaron los 6 envíos de códigos en 24 h | 429 | `bloqueado` |
| Documento no coincide | 400 | `documento_no_coincide` |

Los campos aceptan texto o números JSON; listas, objetos y booleanos responden
400.

El motivo de `requiere_ventas` va al log (sin datos personales); al cliente se le
da siempre el mismo mensaje: "No podemos activar tu cuenta desde acá. Comunicate
con Ventas."

Cinco documentos incorrectos bloquean el número durante una hora (aunque cambie
la IP) y reinician el contador. Un acierto también lo reinicia. El bloqueo, la
comparación y el contador se resuelven con la fila bloqueada
(`select_for_update`), así dos pedidos simultáneos no se saltean el máximo.

## Padrón del ERP

`api/erp_clientes.py` consulta en solo lectura la tabla `clientes` de la base
`ERP_CLIENTES_DB_ALIAS` (por defecto `fasa`):

- Clave `(ZONA varchar(1), CLIENTE varchar(4))`: el número de 5 dígitos es
  `ZONA` + `CLIENTE`. La consulta usa ambos campos por separado (usa el índice).
- Columnas: `NOMBRE`, `LISTA`, `LOC_COD`, `PAGO`, `REGIVA` (con espacios o `X`),
  `percepcion`, `CUIT` (con o sin guiones, a menudo vacío), `DNI`,
  `DOMICILIO`, `INHABILITA` (`NULL` o `0000-00-00` = habilitado).
- Si la base falla se lanza `PadronNoDisponible`: nunca se confunde con "no existe".

`documento_coincide(ingresado, datos, cuits_compartidos=())`:

- Solo dígitos. Acepta DNI (7 u 8) o CUIT (11).
- DNI contra DNI, CUIT contra CUIT y cruce DNI/CUIT solo con prefijos 20, 23, 24 o 27.
- Compara sin ceros a la izquierda y con `secrets.compare_digest`.
- Nunca coincide con vacíos, menos de 7 dígitos significativos o todos iguales.
- Un CUIT repetido en más de 5 clientes del padrón nunca verifica identidad, ni
  directo ni cruzado con el DNI que contiene. El DNI propio del cliente sigue
  sirviendo.

`tiene_documento(datos)` descarta el CUIT que figura en más de 5 clientes del
padrón (hay uno genérico en 85).

## Modelo `SolicitudActivacion` (migración `0045`)

Una fila por número (`numero_cliente` único): contactos, `codigo_hash` + `salt`
(nunca el código en claro), expiración, intentos, `ultimo_envio_at`,
`primer_envio_at` (ventana de 24 h por contacto), `periodo_envio_at` + `envios`
(tope de 6 códigos por 24 h), estados de canales, `whatsapp_message_id`,
`intentos_documento`, `bloqueada_hasta`, `consumida_at`, fechas.

Reemplaza a `ActivacionOTP` en el flujo; el modelo y la tabla viejos quedan como
están, sin uso nuevo. Los cambios de intentos y bloqueos se hacen con
`select_for_update` dentro de una transacción y persisten aunque la respuesta
sea un error. Nunca se guardan ni loguean el código en claro ni el documento.

## Alta de la ficha

Al confirmar se crea (o completa) la ficha con datos del padrón:

- nombre, lista (`1` o `4`; si no, el default), localidad, forma de pago,
  IVA (`C`, `F`, `M`, `E`; si no, el default), percepción (`60` o vacío),
  CUIT si tiene 11 dígitos y domicilio.
- Defaults `ACTIVACION_DEFAULT_*`; `alta_automatica=True`.
- Si faltan localidad o forma de pago por defecto: `409 requiere_ventas`.
- Ficha existente sin contraseña: conserva sus datos comerciales y solo se
  actualizan email, WhatsApp, contraseña y usuario.

Un username solo de dígitos se rechaza si no es el propio número de cliente,
salvo que sea el usuario que la ficha ya tiene (ej: la ficha `00040` con usuario
`40` lo conserva si no se propone otro).

## Servicio Vogel WhatsApp

- `api/services/vogel_whatsapp.py` (`VogelWhatsAppClient`): `validate_configuration()`,
  `normalize_phone_ar()`, `send_text()`. Timeout configurable, traduce errores HTTP
  (401/403/404/5xx + timeout) sin exponer la key en logs, persiste `messageId`.
- No reusar `services/whatsapp.py` (Meta Cloud API del bot): son proveedores distintos.
- Config instancia por ambiente vía `.env` (`WHATSAPP_API_URL/KEY/INSTANCE_ID/TIMEOUT`).
- WhatsApp `202` = encolado: para OTP no se hace polling; si no llega, se reenvía.

## Email: cola centralizada (no SMTP directo)

El portal encola en `fe.emails_pendientes` (`api/services/email_cola.py`, modelo
no gestionado `EmailPendiente`) y los manda el servidor genera-fe-2025.

- **Base correcta: `192.168.0.117` NO, `192.168.0.150` SÍ.** La `.117` tiene
  `ENVIO_EMAILS_ACTIVO='N'`; la `.150` tiene `'S'`.
- `FE_DB_HOST=192.168.0.150`, `FE_DB_NAME=fe` (credenciales en `.env`, gitignored).
- Contrato: `estado='pendiente'`, `intentos=0`, `empresa_id=1`,
  `quien_envia=ventas@ferreteriaavenida.com.ar`, un destinatario ASCII, cuerpo
  representable en latin1.
- Si la cola no está disponible, cae a SMTP directo de Django (fallback).

## Datos pendientes (producción)

1. Cargar en el env de producción `WHATSAPP_API_URL/KEY/INSTANCE_ID/TIMEOUT` +
   `FE_DB_*` (`ACTIVACION_EMAIL_VIA_COLA=True`) y `ERP_CLIENTES_DB_ALIAS` si el
   padrón no es `fasa`.
2. Texto OTP: `Ferretería Avenida - Portal de Ventas. Tu código de verificación
   es {otp}. Vence en 10 minutos. No lo compartas con nadie.`
3. Asunto del email: `[FASA] Tu código de activación del Portal de Ventas`
   (template `emails/activacion_otp.html`).
4. Confirmar con Ventas los valores por defecto de lista, localidad, pago e IVA.

## Seguridad

- Código OTP hasheado (SHA-256 + salt), expiración y bloqueo del lado del servidor.
  Vencimiento, intentos y código se revisan con la fila bloqueada, en la misma
  transacción que suma el intento.
- El documento viaja solo en el cuerpo de `iniciar`/`enviar`, nunca en la URL ni
  en almacenamiento del navegador, y no se persiste.
- No se loguea el código ni el documento. Los canales de WhatsApp/email se
  muestran enmascarados.
- Dos confirmaciones simultáneas: una sola cuenta; la otra recibe 409.

## Verificación de aceptación

1. Cliente del padrón sin facturas ni ficha completa el flujo y queda con una
   sola cuenta, ingresado.
2. Tras `iniciar`, `enviar`, `verificar` y un `confirmar` fallido, `User` y
   `Cliente` tienen la misma cantidad que antes.
3. Sin documento correcto no se envía nada, no se devuelve el nombre y no se
   guarda contacto.
4. Cinco documentos incorrectos bloquean ese número aunque cambie la IP; el
   sexto correcto también se rechaza hasta que venza el bloqueo. Otro número no
   se ve afectado.
5. Padrón caído: 503 en `iniciar`, `enviar` y `confirmar`, sin crear nada.
6. Inhabilitado, desactivado, staff y sin documento reciben la misma respuesta
   `requiere_ventas`.
7. Ficha existente sin contraseña: se activa conservando lista, localidad, forma
   de pago e IVA.
8. El código enviado al contacto anterior deja de servir si se envía uno nuevo a
   otro contacto.
9. `documento_coincide` cubierto con DNI, CUIT con y sin guiones, cruce, empresa,
   ceros, vacíos, dígitos iguales y largos inválidos.
10. Los tests crean la tabla `clientes` en la base `fasa` de prueba y ejecutan la
    consulta real.
11. `makemigrations --check` sin cambios; `sqlmigrate api 0045` solo crea la tabla.
12. Ni el documento ni el código aparecen en los logs (test con `assertLogs`).
