"""Panel del centro de control (Streamlit). Consume la API REST: `FERRO_API_URL`."""

from __future__ import annotations

import os
import re

import httpx
import pandas as pd
import pydeck as pdk
import streamlit as st

API = os.getenv("FERRO_API_URL", "http://localhost:8000").rstrip("/")

st.set_page_config(page_title="Centro de control ferroviario", layout="wide", page_icon="🚆")


@st.cache_data(ttl=20, show_spinner=False)
def get(path: str, **params):
    r = httpx.get(f"{API}{path}", params=params, timeout=15)
    r.raise_for_status()
    return r.json()


def color(delay: float) -> list[int]:
    if delay >= 30:
        return [200, 30, 30, 200]
    if delay >= 10:
        return [240, 140, 20, 200]
    if delay >= 3:
        return [240, 210, 40, 200]
    return [40, 160, 80, 180]


def parse_metrics(text: str) -> dict[str, float]:
    out: dict[str, float] = {}
    for line in text.splitlines():
        if line.startswith("#") or not line.strip():
            continue
        m = re.match(r"^(\w+(?:\{[^}]*\})?)\s+([-+0-9.eE]+|nan|inf)$", line)
        if m:
            out[m.group(1)] = float(m.group(2))
    return out


st.title("🚆 Centro de control ferroviario")
try:
    health = get("/health")
    resumen = get("/api/resumen")
except Exception as exc:  # noqa: BLE001
    st.error(f"No se puede conectar con la API ({API}): {exc}")
    st.stop()

origen = {"live": "🟢 en vivo", "cache": "🟡 caché (último estado guardado)", "sample": "🔴 muestra local (sin conexión)"}
st.caption(f"Datos: {origen.get(health['data_source'], health['data_source'])} · actualizado: "
           f"{health['updated_at'] or 'n/d'} · agente: {health['agent_mode']} · "
           "Fuente: RadarDeTrenes (Renfe y ADIF), datos orientativos")

tab_panel, tab_consulta, tab_monit = st.tabs(["Panel", "Consulta al agente", "Monitorización"])

with tab_panel:
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Trenes en circulación", resumen.get("trenes", "n/d"))
    c2.metric("Con retraso", resumen.get("con_retraso", "n/d"))
    c3.metric("Retraso medio (min)", resumen.get("retraso_medio_min", "n/d"))
    an_n = resumen.get("anomalias", {})
    c4.metric("Anomalías (críticas / avisos)", f"{an_n.get('critica', 0)} / {an_n.get('aviso', 0)}")

    min_delay = st.slider("Mostrar trenes con retraso mínimo (min)", 0, 120, 0)
    trenes = pd.DataFrame(get("/api/trenes", min_retraso=min_delay))
    todos = pd.DataFrame(get("/api/trenes", min_retraso=0))
    an = get("/api/anomalias")
    # Tren elegido en la lista de anomalías: se resalta en el mapa y se centra la vista en él.
    opciones = {"(ninguno)": []}
    for a in an[:15]:
        if a.get("trains"):
            opciones[f"{a['title']}"[:90]] = a["trains"]
    elegida = st.selectbox("Localizar en el mapa los trenes de una anomalía", list(opciones))
    sel_codes = opciones[elegida]
    foco = todos[todos["train_code"].isin(sel_codes)] if (sel_codes and not todos.empty) else pd.DataFrame()
    left, right = st.columns([3, 2])
    with left:
        if trenes.empty:
            st.info("Sin trenes para mostrar.")
        else:
            trenes["color"] = trenes["delay_min"].apply(color)
            layer = pdk.Layer("ScatterplotLayer", trenes, get_position="[lon, lat]", get_fill_color="color",
                              get_radius=2500, pickable=True, radius_min_pixels=3, radius_max_pixels=12)
            layers = [layer]
            view = pdk.ViewState(latitude=40.2, longitude=-3.7, zoom=5)
            if not foco.empty:
                layers.append(pdk.Layer("ScatterplotLayer", foco, get_position="[lon, lat]", get_fill_color=[0, 0, 0, 0],
                                        get_line_color=[20, 60, 255, 255], stroked=True, line_width_min_pixels=4,
                                        get_radius=9000, radius_min_pixels=14, radius_max_pixels=30, pickable=True))
                view = pdk.ViewState(latitude=float(foco["lat"].mean()), longitude=float(foco["lon"].mean()),
                                     zoom=7 if len(foco) == 1 else 6)
            elif sel_codes:
                st.warning("Esa anomalía no tiene un tren localizable ahora mismo.")
            st.pydeck_chart(pdk.Deck(
                layers=layers, initial_view_state=view,
                map_style=None, tooltip={"text": "{product} {train_code}\n{origin} → {destination}\nRetraso: {delay_min} min"}))
            st.caption("Verde: puntual · amarillo: ≥3 min · naranja: ≥10 min · rojo: ≥30 min")
    with right:
        st.subheader("Anomalías")
        if not an:
            st.success("Sin anomalías detectadas.")
        for a in an[:15]:
            (st.error if a["severity"] == "critica" else st.warning)(f"**{a['title']}**\n\n{a['detail']}")
        st.subheader("Incidencias en estaciones")
        inc = get("/api/incidencias")
        if inc:
            st.dataframe(pd.DataFrame(inc), width="stretch", hide_index=True)
        else:
            st.caption("Sin incidencias publicadas en las estaciones monitorizadas.")
    st.subheader("Trenes con más retraso")
    if not foco.empty:
        st.caption("Trenes localizados (círculo azul en el mapa)")
        st.dataframe(foco[["product", "train_code", "origin", "destination", "next_station", "lat", "lon", "delay_min"]],
                     width="stretch", hide_index=True)
    if not trenes.empty:
        st.dataframe(trenes.drop(columns=["color"], errors="ignore").head(30), width="stretch", hide_index=True)

