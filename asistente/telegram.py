"""Cliente mínimo de la API de bots de Telegram."""
import json
import urllib.error
import urllib.request


class TelegramError(Exception):
    def __init__(self, mensaje, codigo=None):
        super().__init__(mensaje)
        self.codigo = codigo


class Telegram:
    def __init__(self, token, base="https://api.telegram.org"):
        self._url = f"{base}/bot{token}/"

    def llamar(self, metodo, espera=20, **datos):
        peticion = urllib.request.Request(
            self._url + metodo,
            data=json.dumps(datos).encode(),
            headers={"Content-Type": "application/json"},
        )
        # Los mensajes de error no incluyen la URL porque contiene el token.
        try:
            with urllib.request.urlopen(peticion, timeout=espera) as respuesta:
                return json.load(respuesta)["result"]
        except urllib.error.HTTPError as error:
            try:
                detalle = json.load(error).get("description", "")
            except ValueError:
                detalle = ""
            raise TelegramError(f"{metodo}: HTTP {error.code} {detalle}", error.code) from None
        except (OSError, ValueError) as error:
            raise TelegramError(f"{metodo}: {type(error).__name__}") from None

    def novedades(self, offset, segundos=20):
        return self.llamar("getUpdates", espera=segundos + 10, offset=offset,
                           timeout=segundos, allowed_updates=["message", "callback_query"])

    def enviar(self, chat, texto, teclado=None):
        datos = {"chat_id": chat, "text": texto}
        if teclado:
            datos["reply_markup"] = teclado
        return self.llamar("sendMessage", **datos)
