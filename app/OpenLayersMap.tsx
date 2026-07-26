"use client";

import { useEffect, useRef, useState } from "react";
import Map from "ol/Map";
import View from "ol/View";
import TileLayer from "ol/layer/Tile";
import VectorLayer from "ol/layer/Vector";
import OSM from "ol/source/OSM";
import VectorSource from "ol/source/Vector";
import GeoJSON from "ol/format/GeoJSON";
import { Fill, Stroke, Style } from "ol/style";
import { ScaleLine, defaults as defaultControls } from "ol/control";
import { fromLonLat, toLonLat } from "ol/proj";
import "ol/ol.css";

type Props = { fieldFile?: File; boundaryFile?: File; resultUrl?: string };

export default function OpenLayersMap({ fieldFile, boundaryFile, resultUrl }: Props) {
  const targetRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<Map | null>(null);
  const layers = useRef<Record<string, VectorLayer<VectorSource>>>({});
  const [coords, setCoords] = useState("108.90000°E · 22.81000°N");
  const [note, setNote] = useState("等待分析成果");
  const [resultVisible, setResultVisible] = useState(true);

  useEffect(() => {
    if (!targetRef.current || mapRef.current) return;
    const field = new VectorLayer({ source: new VectorSource(), style: new Style({ fill: new Fill({ color: "rgba(185,241,33,.20)" }), stroke: new Stroke({ color: "#77a50d", width: 1.5 }) }) });
    const boundary = new VectorLayer({ source: new VectorSource(), style: new Style({ fill: new Fill({ color: "rgba(23,111,100,.04)" }), stroke: new Stroke({ color: "#174f48", width: 2, lineDash: [7, 5] }) }) });
    const result = new VectorLayer({ source: new VectorSource(), style: new Style({ fill: new Fill({ color: "rgba(35,121,255,.42)" }), stroke: new Stroke({ color: "#075bd8", width: 1.5 }) }) });
    const map = new Map({ target: targetRef.current, layers: [new TileLayer({ source: new OSM({ crossOrigin: "anonymous" }) }), field, boundary, result], view: new View({ center: fromLonLat([108.9, 22.81]), zoom: 9, minZoom: 3, maxZoom: 19 }), controls: defaultControls({ attribution: true, rotate: false }).extend([new ScaleLine({ units: "metric", bar: true, text: true, minWidth: 100 })]) });
    map.on("pointermove", (event) => { const [lon, lat] = toLonLat(event.coordinate); setCoords(`${lon.toFixed(5)}°E · ${lat.toFixed(5)}°N`); });
    mapRef.current = map; layers.current = { field, boundary, result };
    return () => { map.setTarget(undefined); mapRef.current = null; };
  }, []);

  useEffect(() => { if (fieldFile) loadLocal(fieldFile, "field", "耕地范围"); }, [fieldFile]);
  useEffect(() => { if (boundaryFile) loadLocal(boundaryFile, "boundary", "行政区边界"); }, [boundaryFile]);
  useEffect(() => {
    if (!resultUrl || !layers.current.result || !mapRef.current) return;
    fetch(resultUrl).then((response) => response.json()).then((data) => {
      const features = new GeoJSON().readFeatures(data, { dataProjection: "EPSG:4326", featureProjection: "EPSG:3857" });
      const source = layers.current.result.getSource(); source?.clear(); source?.addFeatures(features);
      if (features.length && source) mapRef.current?.getView().fit(source.getExtent(), { padding: [45, 45, 45, 45], maxZoom: 14, duration: 600 });
      setNote(`淹水矢量成果已加载 · ${features.length} 个图斑`);
    }).catch(() => setNote("成果图层加载失败"));
  }, [resultUrl]);
  useEffect(() => { layers.current.result?.setVisible(resultVisible); }, [resultVisible]);

  async function loadLocal(file: File, key: "field" | "boundary", label: string) {
    if (!/\.(geojson|json)$/i.test(file.name)) { setNote(`${label}已上传；地图预览仅支持GeoJSON`); return; }
    try {
      const features = new GeoJSON().readFeatures(await file.text(), { dataProjection: "EPSG:4326", featureProjection: "EPSG:3857" });
      const source = layers.current[key]?.getSource(); source?.clear(); source?.addFeatures(features); setNote(`${label}已加载 · ${features.length} 个要素`);
    } catch { setNote(`${label}解析失败，请检查文件格式`); }
  }

  return <>
    <div className="map-tools ol-toolbar"><div><button className="active">在线底图</button><button className={resultVisible ? "layer-on" : ""} onClick={() => setResultVisible((v) => !v)}>淹水成果</button></div><span>{note}</span></div>
    <div className="ol-map-wrap"><div ref={targetRef} className="ol-map" aria-label="应急遥感地图" /><div className="ol-coordinate">⌖ {coords}</div><div className="ol-north">N<br />↑</div><div className="ol-legend"><strong>图层</strong><span><i style={{ background: "#2379ff" }} />淹水范围</span><span><i className="ol-crop" />耕地范围（可选）</span></div></div>
  </>;
}
