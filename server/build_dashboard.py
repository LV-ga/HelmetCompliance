"""Build a self-contained HTML dashboard from the project data.

Reads:
  runs/events.csv      -- MEASURED: live detector output (compliance over time)
  data/zones_sim.csv   -- SIMULATED: multi-zone coverage map
  runs/metrics.json    -- OPTIONAL: model evaluation (Stage 4), if present

Writes:
  dashboard/dashboard.html  -- open in a browser (uses vendored libs in dashboard/lib)

Data is embedded in the page, so it works from file:// with no server.
Only the map tiles need internet; without them the colored zones still render.
"""

import csv
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
EVENTS = os.path.join(HERE, "runs", "events.csv")
ZONES = os.path.join(HERE, "data", "zones_sim.csv")
METRICS = os.path.join(HERE, "runs", "metrics.json")
OUT = os.path.join(HERE, "dashboard", "dashboard.html")


def read_events():
    rows = []
    if not os.path.exists(EVENTS):
        return rows
    with open(EVENTS) as f:
        for i, r in enumerate(csv.DictReader(f)):
            rows.append({
                "i": i,
                "ts": r["ts"],
                "compliance": float(r["compliance"]),
                "state": r["state"],
                "with_helmet": int(r["with_helmet"]),
                "without_helmet": int(r["without_helmet"]),
                "mean_conf": float(r["mean_conf"]),
            })
    return rows


def read_zones():
    rows = []
    if not os.path.exists(ZONES):
        return rows
    with open(ZONES) as f:
        for r in csv.DictReader(f):
            rows.append({
                "zone_id": r["zone_id"],
                "name": r["name"],
                "lat": float(r["lat"]),
                "lon": float(r["lon"]),
                "riders": int(r["riders"]),
                "with_helmet": int(r["with_helmet"]),
                "without_helmet": int(r["without_helmet"]),
                "compliance": float(r["compliance"]),
                "severity": float(r["severity"]),
                "peak_hour": int(r["peak_hour"]),
            })
    return rows


def read_metrics():
    if os.path.exists(METRICS):
        with open(METRICS) as f:
            return json.load(f)
    return None


def summarise(events):
    if not events:
        return {"n": 0, "mean_compliance": None, "states": {}, "riders": 0}
    states = {}
    for e in events:
        states[e["state"]] = states.get(e["state"], 0) + 1
    riders = sum(e["with_helmet"] + e["without_helmet"] for e in events)
    mean_c = sum(e["compliance"] for e in events) / len(events)
    return {"n": len(events), "mean_compliance": round(mean_c, 3),
            "states": states, "riders": riders}


