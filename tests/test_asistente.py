import json
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from asistente.bot import Asistente
from asistente.config import ConfigError, desde_entorno
from asistente.estado import Estado
from asistente.telegram import Telegram, TelegramError

ENV = {"TELEGRAM_BOT_TOKEN": "prueba", "TELEGRAM_PHONE": "+34 600 000 000"}


class ApiFalsa:
    def __init__(self):
        self.enviados, self.falla = [], False

    def enviar(self, chat, texto, teclado=None):
        if self.falla:
            raise TelegramError("sin red")
        self.enviados.append((chat, texto, teclado))

    def llamar(self, metodo, **datos):
        if self.falla:
            raise TelegramError("sin red")


class Base(unittest.TestCase):
    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.ruta = Path(carpeta.name) / "datos" / "estado.json"
        self.reloj = datetime(2027, 1, 10, 9, 0, tzinfo=timezone.utc)  # 10:00 en Madrid
        self.api, self.estado, self.n = ApiFalsa(), Estado(self.ruta), 0
        self.bot = Asistente(desde_entorno(ENV), self.estado, self.api, lambda: self.reloj)

    def mensaje(self, chat=7, **campos):
        self.n += 1
        self.bot.procesar({"update_id": self.n, "message": {
            "chat": {"id": chat, "type": "private"}, "from": {"id": chat}, **campos}})

    def contacto(self, chat=7, dueno=7, numero="34600000000"):
        self.mensaje(chat, contact={"user_id": dueno, "phone_number": numero})

    def pulsar(self, dato, chat=7):
        self.n += 1
        self.bot.procesar({"update_id": self.n, "callback_query": {
            "id": "1", "data": dato, "message": {"message_id": 1, "chat": {"id": chat}}}})

    def textos(self):
        return [t for _, t, _ in self.api.enviados]


class Vinculacion(Base):
    def test_numero_correcto(self):
        self.contacto()
        self.assertEqual(Estado(self.ruta)["chat"], 7)

    def test_rechaza_otro_numero_y_contacto_ajeno(self):
        self.contacto(numero="34611111111")
        self.contacto(chat=8, dueno=7)
        self.assertIsNone(self.estado["chat"])

    def test_ignora_a_desconocidos(self):
        self.contacto()
        antes = len(self.api.enviados)
        self.mensaje(chat=9, text="/informe")
        self.pulsar("sin", chat=9)
        self.assertEqual(len(self.api.enviados), antes)
        self.assertEqual(self.estado["intentos"], [])


