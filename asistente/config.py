"""Lectura y validación de las variables de entorno."""
import os
import re
from dataclasses import dataclass
from datetime import time
from pathlib import Path
from zoneinfo import ZoneInfo


class ConfigError(Exception):
    pass


def solo_digitos(telefono):
    return re.sub(r"\D", "", telefono or "")


def cargar_env(ruta):
    """Carga un .env sencillo. Las variables ya definidas tienen prioridad."""
    ruta = Path(ruta)
    if not ruta.exists():
        return
    for linea in ruta.read_text(encoding="utf-8-sig").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        clave, valor = linea.split("=", 1)
        os.environ.setdefault(clave.strip(), valor.strip().strip("\"'"))


@dataclass
class Config:
    token: str
    telefono: str
    provincia: str
    tramite: str
    minutos: int
    inicio: time
    fin: time
    hora_informe: time
    zona: ZoneInfo
    zona_cita: ZoneInfo
    horas_aviso: list


def _leer(env, clave, defecto, convertir, ayuda):
    valor = (env.get(clave) or defecto).strip()
    try:
        return convertir(valor)
    except Exception:
        raise ConfigError(f"{clave}={valor!r} no es válido. {ayuda}") from None


def _hora(valor):
    horas, minutos = valor.split(":")
    return time(int(horas), int(minutos))


def _positivo(valor):
    numero = int(valor)
    if numero < 1:
        raise ValueError
    return numero


def desde_entorno(env=os.environ):
    token = (env.get("TELEGRAM_BOT_TOKEN") or "").strip()
    telefono = solo_digitos(env.get("TELEGRAM_PHONE"))
    if not token:
        raise ConfigError("Falta TELEGRAM_BOT_TOKEN en el archivo .env.")
    if len(telefono) < 8:
        raise ConfigError("Falta TELEGRAM_PHONE, con prefijo internacional.")
    hora = "Usa el formato HH:MM."
    zona = "Usa un nombre como Europe/Madrid."
    return Config(
        token=token,
        telefono=telefono,
        provincia=(env.get("PROVINCIA") or "").strip(),
        tramite=(env.get("TRAMITE") or "").strip(),
        minutos=_leer(env, "REMINDER_MINUTES", "60", _positivo, "Usa un entero mayor que 0."),
        inicio=_leer(env, "ACTIVE_START", "08:00", _hora, hora),
        fin=_leer(env, "ACTIVE_END", "22:00", _hora, hora),
        hora_informe=_leer(env, "REPORT_TIME", "21:00", _hora, hora),
        zona=_leer(env, "TIMEZONE", "Europe/Madrid", ZoneInfo, zona),
        zona_cita=_leer(env, "APPOINTMENT_TIMEZONE", "Europe/Madrid", ZoneInfo, zona),
        horas_aviso=_leer(env, "APPOINTMENT_REMINDER_HOURS", "24,3",
                          lambda v: sorted({_positivo(x) for x in v.split(",")}, reverse=True),
                          "Usa enteros separados por comas, por ejemplo 24,3."),
    )
