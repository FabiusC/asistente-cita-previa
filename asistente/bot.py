"""Lógica del asistente. Nunca se conecta al sitio de citas: solo a Telegram."""
import logging
import re
from datetime import datetime, timedelta, timezone

from .config import solo_digitos
from .telegram import TelegramError

ENLACE = "https://icp.administracionelectronica.gob.es/icpplus/index.html"
TIPOS = {"sin": "Sin citas", "fallo": "Falló", "bloqueo": "Bloqueado"}
AYUDA = (
    "/consulta - enlace y botones para registrar un intento\n"
    "/cita - anotar la cita conseguida\n"
    "/informe - totales desde el último informe diario\n"
    "/pausa - detener los recordatorios\n"
    "/reanudar - volver a recibirlos\n"
    "/borrarcita - borrar la cita anotada y seguir buscando\n"
    "/ayuda - esta lista"
)
PEDIR_CITA = (
    "¡Enhorabuena! Escribe la fecha, la hora y la oficina así:\n"
    "15/01/2027 10:30 Plaza de España, Torre Norte"
)
log = logging.getLogger("asistente")


def leer_cita(texto, zona):
    """Devuelve (fecha, oficina) o None si el formato no es válido."""
    partes = re.fullmatch(r"\s*(\d{1,2}/\d{1,2}/\d{4})\s+(\d{1,2}:\d{2})\s+(\S.*?)\s*", texto, re.S)
    if not partes:
        return None
    try:
        fecha = datetime.strptime(f"{partes[1]} {partes[2]}", "%d/%m/%Y %H:%M")
    except ValueError:
        return None
    return fecha.replace(tzinfo=zona), partes[3]