class Funcionamiento(Base):
    def setUp(self):
        super().setUp()
        self.contacto()
        self.api.enviados.clear()

    def test_recordatorio_respeta_intervalo_y_horario(self):
        self.bot.revisar()
        self.bot.revisar()
        self.assertEqual(len(self.api.enviados), 1)
        self.reloj += timedelta(minutes=60)
        self.bot.revisar()
        self.assertEqual(len(self.api.enviados), 2)
        self.reloj = datetime(2027, 1, 11, 2, 0, tzinfo=timezone.utc)
        self.api.enviados.clear()
        self.bot.revisar()
        self.assertFalse(any("Consulta la cita" in t for t in self.textos()))

    def test_horario_que_cruza_medianoche(self):
        self.bot.c.inicio, self.bot.c.fin = self.bot.c.fin, self.bot.c.inicio
        self.assertFalse(self.bot._toca_recordatorio())
        self.reloj = datetime(2027, 1, 10, 1, 0, tzinfo=timezone.utc)
        self.assertTrue(self.bot._toca_recordatorio())

    def test_informe_diario_una_vez_con_totales(self):
        for dato in ("sin", "sin", "fallo", "bloqueo"):
            self.pulsar(dato)
        self.estado["pausado"] = True
        self.api.enviados.clear()
        self.reloj = datetime(2027, 1, 10, 20, 0, tzinfo=timezone.utc)  # 21:00
        self.bot.revisar()
        self.bot.revisar()
        self.assertEqual(len(self.api.enviados), 1)
        texto = self.textos()[0]
        for linea in ("Sin citas: 2", "Falló: 1", "Bloqueado: 1", "Total: 4"):
            self.assertIn(linea, texto)
        self.reloj += timedelta(hours=24)
        self.bot.revisar()
        self.assertIn("Total: 0", self.textos()[-1])

    def test_informe_se_reintenta_si_falla_la_red(self):
        self.pulsar("sin")
        self.reloj += timedelta(hours=24)
        self.api.falla = True
        with self.assertRaises(TelegramError):
            self.bot.revisar()
        self.api.falla = False
        self.bot.revisar()
        self.assertTrue(any("Sin citas: 1" in t for t in self.textos()))

    def test_boton_se_guarda_aunque_falle_la_red(self):
        self.api.falla = True
        with self.assertRaises(TelegramError):
            self.pulsar("sin")
        self.assertEqual(len(Estado(self.ruta)["intentos"]), 1)

    def test_cita_confirmada_y_avisos(self):
        self.pulsar("cita")
        self.mensaje(text="mañana")
        self.mensaje(text="31/02/2027 10:30 Oficina")
        self.mensaje(text="01/01/2020 10:30 Oficina")
        self.assertIsNone(self.estado["cita"])
        self.mensaje(text="15/01/2027 10:30 Plaza de España")
        self.assertIn("Cita anotada", self.textos()[-1])
        self.assertIn("10:30", self.textos()[-1])
        self.api.enviados.clear()
        self.bot.revisar()
        self.assertEqual(self.api.enviados, [])
        self.reloj = datetime(2027, 1, 14, 9, 30, tzinfo=timezone.utc)  # 24 h antes
        self.bot.revisar()
        self.bot.revisar()
        self.assertEqual(len(self.api.enviados), 1)
        self.reloj += timedelta(hours=21)
        self.bot.revisar()
        self.assertEqual(len(self.api.enviados), 2)

    def test_pausa(self):
        self.mensaje(text="/pausa")
        self.api.enviados.clear()
        self.bot.revisar()
        self.assertEqual(self.api.enviados, [])


class Configuracion(unittest.TestCase):
    def test_errores(self):
        for cambio in ({"TELEGRAM_BOT_TOKEN": ""}, {"TELEGRAM_PHONE": ""},
                       {"REMINDER_MINUTES": "0"}, {"ACTIVE_START": "25:00"},
                       {"TIMEZONE": "Marte"}):
            with self.subTest(cambio), self.assertRaises(ConfigError):
                desde_entorno({**ENV, **cambio})


class ClienteHttp(unittest.TestCase):
    def test_envio_y_error_sin_token(self):
        recibido = []

        class Servidor(BaseHTTPRequestHandler):
            def do_POST(self):
                recibido.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                bien = self.path == "/botSECRETO/sendMessage"
                self.send_response(200 if bien else 401)
                self.end_headers()
                self.wfile.write(json.dumps(
                    {"ok": bien, "result": {}, "description": "Unauthorized"}).encode())

            def log_message(self, *args):
                pass

        servidor = HTTPServer(("127.0.0.1", 0), Servidor)
        threading.Thread(target=servidor.serve_forever, daemon=True).start()
        self.addCleanup(servidor.server_close)
        self.addCleanup(servidor.shutdown)
        api = Telegram("SECRETO", f"http://127.0.0.1:{servidor.server_port}")
        api.enviar(7, "¡Hola!")
        self.assertEqual(recibido[0], {"chat_id": 7, "text": "¡Hola!"})
        with self.assertRaises(TelegramError) as caso:
            api.llamar("getMe")
        self.assertEqual(caso.exception.codigo, 401)
        self.assertNotIn("SECRETO", str(caso.exception))


if __name__ == "__main__":
    unittest.main()
