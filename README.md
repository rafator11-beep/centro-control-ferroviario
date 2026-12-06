# Centro de control ferroviario con IA agéntica

Prototipo de centro de control para la red ferroviaria española (Renfe/ADIF): ingesta de datos de trenes en
tiempo casi real, detección de anomalías, un agente que razona con herramientas y guardarraíles, RAG sobre
protocolos, panel con mapa y monitorización. Práctica de evaluación continua de *Programación Avanzada y Entornos
de Desarrollo para la IA* (Máster en IA, UCJC).

## Arquitectura

```
RadarDeTrenes API ──► ingesta (httpx, ETag, reintentos) ──► limpieza (pandas) ──► SQLite (histórico)
                                                                   │
                                                                   ▼
                                     detector de anomalías (reglas + línea base histórica)
                                                                   │
        RAG protocolos (BM25) ──► herramientas del agente ◄────────┘
                                         │
                      agente (Claude con tool use · modo local por reglas sin clave)
                                         │  guardarraíles de entrada/salida
                                         ▼
                      FastAPI (/api/*, /metrics) ──► Streamlit (mapa, alertas, consulta, monitorización)
```

| Carpeta | Contenido |
|---|---|
| `src/ferrocontrol/ingesta` | Cliente HTTP y limpieza de datos |
| `src/ferrocontrol/almacen` | Persistencia SQLite e histórico |
| `src/ferrocontrol/anomalias` | Reglas de detección (retraso individual, propagado, incidencias) |
| `src/ferrocontrol/rag` | Índice BM25 de protocolos con citas |
| `src/ferrocontrol/agentes` | Herramientas, guardarraíles, LLM y agente |
| `src/ferrocontrol/api` | Servicio de actualización y API REST |
| `src/ferrocontrol/ui` | Panel Streamlit |
| `src/ferrocontrol/monitorizacion` | Métricas Prometheus |
| `docs/protocolos` | Base de conocimiento del RAG |
| `data/sample` | Muestra real de la flota para trabajar sin conexión |

## Ejecución

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env            # opcional: añade ANTHROPIC_API_KEY para el modo LLM
uvicorn ferrocontrol.api.app:app --factory --port 8000
streamlit run src/ferrocontrol/ui/app.py        # en otra terminal → http://localhost:8501
```

Con Docker: `cp .env.example .env && docker compose up --build` (API en :8000, panel en :8501).

Tests y lint: `pytest -q` · `ruff check src tests`.

## Datos

Fuente: API pública de [RadarDeTrenes](https://radardetrenes.com) (sin clave), que publica datos de Renfe y ADIF.
Se usa un `User-Agent` descriptivo, caché por ETag y una actualización cada 60 s, muy por debajo del límite de uso.
Los datos son orientativos y la atribución a Renfe/ADIF y RadarDeTrenes se muestra en el panel.
Limpieza: se descartan registros sin posición o fuera de España, se eliminan duplicados por id y los retrasos
negativos se llevan a 0. Un tren se considera con retraso a partir de 3 min (Cercanías) o 5 min (resto).

Orden de fuentes: **en vivo → último estado guardado → muestra local**. El origen se indica siempre en el panel
y en las respuestas del agente, para no presentar datos antiguos como tiempo real.

## Agente y guardarraíles

* Herramientas de solo lectura y lista cerrada: `estado_red`, `trenes_con_retraso`, `anomalias_activas`,
  `incidencias_activas`, `consultar_tren`, `buscar_protocolo`; máximo de llamadas por consulta configurable.
* Guardarraíles: longitud máxima, detección de intentos de *prompt injection*, restricción al dominio ferroviario,
  redacción de secretos en la salida y aviso explícito cuando no hay datos.
* Sin `ANTHROPIC_API_KEY` (o si el modelo falla) el agente responde con un planificador local por reglas, de modo
  que el sistema funciona sin coste ni dependencias externas.
* Las respuestas basadas en protocolos citan documento y sección.

## Monitorización

`/metrics` (formato Prometheus): peticiones, latencias y errores HTTP; consultas, latencia y herramientas del
agente; tokens y errores del LLM; bloqueos de guardarraíles; ejecuciones de ingesta; y métricas de datos
(edad del dato, nº de trenes, % con retraso, retraso medio, anomalías, fuente activa). La pestaña
*Monitorización* del panel las resume.

## Limitaciones

* **Base de conocimiento:** los documentos 06 y 07 resumen fuentes públicas (Reglamento (UE) 2021/782 y compromiso de puntualidad de Renfe, con URL y fecha de consulta). Los documentos 01–05 son criterios de diseño del proyecto, no procedimientos internos oficiales de Renfe/ADIF, que no son públicos.
  Sustitúyelos por documentación real si la tienes y cítalo en la memoria.
* **Cobertura:** la fuente (RadarDeTrenes) solo publica trenes de Renfe y ADIF, sin campo de operadora; otras operadoras (Iryo, Ouigo…) no aparecen porque no publican posición y retraso en abierto. Cubrirlas exigiría otra fuente.
* La detección es por reglas simples; no hay modelo predictivo.
* Si no hay incidencias publicadas en las estaciones consultadas, esa parte del panel aparece vacía.
* El índice BM25 se eligió para no descargar modelos de embeddings; la interfaz permite cambiarlo por un índice
  vectorial (p. ej. Chroma) sin tocar el agente.
