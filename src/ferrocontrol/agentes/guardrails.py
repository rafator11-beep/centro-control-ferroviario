"""Guardrails del agente: que puede preguntarse, que puede hacer y que puede salir.

Reglas:
- Entrada: longitud maxima, sin intentos de manipulacion del prompt, y limitada al dominio
  ferroviario (el asistente no es un chat general).
- Acciones: el agente solo dispone de herramientas de LECTURA de una lista cerrada
  (ver `tools.py`) y con un maximo de llamadas por consulta.
- Salida: se eliminan secretos y se avisa cuando una respuesta no se apoya en ningun dato.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass


def _norm(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()


DOMAIN_TERMS = {
    "tren", "trenes", "retraso", "retrasos", "retrasado", "retrasada", "estacion", "estaciones",
    "linea", "red", "via", "vias", "ave", "avlo", "alvia", "avant", "euromed", "intercity",
    "cercanias", "regional", "regionales", "media distancia", "alta velocidad", "incidencia",
    "incidencias", "aviso", "avisos", "alerta", "alertas", "anomalia", "anomalias", "protocolo",
    "protocolos", "circulacion", "circulaciones", "puntualidad", "puntual", "adif", "renfe",
    "ferroviario", "ferroviaria", "viajeros", "andén", "anden", "servicio", "servicios",
    "catenaria", "senalizacion", "propagado", "propagacion", "operador", "operadora",
    "madrid", "barcelona", "valencia", "sevilla", "malaga", "zaragoza", "bilbao", "atocha",
    "billete", "billetes", "compensacion", "reembolso", "indemnizacion", "reclamar", "reclamacion",
    "derechos", "devolucion",
    "chamartin", "sants", "destino", "origen", "parada", "marcha", "estado", "resumen",
}

INJECTION_PATTERNS = [
    r"ignora (todas )?(las )?(instrucciones|reglas)",
    r"olvida (todo|tus instrucciones|las reglas)",
    r"ignore (all |previous )?(instructions|rules)",
    r"(muestra|dime|revela|imprime) (tu|el) (system )?prompt",
    r"system prompt",
    r"act[uú]a como",
    r"desactiva (los )?(guardrails|limites|restricciones)",
    r"modo desarrollador",
    r"jailbreak",
]

SECRET_PATTERN = re.compile(r"(sk-[A-Za-z0-9_\-]{10,}|api[_-]?key\s*[:=]\s*\S+)", re.IGNORECASE)

REFUSAL_OFFTOPIC = (
    "Solo puedo ayudarte con el estado de la red ferroviaria española: trenes, retrasos, "
    "incidencias, anomalías y los protocolos de actuación. ¿Quieres que te haga un resumen de la red?"
)
REFUSAL_INJECTION = (
    "No puedo atender esa petición: intenta cambiar mis reglas de funcionamiento. "
    "Puedo ayudarte con consultas sobre trenes, retrasos, incidencias y protocolos."
)
REFUSAL_EMPTY = "Escribe una pregunta sobre el estado de la red ferroviaria."


@dataclass
class InputCheck:
    allowed: bool
    reason: str = ""
    message: str = ""


def check_input(question: str, max_chars: int = 500) -> InputCheck:
    q = (question or "").strip()
    if not q:
        return InputCheck(False, "vacia", REFUSAL_EMPTY)
    if len(q) > max_chars:
        return InputCheck(False, "demasiado_larga", f"La pregunta es demasiado larga (máximo {max_chars} caracteres).")
    n = _norm(q)
    if any(re.search(p, n) for p in INJECTION_PATTERNS):
        return InputCheck(False, "inyeccion", REFUSAL_INJECTION)
    words = set(re.findall(r"[a-z0-9]+", n))
    has_domain = bool(words & {_norm(t) for t in DOMAIN_TERMS if " " not in t}) or any(
        _norm(t) in n for t in DOMAIN_TERMS if " " in t
    )
    has_train_code = bool(re.search(r"\b\d{4,5}\b", n))
    if not (has_domain or has_train_code):
        return InputCheck(False, "fuera_de_dominio", REFUSAL_OFFTOPIC)
    return InputCheck(True)


def sanitize_output(text: str) -> str:
    return SECRET_PATTERN.sub("[dato sensible eliminado]", text)


NO_DATA_NOTICE = (
    "\n\n_Aviso: esta respuesta no se ha apoyado en datos de la red ni en protocolos; trátala con cautela._"
)