class Asistente:
    def __init__(self, config, estado, api, ahora=lambda: datetime.now(timezone.utc)):
        self.c, self.e, self.api, self.ahora = config, estado, api, ahora

    def decir(self, texto, teclado=None):
        self.api.enviar(self.e["chat"], texto, teclado)

    # --- Mensajes entrantes ---

    def procesar(self, novedad):
        self.e["offset"] = novedad["update_id"] + 1
        self.e.guardar()
        if "callback_query" in novedad:
            self._boton(novedad["callback_query"])
        elif "message" in novedad:
            mensaje = novedad["message"]
            if mensaje["chat"]["type"] != "private":
                return
            if self.e["chat"] is None:
                self._vincular(mensaje)
            elif mensaje["chat"]["id"] == self.e["chat"]:
                self._texto(mensaje.get("text", ""))

    def _vincular(self, mensaje):
        chat, contacto = mensaje["chat"]["id"], mensaje.get("contact")
        if not contacto:
            self.api.enviar(chat, "Pulsa el botón para comprobar que este es tu asistente.", {
                "keyboard": [[{"text": "Compartir mi contacto", "request_contact": True}]],
                "resize_keyboard": True, "one_time_keyboard": True})
            return
        # user_id evita que alguien reenvíe la tarjeta de contacto de otra persona.
        propio = contacto.get("user_id") == mensaje["from"]["id"]
        if not propio or solo_digitos(contacto["phone_number"]) != self.c.telefono:
            self.api.enviar(chat, "Ese número no coincide con el configurado.",
                            {"remove_keyboard": True})
            return
        ahora = self.ahora().isoformat()
        self.e.update(chat=chat, vinculado=ahora, ultimo_informe=ahora)
        self.e.guardar()
        self.decir("Listo, asistente vinculado.\n\n" + AYUDA, {"remove_keyboard": True})

    def _texto(self, texto):
        orden = texto.split()[0].split("@")[0].lower() if texto.strip() else ""
        if orden == "/consulta":
            self._recordar()
        elif orden == "/cita":
            self._pedir_cita()
        elif orden == "/informe":
            self.decir(self._informe())
        elif orden in ("/pausa", "/reanudar"):
            self.e["pausado"] = orden == "/pausa"
            self.e.guardar()
            self.decir("Recordatorios en pausa." if self.e["pausado"] else "Recordatorios activos.")
        elif orden == "/borrarcita":
            self.e.update(cita=None, esperando_cita=False, ultimo_informe=self.ahora().isoformat())
            self.e.guardar()
            self.decir("Cita borrada de este asistente. Si quieres anularla de verdad, "
                       "hazlo en el sitio oficial.")
        elif self.e["esperando_cita"] and not orden.startswith("/"):
            self._anotar_cita(texto)
        else:
            self.decir(AYUDA)

    def _boton(self, pulsacion):
        mensaje = pulsacion.get("message")
        if not mensaje or self.e["chat"] is None or mensaje["chat"]["id"] != self.e["chat"]:
            return
        tipo = pulsacion.get("data")
        # Se guarda antes de responder para no perder el registro si falla la red.
        if tipo in TIPOS:
            self.e["intentos"].append({"cuando": self.ahora().isoformat(), "tipo": tipo})
            self.e.guardar()
        self._intentar("answerCallbackQuery", callback_query_id=pulsacion["id"])
        # Quitar los botones evita contar dos veces el mismo intento.
        self._intentar("editMessageReplyMarkup", chat_id=self.e["chat"],
                       message_id=mensaje["message_id"])
        if tipo in TIPOS:
            self.decir(f"Registrado: {TIPOS[tipo]}.")
        elif tipo == "cita":
            self._pedir_cita()

    def _intentar(self, metodo, **datos):
        try:
            self.api.llamar(metodo, **datos)
        except TelegramError as error:
            log.warning("%s", error)

    def _pedir_cita(self):
        self.e["esperando_cita"] = True
        self.e.guardar()
        self.decir(PEDIR_CITA)

    def _anotar_cita(self, texto):
        cita = leer_cita(texto, self.c.zona_cita)
        if cita is None:
            self.decir("No he entendido la fecha.\n" + PEDIR_CITA)
            return
        fecha, oficina = cita
        if fecha <= self.ahora():
            self.decir("Esa fecha ya ha pasado. Revísala y envíala de nuevo.")
            return
        # Los avisos cuyo momento ya pasó no se envían.
        avisos = [h for h in self.c.horas_aviso if fecha - timedelta(hours=h) > self.ahora()]
        self.e["cita"] = {"fecha": fecha.isoformat(), "oficina": oficina, "avisos": avisos}
        self.e["esperando_cita"] = False
        self.e.guardar()
        self.decir("✅ Cita anotada\n" + self._detalle_cita() +
                   "\n\nDejo de enviarte recordatorios. Guarda el justificante oficial: "
                   "este mensaje no lo sustituye.")

    def _detalle_cita(self):
        fecha = datetime.fromisoformat(self.e["cita"]["fecha"])
        return (f"Fecha: {fecha:%d/%m/%Y}\nHora: {fecha:%H:%M} (hora de la oficina)\n"
                f"Oficina: {self.e['cita']['oficina']}\nTrámite: {self.c.tramite}")

    # --- Tareas periódicas ---

    def revisar(self):
        if self.e["chat"] is None:
            return
        if self.e["cita"]:
            self._avisar_cita()
            return
        if self._toca_informe():
            self.decir(self._informe())
            self.e["ultimo_informe"] = self.ahora().isoformat()
            self.e["intentos"] = []
            self.e.guardar()
        if self._toca_recordatorio():
            self._recordar()

    def _avisar_cita(self):
        fecha = datetime.fromisoformat(self.e["cita"]["fecha"])
        avisos = self.e["cita"]["avisos"]
        vencidos = [h for h in avisos if self.ahora() >= fecha - timedelta(hours=h)]
        if not vencidos:
            return
        if self.ahora() < fecha:
            self.decir("⏰ Se acerca tu cita\n" + self._detalle_cita())
        self.e["cita"]["avisos"] = [h for h in avisos if h not in vencidos]
        self.e.guardar()

    def _toca_recordatorio(self):
        if self.e["pausado"] or self.e["esperando_cita"]:
            return False
        hora = self.ahora().astimezone(self.c.zona).time()
        inicio, fin = self.c.inicio, self.c.fin
        activo = inicio <= hora < fin if inicio < fin else hora >= inicio or hora < fin
        ultimo = self.e["ultimo_recordatorio"]
        return activo and (ultimo is None or self.ahora() - datetime.fromisoformat(ultimo)
                           >= timedelta(minutes=self.c.minutos))

    def _recordar(self):
        self.decir(f"🔔 Consulta la cita previa\nProvincia: {self.c.provincia}\n"
                   f"Trámite: {self.c.tramite}\n\n¿Cómo ha ido?", {"inline_keyboard": [
                       [{"text": "Abrir sitio oficial", "url": ENLACE}],
                       [{"text": t, "callback_data": k} for k, t in TIPOS.items()],
                       [{"text": "¡Cita conseguida!", "callback_data": "cita"}]]})
        self.e["ultimo_recordatorio"] = self.ahora().isoformat()
        self.e.guardar()

    def _toca_informe(self):
        local = self.ahora().astimezone(self.c.zona)
        previsto = datetime.combine(local.date(), self.c.hora_informe, self.c.zona)
        if previsto > local:
            previsto = datetime.combine(local.date() - timedelta(days=1),
                                        self.c.hora_informe, self.c.zona)
        return datetime.fromisoformat(self.e["ultimo_informe"]) < previsto

    def _informe(self):
        desde = datetime.fromisoformat(self.e["ultimo_informe"]).astimezone(self.c.zona)
        lineas = [f"📊 Intentos desde el {desde:%d/%m/%Y %H:%M}"]
        for clave, nombre in TIPOS.items():
            lineas.append(f"{nombre}: {sum(i['tipo'] == clave for i in self.e['intentos'])}")
        lineas.append(f"Total: {len(self.e['intentos'])}")
        return "\n".join(lineas)
