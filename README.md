# Asistente de cita previa

Bot de Telegram que te recuerda consultar la cita previa de extranjería, lleva la cuenta de tus intentos y te avisa antes de la cita.

**No accede al sitio de citas.** La consulta y la reserva las haces tú en tu navegador. El [aviso legal](https://icp.administracionelectronica.gob.es/icpplus/avisolegal) del servicio prohíbe el uso de bots y scripts para acceder sin autorización, y advierte de que puede anular las citas obtenidas así. Este proyecto no es oficial.

## Qué hace

- Envía recordatorios con el enlace oficial, con la frecuencia y el horario que elijas.
- Registra cada intento con un botón: **Sin citas**, **Falló** o **Bloqueado**.
- Envía un informe diario con los totales.
- Al conseguir cita, guarda la fecha, hora y oficina que escribas, te lo confirma y te avisa antes.

## Instalación

Necesitas [Python](https://www.python.org/downloads/) 3.9 o posterior.

1. En Telegram, habla con [@BotFather](https://t.me/BotFather), envía `/newbot` y copia el token.
2. Clona este repositorio y entra en su carpeta.
3. Prepara el entorno.

   Windows (PowerShell):

   ```powershell
   python -m venv .venv
   .venv\Scripts\python -m pip install -r requirements.txt
   Copy-Item .env.example .env
   ```

   Linux o macOS:

   ```bash
   python3 -m venv .venv
   .venv/bin/python -m pip install -r requirements.txt
   cp .env.example .env
   ```

4. Abre `.env` y rellena `TELEGRAM_BOT_TOKEN` y `TELEGRAM_PHONE`. Las demás opciones están explicadas en el archivo.
5. Arranca el asistente con `.venv\Scripts\python -m asistente` (Windows) o `.venv/bin/python -m asistente` (Linux o macOS).
6. Abre el chat con tu bot, pulsa **Iniciar** y después **Compartir mi contacto**. Hace falta una sola vez: Telegram no permite que un bot escriba primero a un número de teléfono.

El asistente funciona mientras el programa esté abierto y el equipo encendido. Si se apaga a la hora del informe, lo envía al volver a arrancar.

## Comandos

| Comando | Acción |
| --- | --- |
| `/consulta` | Enlace y botones para registrar un intento |
| `/cita` | Anotar la cita conseguida |
| `/informe` | Totales desde el último informe diario |
| `/pausa` y `/reanudar` | Detener o activar los recordatorios |
| `/borrarcita` | Borrar la cita anotada y seguir buscando |

## Privacidad

El token y el teléfono están solo en `.env`; los intentos y la cita, en `datos/estado.json`. Git ignora ambos. No se pide el NIE. Los mensajes del bot pasan por Telegram.

Para vincular otro número, detén el asistente, cambia `TELEGRAM_PHONE` y borra `datos/estado.json`.

## Pruebas

```
python -m unittest
```