with tab_consulta:
    st.write("Pregunta en lenguaje natural sobre el estado de la red. Las respuestas citan los datos y los protocolos usados.")
    ejemplos = ["¿Qué trenes llevan más retraso?", "¿Hay anomalías críticas ahora mismo?",
                "¿Qué protocolo se aplica ante un retraso propagado?"]
    cols = st.columns(len(ejemplos))
    for col, ej in zip(cols, ejemplos, strict=False):
        if col.button(ej):
            st.session_state["q"] = ej
    q = st.text_input("Consulta", key="q", max_chars=500)
    if q:
        with st.spinner("Consultando..."):
            r = httpx.post(f"{API}/api/consulta", json={"pregunta": q}, timeout=60)
        if r.status_code == 200:
            d = r.json()
            (st.warning if d.get("blocked") else st.markdown)(d["answer"])
            if d.get("sources"):
                st.caption("Fuentes: " + " · ".join(d["sources"]))
            if d.get("tool_calls"):
                with st.expander("Herramientas usadas por el agente"):
                    st.json(d["tool_calls"])
        else:
            st.error(f"Error {r.status_code}: {r.text}")

with tab_monit:
    st.subheader("Métricas del sistema y de los datos")
    m = parse_metrics(httpx.get(f"{API}/metrics", timeout=15).text)

    def total(prefix: str) -> float:
        return sum(v for k, v in m.items() if k.startswith(prefix))

    a, b, c, d = st.columns(4)
    a.metric("Peticiones HTTP", int(total("ferro_http_requests_total")))
    b.metric("Errores HTTP", int(total("ferro_http_errors_total")))
    c.metric("Consultas al agente", int(total("ferro_agent_queries_total")))
    d.metric("Bloqueos de guardarraíles", int(total("ferro_guardrail_blocks_total")))
    e, f, g, h = st.columns(4)
    e.metric("Edad de los datos (s)", round(m.get("ferro_data_age_seconds", -1), 1))
    f.metric("% trenes con retraso", f"{100 * m.get('ferro_trains_late_ratio', 0):.1f}%")
    g.metric("Tokens LLM", int(total("ferro_llm_tokens_total")))
    h.metric("Errores de ingesta", int(m.get('ferro_ingest_runs_total{result="error"}', 0)))
    hist = pd.DataFrame(get("/api/historial"))
    if not hist.empty:
        st.subheader("Histórico de retraso medio")
        st.line_chart(hist.set_index("ts")[["avg_delay", "max_delay"]])
    with st.expander("Salida en bruto de /metrics (formato Prometheus)"):
        st.code(httpx.get(f"{API}/metrics", timeout=15).text)
