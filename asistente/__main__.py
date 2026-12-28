import logging
import sys
import time
from pathlib import Path

from .bot import Asistente
from .config import ConfigError, cargar_env, desde_entorno
from .estado import Estado
from .telegram import Telegram, TelegramError

RAIZ = Path(__file__).resolve().parent.parent
log = logging.getLogger("asistente")


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cargar_env(RAIZ / ".env")
    try:
        config = desde_entorno()
    except ConfigError as error:
        sys.exit(f"Error de configuración: {error}")
    api = Telegram(config.token)
    estado = Estado(RAIZ / "datos" / "estado.json")
    asistente = Asistente(config, estado, api)
    try:
        nombre = api.llamar("getMe")["username"]
        log.info("Conectado como @%s. Ctrl+C para salir.", nombre)
    except TelegramError as error:
        if error.codigo in (401, 404):
            sys.exit("Telegram rechaza el token. Revisa TELEGRAM_BOT_TOKEN.")
        log.warning("%s. Seguiré intentándolo.", error)
    if estado["chat"] is None:
        log.info("Abre el chat con tu bot, pulsa Iniciar y comparte tu contacto.")
    while True:
        try:
            for novedad in api.novedades(estado["offset"]):
                try:
                    asistente.procesar(novedad)
                except TelegramError as error:
                    log.warning("%s", error)
            asistente.revisar()
        except TelegramError as error:
            log.warning("%s. Reintento en 10 segundos.", error)
            time.sleep(10)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nAsistente detenido.")
