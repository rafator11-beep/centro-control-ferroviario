"""Panel del centro de control (Streamlit). Consume la API REST: `FERRO_API_URL`."""

from __future__ import annotations

import json
import os
import re

import httpx
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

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


MAP_HTML = """<!doctype html><html><head><meta charset="utf-8">
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">
<style>
 html,body{margin:0;height:100%;font-family:system-ui,sans-serif;font-size:14px}
 #wrap{display:flex;height:100%;gap:12px}
 #map{flex:3;border-radius:8px}
 #side{flex:2;overflow-y:auto;padding-right:4px}
 .card{border-left:6px solid #f0a020;background:#fff8e6;padding:8px 10px;margin:0 0 8px;border-radius:6px;cursor:pointer}
 .card.critica{border-color:#c82020;background:#fdecec}
 .card:hover,.card.on{outline:2px solid #1e3cff}
 .card b{display:block;margin-bottom:2px}
 .card small{color:#444}
 #hint{color:#666;margin:0 0 8px;font-size:12px}
 #reset{margin:0 0 8px;font-size:12px;cursor:pointer}
</style></head><body><div id="wrap"><div id="map"></div><div id="side">
<h3 style="margin:0 0 4px">Anomalías</h3>
<p id="hint">Pasa el cursor por una anomalía para ver dónde está el tren.</p>
<button id="reset">Ver toda España</button><div id="list"></div></div></div>
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<script>
const TRENES=__TRENES__, ANOM=__ANOM__;
const map=L.map('map',{preferCanvas:true}).setView([40.2,-3.7],5);
L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:18,attribution:'© OpenStreetMap'}).addTo(map);
function col(d){return d>=30?'#c81e1e':d>=10?'#f08c14':d>=3?'#f0d228':'#28a050'}
const byCode={};
TRENES.forEach(t=>{
  const m=L.circleMarker([t.lat,t.lon],{radius:5,color:'#333',weight:1,fillColor:col(t.delay_min),fillOpacity:.85}).addTo(map);
  m.bindTooltip(`${t.product} ${t.train_code}<br>${t.origin} → ${t.destination}<br>Retraso: ${t.delay_min} min`);
  (byCode[t.train_code]=byCode[t.train_code]||[]).push(t);
});
let ring=L.layerGroup().addTo(map);
function show(codes){
  ring.clearLayers();
  const ts=codes.flatMap(c=>byCode[c]||[]);
  if(!ts.length){document.getElementById('hint').textContent='Ese tren no aparece ahora mismo en los datos.';return}
  document.getElementById('hint').textContent='Tren localizado (círculo azul en el mapa).';
  ts.forEach(t=>{
    const r=L.circleMarker([t.lat,t.lon],{radius:16,color:'#1e3cff',weight:4,fill:false}).addTo(ring);
    r.bindPopup(`<b>${t.product} ${t.train_code}</b><br>${t.origin} → ${t.destination}<br>Próxima: ${t.next_station||'n/d'}<br>Retraso: ${t.delay_min} min`);
  });
  if(ts.length===1){map.setView([ts[0].lat,ts[0].lon],9)}
  else{map.fitBounds(L.latLngBounds(ts.map(t=>[t.lat,t.lon])).pad(.3),{maxZoom:9})}
  const first=ring.getLayers()[0]; if(first) first.openPopup();
}
const list=document.getElementById('list');
if(!ANOM.length){list.innerHTML='<p>Sin anomalías detectadas.</p>'}
ANOM.forEach(a=>{
  const d=document.createElement('div'); d.className='card '+a.severity;
  const b=document.createElement('b'); b.textContent=a.title;
  const s=document.createElement('small'); s.textContent=a.detail;
  d.append(b,s);
  const on=()=>{document.querySelectorAll('.card.on').forEach(x=>x.classList.remove('on'));d.classList.add('on');show(a.trains||[])};
  d.addEventListener('mouseenter',on); d.addEventListener('click',on);
  list.appendChild(d);
});
document.getElementById('reset').onclick=()=>{ring.clearLayers();map.setView([40.2,-3.7],5);document.getElementById('hint').textContent='Pasa el cursor por una anomalía para ver dónde está el tren.'};
</script></body></html>"""


def map_with_anomalies(trenes: pd.DataFrame, anomalias: list[dict]) -> None:
    """Mapa y lista de anomalías enlazados: al pasar el cursor por una anomalía se marca su tren."""
    cols = ["train_code", "product", "origin", "destination", "next_station", "lat", "lon", "delay_min"]
    datos = [] if trenes.empty else json.loads(trenes[cols].fillna("").to_json(orient="records"))
    anom = [{k: a.get(k) for k in ("title", "detail", "severity", "trains")} for a in anomalias[:25]]
    html = MAP_HTML.replace("__TRENES__", json.dumps(datos).replace("</", "<\\/"))
    html = html.replace("__ANOM__", json.dumps(anom).replace("</", "<\\/"))
    if hasattr(st, "iframe"):  # components.html está obsoleto en Streamlit recientes
        st.iframe(html, height=620)
    else:
        components.html(html, height=620)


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

    todos = pd.DataFrame(get("/api/trenes", min_retraso=0))
    tipos_sel: list[str] = []
    if not todos.empty:
        tipos = sorted(todos["product"].dropna().unique())
        tipos_sel = st.multiselect(
            "Filtrar por tipo de tren (vacío = todos)", tipos,
            placeholder="Cercanías, Alta Velocidad, Avant, Avlo, Alvia, Regional...")
        if tipos_sel:
            todos = todos[todos["product"].isin(tipos_sel)]
    an = get("/api/anomalias")
    map_with_anomalies(todos, an)
    st.caption("Verde: puntual · amarillo: ≥3 min · naranja: ≥10 min · rojo: ≥30 min. "
               "El mapa necesita conexión a internet para cargar las teselas de OpenStreetMap.")
    st.subheader("Incidencias en estaciones")
    inc = get("/api/incidencias")
    if inc:
        st.dataframe(pd.DataFrame(inc), width="stretch", hide_index=True)
    else:
        st.caption("Sin incidencias publicadas en las estaciones monitorizadas.")
    min_delay = st.slider("Mostrar en la tabla trenes con retraso mínimo (min)", 0, 120, 0)
    trenes = pd.DataFrame(get("/api/trenes", min_retraso=min_delay))
    if tipos_sel and not trenes.empty:
        trenes = trenes[trenes["product"].isin(tipos_sel)]
    st.subheader("Trenes con más retraso")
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
        st.line_chart(hist.set_index("ts")[["avg_delay", "max_delay"]].rename(
            columns={"avg_delay": "Retraso medio (min)", "max_delay": "Retraso máximo (min)"}))
    with st.expander("Todas las métricas (para Prometheus y Grafana)"):
        st.caption("Lista de las métricas que el sistema publica en /metrics. "
                   "Es el formato que lee Prometheus; aquí se muestra como tabla.")
        st.dataframe(
            pd.DataFrame({"Métrica": list(m.keys()), "Valor": list(m.values())}),
            hide_index=True, use_container_width=True,
        )
        if st.checkbox("Ver el texto en bruto de /metrics (solo para técnicos)"):
            st.code(httpx.get(f"{API}/metrics", timeout=15).text)
