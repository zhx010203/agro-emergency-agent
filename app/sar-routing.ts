export type SarSensor = "Sentinel-1" | "GF-3" | "LT-1" | "未知传感器";
export type SarScene = { name: string; sensor: SarSensor; band: "C" | "L" | "未知"; polarization: string[]; date?: string };
export type AlgorithmPlan = { pre: SarScene[]; post: SarScene[]; valid: boolean; mode: string; stages: { name: string; detail: string }[]; warnings: string[] };

export function identifySar(file: File): SarScene {
  const normalized = file.name.toUpperCase().replace(/[-\s]/g, "_");
  let sensor: SarSensor = "未知传感器"; let band: SarScene["band"] = "未知";
  if (/SENTINEL_?1|(^|_)S1[AB]?(_|\.)/.test(normalized)) { sensor = "Sentinel-1"; band = "C"; }
  else if (/GF_?3|GAOFEN_?3/.test(normalized)) { sensor = "GF-3"; band = "C"; }
  else if (/LT_?1|LUTAN_?1|LAND_?EXPLORER/.test(normalized)) { sensor = "LT-1"; band = "L"; }
  const polarization = ["VV", "VH", "HH", "HV"].filter((value) => new RegExp(`(^|[_\\-.])${value}([_\\-.]|$)`).test(normalized));
  const date = normalized.match(/(20\d{2})[_-]?(0[1-9]|1[0-2])[_-]?([0-2]\d|3[01])/);
  return { name: file.name, sensor, band, polarization, date: date ? `${date[1]}-${date[2]}-${date[3]}` : undefined };
}

export function buildAlgorithmPlan(preFiles: File[], postFiles: File[]): AlgorithmPlan {
  const pre = preFiles.map(identifySar); const post = postFiles.map(identifySar); const sensors = new Set(post.map((scene) => scene.sensor));
  const hasGF3 = sensors.has("GF-3"); const hasLT1 = sensors.has("LT-1"); const warnings: string[] = [];
  if (!pre.length) warnings.push("缺少灾前影像"); if (!post.length) warnings.push("缺少灾后影像");
  if (pre.some((scene) => scene.sensor !== "Sentinel-1")) warnings.push("灾前存在非Sentinel-1或无法识别的数据");
  if (post.some((scene) => scene.sensor === "未知传感器")) warnings.push("灾后存在无法识别的传感器，请规范文件名");
  const mode = hasGF3 && hasLT1 ? "GF-3 / 陆探一号双源融合" : hasGF3 ? "GF-3单源识别" : hasLT1 ? "陆探一号单源识别" : "通用SAR识别";
  return { pre, post, valid: pre.length > 0 && post.length > 0 && pre.every((scene) => scene.sensor === "Sentinel-1") && post.every((scene) => scene.sensor === "GF-3" || scene.sensor === "LT-1"), mode,
    stages: [
      { name: "元数据检查", detail: "识别传感器、日期、极化与空间参考" },
      { name: "网格标准化", detail: "自动统一投影、分辨率、范围和像元网格" },
      { name: "洪水识别", detail: "构建灾前基准并进行灾后低散射变化检测" },
      { name: "栅格后处理", detail: "去除稳定水体和无效像元" },
      { name: "矢量化发布", detail: "生成GeoJSON、Shapefile ZIP并加载地图" },
    ], warnings };
}
