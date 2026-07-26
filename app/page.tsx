"use client";

import { useEffect, useMemo, useState } from "react";
import OpenLayersMap from "./OpenLayersMap";
import { buildAlgorithmPlan } from "./sar-routing";

type DatasetKey = "pre" | "post";
type AuxiliaryKey = "field" | "boundary";
type Output = { name: string; format: string; url: string };
type Job = { id: string; status: string; route: string; current_stage: number; warnings: string[]; outputs: Output[]; metrics: Record<string, number | string> };
const API = "http://127.0.0.1:8765";

export default function Home() {
  const [sar, setSar] = useState<Record<DatasetKey, File[]>>({ pre: [], post: [] });
  const [aux, setAux] = useState<Partial<Record<AuxiliaryKey, File>>>({});
  const [online, setOnline] = useState(false);
  const [job, setJob] = useState<Job | null>(null);
  const [running, setRunning] = useState(false);
  const [message, setMessage] = useState("");
  const plan = useMemo(() => buildAlgorithmPlan(sar.pre, sar.post), [sar]);
  const ready = sar.pre.length > 0 && sar.post.length > 0;
  const geojson = job?.outputs.find((item) => item.format === "GeoJSON");

  useEffect(() => { fetch(`${API}/health`).then((r) => setOnline(r.ok)).catch(() => setOnline(false)); }, []);
  useEffect(() => {
    if (!job?.id || !running) return;
    const timer = window.setInterval(async () => {
      try {
        const response = await fetch(`${API}/api/jobs/${job.id}`); const next: Job = await response.json(); setJob(next);
        if (next.status === "complete" || next.status === "failed") { setRunning(false); setMessage(next.status === "complete" ? "计算完成，矢量成果已加载到地图" : next.warnings.at(-1) || "处理失败"); }
      } catch { setOnline(false); }
    }, 800);
    return () => window.clearInterval(timer);
  }, [job?.id, running]);

  function addFiles(key: DatasetKey, list: FileList | null) {
    if (!list) return;
    setSar((old) => ({ ...old, [key]: [...old[key], ...Array.from(list)].filter((file, i, all) => all.findIndex((x) => x.name === file.name && x.size === file.size) === i) }));
  }
  async function start() {
    if (!ready || !online) { setMessage(!online ? "算法服务未启动，请重新打开MVP" : "请先添加灾前和灾后SAR影像"); return; }
    const form = new FormData(); sar.pre.forEach((file) => form.append("pre", file)); sar.post.forEach((file) => form.append("post", file));
    if (aux.field) form.append("field", aux.field); if (aux.boundary) form.append("boundary", aux.boundary);
    setRunning(true); setMessage("正在上传影像并建立任务……");
    try { const response = await fetch(`${API}/api/jobs`, { method: "POST", body: form }); const next = await response.json(); if (!response.ok) throw new Error(next.message || next.warnings?.join("；")); setJob(next); setMessage(aux.field || aux.boundary ? "已启用辅助数据计算" : "无辅助数据：将计算完整淹水范围"); }
    catch (error) { setRunning(false); setMessage(error instanceof Error ? error.message : "任务提交失败"); }
  }
  const progress = job ? Math.round((job.current_stage / 5) * 100) : 0;

  return <main>
    <header className="topbar"><div className="brand"><span className="brand-mark">农</span><div><strong>农灾遥感应急智能体</strong><small>AGRO EMERGENCY INTELLIGENCE</small></div></div><div className="status"><span className="pulse" />{online ? "算法服务在线" : "算法服务离线"}</div></header>
    <section className="hero"><div><p className="eyebrow"><span /> MULTI-SOURCE SAR EMERGENCY</p><h1>多源 SAR<br /><em>洪涝智能监测</em></h1><p className="lead">支持多景灾前、灾后影像自动对齐；辅助数据可选；后处理自动生成Shapefile并加载地图。</p></div><div className="mission-meta"><div><small>灾害类型</small><strong>洪涝灾害</strong></div><div><small>处理模式</small><strong>{aux.field || aux.boundary ? "辅助约束" : "全域识别"}</strong></div><div><small>任务状态</small><strong className="green">{running ? "处理中" : job?.status === "complete" ? "已完成" : "待提交"}</strong></div></div></section>
    <section className="workspace">
      <aside className="upload-panel panel"><div className="section-title"><span>01</span><div><h2>数据接入</h2><p>仅灾前和灾后SAR为必填</p></div><b>{sar.pre.length + sar.post.length}景</b></div><div className="upload-list">
        {([{ key: "pre", title: "灾前 SAR 影像", hint: "多景 Sentinel-1 GeoTIFF" }, { key: "post", title: "灾后 SAR 影像", hint: "多景 GF-3 / 陆探一号 GeoTIFF" }] as const).map((item) => <div className="sar-group" key={item.key}><label className={`upload-card ${sar[item.key].length ? "ready" : ""}`}><input type="file" multiple accept={item.key === "post" ? ".zip,.tif,.tiff" : ".tif,.tiff"} onChange={(e) => { addFiles(item.key, e.currentTarget.files); e.currentTarget.value = ""; }} /><span className="file-icon">{sar[item.key].length || "+"}</span><div><strong>{item.title}</strong><small>{sar[item.key].length ? `${sar[item.key].length}景已加入` : item.hint}</small></div><span className="file-state">选择多景</span></label>{sar[item.key].map((file, index) => <div className="scene-list" key={`${file.name}-${index}`}><div><span><i>SAR</i>{file.name}<small>{(file.size / 1048576).toFixed(1)} MB</small></span><button onClick={() => setSar((old) => ({ ...old, [item.key]: old[item.key].filter((_, i) => i !== index) }))}>×</button></div></div>)}</div>)}
        <p className="aux-label">辅助数据（可选，不上传也可计算）</p>
        {([{ key: "field", title: "耕地范围", hint: "用于筛选淹水耕地" }, { key: "boundary", title: "行政区边界", hint: "用于分区统计" }] as const).map((item) => <label className={`upload-card ${aux[item.key] ? "ready" : ""}`} key={item.key}><input type="file" accept=".zip,.geojson,.json,.gpkg" onChange={(e) => e.currentTarget.files?.[0] && setAux((old) => ({ ...old, [item.key]: e.currentTarget.files![0] }))} /><span className="file-icon">{aux[item.key] ? "✓" : "+"}</span><div><strong>{item.title}<em style={{ fontSize: 10, marginLeft: 8 }}>可选</em></strong><small>{aux[item.key]?.name || item.hint}</small></div><span className="file-state">{aux[item.key] ? "替换" : "选择"}</span></label>)}
      </div><button className="run-button" disabled={!ready || running} onClick={start}><span>{running ? "●" : "▶"}</span>{running ? `正在处理 ${progress}%` : "启动智能分析"}</button>{message && <p className="demo-link">{message}</p>}</aside>
      <section className="map-panel panel"><OpenLayersMap fieldFile={aux.field} boundaryFile={aux.boundary} resultUrl={geojson ? `${API}${geojson.url}` : undefined} /><div className="map-summary"><div><small>识别淹水面积</small><strong>{job?.metrics?.area_hectares ?? "--"} <em>ha</em></strong></div><div><small>矢量图斑</small><strong>{job?.metrics?.polygon_count ?? "--"} <em>个</em></strong></div><div><small>分析网格</small><strong>{job?.metrics?.width ?? "--"}<em> px</em></strong></div><div><small>辅助数据</small><strong>{aux.field || aux.boundary ? "已使用" : "未使用"}</strong></div></div></section>
    </section>
    <section className="lower-grid"><div className="process panel"><div className="section-title"><span>02</span><div><h2>标准化与后处理</h2><p>{plan.mode}</p></div><b>{progress}%</b></div><div className="progress-track"><i style={{ width: `${progress}%` }} /></div><div className="stage-list">{["有效重叠区", "灾前水体提取", "灾后水体提取", "水体差集后处理", "矢量化发布"].map((name, i) => <div className={i < (job?.current_stage || 0) ? "finished" : i === (job?.current_stage || 0) && running ? "working" : ""} key={name}><span>{i < (job?.current_stage || 0) ? "✓" : i + 1}</span><strong>{name}</strong><small>{i < (job?.current_stage || 0) ? "已完成" : "等待"}</small></div>)}</div></div>
      <div className="ranking panel"><div className="section-title"><span>03</span><div><h2>处理说明</h2><p>不同尺寸与覆盖范围自动标准化</p></div></div><div style={{ padding: 24, lineHeight: 2 }}><p>✓ 自动投影到灾后基准坐标系</p><p>✓ 取灾前灾后有效重叠区</p><p>✓ 多景合成、重采样与像元对齐</p><p>✓ 无辅助数据时输出完整淹水范围</p></div></div>
      <div className="outputs panel"><div className="section-title"><span>04</span><div><h2>成果中心</h2><p>计算完成后可下载</p></div></div>{job?.outputs?.length ? job.outputs.map((output) => <button key={output.url} onClick={() => window.open(`${API}${output.url}`, "_blank")}><span>▦</span><div><strong>{output.name}</strong><small>{output.format}</small></div><b>下载 →</b></button>) : <p style={{ padding: 24 }}>暂无成果，请先启动分析。</p>}</div>
    </section><footer><span>当前版本支持GeoTIFF真实计算；SAFE和ZIP可先经SNAP转换</span><b>ENGINE v0.2.0 · MVP</b></footer>
  </main>;
}