def build():
    data = {
        "events": read_events(),
        "zones": read_zones(),
        "metrics": read_metrics(),
        "summary": summarise(read_events()),
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    html = TEMPLATE.replace("/*__DATA__*/null", json.dumps(data))
    with open(OUT, "w") as f:
        f.write(html)
    print("wrote", OUT)
    print("  measured samples:", data["summary"]["n"],
          "| mean compliance:", data["summary"]["mean_compliance"],
          "| states:", data["summary"]["states"])
    print("  simulated zones:", len(data["zones"]),
          "| metrics:", "yes" if data["metrics"] else "no (run evaluate.py)")


TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Helmet Compliance Dashboard — Tainan</title>
<link rel="stylesheet" href="lib/leaflet.css">
<script src="lib/leaflet.js"></script>
<script src="lib/chart.umd.min.js"></script>
<style>
  :root{--bg:#f1f5f9;--card:#ffffff;--ink:#0f172a;--mut:#64748b;
        --ok:#16a34a;--warn:#f59e0b;--alert:#dc2626;--line:#e2e8f0;}
  *{box-sizing:border-box}
  body{margin:0;background:var(--bg);color:var(--ink);
       font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
  header{padding:20px 28px;background:#0f172a;color:#fff}
  header h1{margin:0;font-size:22px}
  header p{margin:4px 0 0;color:#94a3b8;font-size:13px}
  .wrap{max-width:1180px;margin:0 auto;padding:20px}
  .grid{display:grid;grid-template-columns:1fr 1fr;gap:18px}
  .card{background:var(--card);border:1px solid var(--line);border-radius:14px;
        padding:18px;box-shadow:0 1px 2px rgba(0,0,0,.04)}
  .card.full{grid-column:1 / -1}
  .card h2{margin:0 0 2px;font-size:15px}
  .tag{display:inline-block;font-size:11px;font-weight:700;letter-spacing:.04em;
       padding:2px 8px;border-radius:999px;vertical-align:middle;margin-left:8px}
  .tag.meas{background:#dcfce7;color:#166534}
  .tag.sim{background:#fef9c3;color:#854d0e}
  .sub{color:var(--mut);font-size:12px;margin:2px 0 12px}
  .kpis{display:grid;grid-template-columns:repeat(5,1fr);gap:14px}
  .kpi{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px 16px}
  .kpi .v{font-size:30px;font-weight:800;line-height:1}
  .kpi .l{color:var(--mut);font-size:12px;margin-top:6px}
  .kpi.ok .v{color:var(--ok)} .kpi.warn .v{color:var(--warn)} .kpi.alert .v{color:var(--alert)}
  #map{height:380px;border-radius:10px;border:1px solid var(--line)}
  .legend{font-size:12px;color:var(--mut);margin-top:8px}
  .legend span{display:inline-block;width:11px;height:11px;border-radius:50%;
       margin:0 4px 0 12px;vertical-align:middle}
  canvas{max-width:100%}
  table{width:100%;border-collapse:collapse;font-size:13px}
  th,td{text-align:left;padding:7px 8px;border-bottom:1px solid var(--line)}
  th{color:var(--mut);font-weight:600}
  .foot{color:var(--mut);font-size:12px;margin-top:16px;line-height:1.5}
  .pill{font-size:11px;font-weight:700;padding:2px 7px;border-radius:6px}
</style>
</head>
<body>
<header>
  <h1>Motorcycle-Helmet Compliance — Tainan</h1>
  <p>Introduction to AI in Digital City · final mini-project · IoT → Cloud → CSV → AI → Feedback</p>
</header>
<div class="wrap">

  <div class="kpis" id="kpis"></div>

  <div style="height:18px"></div>

  <div class="grid">
    <div class="card full">
      <h2>Live compliance over time <span class="tag meas">MEASURED</span></h2>
      <div class="sub">From the PC detector (<code>runs/events.csv</code>) — real YOLO detections on the camera/video feed, one sample per second.</div>
      <canvas id="ts" height="110"></canvas>
    </div>

    <div class="card">
      <h2>Zone compliance map <span class="tag sim">SIMULATED</span></h2>
      <div class="sub">Projected coverage of future ESP32-CAM nodes across Tainan. Circle colour = compliance, size = rider volume. This data is simulated, not measured.</div>
      <div id="map"></div>
      <div class="legend">compliance:
        <span style="background:#dc2626"></span>low
        <span style="background:#f59e0b"></span>mid
        <span style="background:#16a34a"></span>high
      </div>
    </div>

    <div class="card">
      <h2>Worst zones by severity <span class="tag sim">SIMULATED</span></h2>
      <div class="sub">Severity = (1 − compliance) × rider-volume share — where awareness effort would help most.</div>
      <canvas id="sev" height="200"></canvas>
    </div>

    <div class="card full" id="metricsCard" style="display:none">
      <h2>Model evaluation <span class="tag meas">MEASURED</span></h2>
      <div class="sub" id="metricsSub"></div>
      <div id="metricsBody"></div>
    </div>
  </div>

  <div class="foot" id="foot"></div>
</div>

<script>
const DATA = /*__DATA__*/null;

// ---- colour helper (compliance 0.5..1.0 -> red..green) ----
function compColor(c){
  const t = Math.max(0, Math.min(1, (c - 0.5) / 0.5));
  const hue = t * 120;               // 0=red, 120=green
  return `hsl(${hue.toFixed(0)},70%,45%)`;
}

// ---- KPIs ----
(function(){
  const s = DATA.summary, st = s.states || {};
  const mc = s.mean_compliance==null ? "—" : (s.mean_compliance*100).toFixed(0)+"%";
  const kpis = [
    {v: s.n, l:"samples logged", cls:""},
    {v: mc, l:"mean compliance", cls:""},
    {v: st.ok||0, l:"ok (green)", cls:"ok"},
    {v: st.warn||0, l:"warn (yellow)", cls:"warn"},
    {v: st.alert||0, l:"alert (red)", cls:"alert"},
  ];
  document.getElementById("kpis").innerHTML = kpis.map(k =>
    `<div class="kpi ${k.cls}"><div class="v">${k.v}</div><div class="l">${k.l}</div></div>`
  ).join("");
})();

// ---- time series ----
(function(){
  const e = DATA.events;
  if(!e.length) return;
  new Chart(document.getElementById("ts"), {
    data:{
      labels: e.map(r=>r.i),
      datasets:[
        {type:"line", label:"compliance", yAxisID:"y",
         data:e.map(r=>r.compliance), borderColor:"#2563eb",
         backgroundColor:"rgba(37,99,235,.08)", fill:true, tension:.25,
         pointRadius:0, borderWidth:2},
        {type:"bar", label:"riders detected", yAxisID:"y1",
         data:e.map(r=>r.with_helmet+r.without_helmet),
         backgroundColor:"rgba(100,116,139,.25)"}
      ]
    },
    options:{responsive:true, interaction:{mode:"index",intersect:false},
      scales:{
        y:{min:0,max:1,title:{display:true,text:"compliance"},
           ticks:{callback:v=>(v*100)+"%"}},
        y1:{position:"right",min:0,title:{display:true,text:"riders"},
            grid:{drawOnChartArea:false}},
        x:{title:{display:true,text:"sample (≈1/sec)"},ticks:{maxTicksLimit:12}}
      },
      plugins:{legend:{labels:{boxWidth:12}}}
    }
  });
})();

// ---- map ----
(function(){
  const z = DATA.zones;
  if(!z.length) return;
  const map = L.map("map", {minZoom:11, maxZoom:14}).setView([22.995,120.21], 12);
  map.setMaxBounds([[22.94,120.13],[23.06,120.29]]);
  L.tileLayer("lib/tiles/{z}/{x}/{y}.png",
    {minZoom:11, maxZoom:14,
     attribution:"Tiles © Esri (cached locally for offline demo)"}).addTo(map);
  const maxR = Math.max(...z.map(d=>d.riders));
  z.forEach(d=>{
    L.circleMarker([d.lat,d.lon], {
      radius: 8 + (d.riders/maxR)*22,
      color:"#334155", weight:1,
      fillColor: compColor(d.compliance), fillOpacity:.8
    }).addTo(map).bindPopup(
      `<b>${d.name}</b> <i>(simulated)</i><br>`+
      `compliance: <b>${(d.compliance*100).toFixed(0)}%</b><br>`+
      `riders: ${d.riders} (${d.without_helmet} without helmet)<br>`+
      `severity: ${d.severity} · peak ~${d.peak_hour}:00`
    );
  });
})();

// ---- severity ranking ----
(function(){
  const z = [...DATA.zones].sort((a,b)=>b.severity-a.severity);
  if(!z.length) return;
  new Chart(document.getElementById("sev"), {
    type:"bar",
    data:{labels:z.map(d=>d.name),
      datasets:[{label:"severity", data:z.map(d=>d.severity),
        backgroundColor:z.map(d=>compColor(d.compliance))}]},
    options:{indexAxis:"y", responsive:true,
      plugins:{legend:{display:false}},
      scales:{x:{title:{display:true,text:"severity (0–10)"}}}}
  });
})();

// ---- optional model metrics ----
(function(){
  const m = DATA.metrics;
  if(!m) return;
  function fmt(x){return x==null?"—":(+x).toFixed(3);}
  document.getElementById("metricsCard").style.display="";
  document.getElementById("metricsSub").innerHTML =
    `${m.note||""} Dataset: <b>${m.dataset||"?"}</b> — ${m.n_images} images, ${m.n_instances} instances (conf 0.25 / IoU 0.5).`;

  const pc = m.per_class||{};
  let tbl = "<table><thead><tr><th>class</th><th>precision</th><th>recall</th><th>F1</th><th>support</th></tr></thead><tbody>";
  (m.classes||Object.keys(pc)).forEach(c=>{
    const r=pc[c]||{};
    tbl += `<tr><th>${c}</th><td>${fmt(r.precision)}</td><td>${fmt(r.recall)}</td><td>${fmt(r.f1)}</td><td>${r.support??"—"}</td></tr>`;
  });
  tbl += `</tbody></table><div class="sub" style="margin-top:8px">mAP@50 <b>${fmt(m.map50)}</b> · mAP@50–95 <b>${fmt(m.map50_95)}</b></div>`;

  const b=m.baseline||{};
  const nh=pc['Without helmet']||{};
  const base = `<div style="margin-top:10px;padding:10px 12px;background:#f8fafc;border:1px solid var(--line);border-radius:10px;font-size:13px">
    <b>vs baseline</b> (${b.name}): baseline accuracy ${fmt(b.accuracy)}, but <b>0% recall on 'Without helmet'</b> — it never flags a bare head.
    The model reaches <b>${fmt(nh.recall)} recall / ${fmt(nh.f1)} F1</b> on that safety-critical class, so it beats the baseline where it matters.</div>`;

  const cm=m.confusion||{}; const L=cm.labels||[]; const M=cm.matrix||[];
  let cmt = "<div class='sub' style='margin:0 0 6px'>Confusion matrix (rows = predicted, cols = actual)</div><table><thead><tr><th></th>";
  L.forEach(l=>cmt+=`<th>${l}</th>`); cmt+="</tr></thead><tbody>";
  M.forEach((row,i)=>{ cmt+=`<tr><th>${L[i]}</th>`; row.forEach((v,j)=>{const d=(i===j&&i<L.length-1)?'font-weight:700;color:#166534':''; cmt+=`<td style="${d}">${v}</td>`;}); cmt+="</tr>";});
  cmt+="</tbody></table>";

  document.getElementById("metricsBody").innerHTML =
    `<div style="display:grid;grid-template-columns:1fr 1fr;gap:18px;align-items:start"><div>${tbl}${base}</div><div>${cmt}</div></div>`;
})();

// ---- footer ----
document.getElementById("foot").innerHTML =
  "<b>Honesty note.</b> MEASURED panels come from real YOLO detections and the live ESP32↔Firebase↔PC loop. "+
  "The <b>zone map and severity ranking are SIMULATED</b> — they project a future multi-node deployment; "+
  "only one physical node (gate-A) exists. Privacy by design: faces/heads are blurred in the live view, "+
  "no video frames are stored, and no licence plates or identities are ever recorded.";
</script>
</body>
</html>
"""


if __name__ == "__main__":
    build()
