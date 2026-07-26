from __future__ import annotations

import cgi
import importlib.util
import json
import os
import re
import shutil
import threading
import time
import uuid
import zipfile
from dataclasses import asdict, dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

HOST, PORT = "127.0.0.1", 8765
ROOT = Path(__file__).resolve().parent
DATA_ROOT = Path(os.environ.get("AGRO_DATA_ROOT", ROOT / "runtime-data"))
JOBS_DIR = Path(os.environ.get("AGRO_JOBS", DATA_ROOT / "jobs"))
UPLOADS_DIR = Path(os.environ.get("AGRO_UPLOADS", DATA_ROOT / "uploads"))
OUTPUTS_DIR = Path(os.environ.get("AGRO_OUTPUTS", DATA_ROOT / "outputs"))
for directory in (JOBS_DIR, UPLOADS_DIR, OUTPUTS_DIR):
    directory.mkdir(parents=True, exist_ok=True)

JOBS: dict[str, "Job"] = {}
LOCK = threading.Lock()
STAGES = ["有效重叠区", "灾前水体提取", "灾后水体提取", "水体差集后处理", "矢量化与发布"]


@dataclass
class Scene:
    name: str
    size: int
    path: str
    sensor: str
    polarization: list[str]
    date: str | None


@dataclass
class Job:
    id: str
    status: str
    route: str
    pre: list[Scene]
    post: list[Scene]
    auxiliary: dict[str, str] = field(default_factory=dict)
    current_stage: int = 0
    stages: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    outputs: list[dict[str, str]] = field(default_factory=list)
    metrics: dict[str, Any] = field(default_factory=dict)
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)


def identify_scene(path: Path) -> Scene:
    name = path.name
    value = re.sub(r"[-\s]", "_", name.upper())
    sensor = "Unknown"
    if re.search(r"SENTINEL_?1|(^|_)S1[AB]?(_|\.)", value): sensor = "Sentinel-1"
    elif re.search(r"GF_?3|GAOFEN_?3", value): sensor = "GF-3"
    elif re.search(r"LT_?1|LUTAN_?1|LAND_?EXPLORER", value): sensor = "LT-1"
    pols = [p for p in ("VV", "VH", "HH", "HV") if re.search(rf"(^|[_\-.]){p}([_\-.]|$)", value)]
    match = re.search(r"(20\d{2})[_-]?(0[1-9]|1[0-2])[_-]?([0-2]\d|3[01])", value)
    date = f"{match.group(1)}-{match.group(2)}-{match.group(3)}" if match else None
    return Scene(name, path.stat().st_size, str(path), sensor, pols, date)


def save_job(job: Job) -> None:
    JOBS[job.id] = job
    (JOBS_DIR / f"{job.id}.json").write_text(json.dumps(asdict(job), ensure_ascii=False, indent=2), encoding="utf-8")


def save_upload(item: cgi.FieldStorage, folder: Path) -> Path:
    safe_name = re.sub(r"[^\w.()\-\u4e00-\u9fff]", "_", Path(item.filename or "upload.bin").name)
    target = folder / safe_name
    with target.open("wb") as stream:
        shutil.copyfileobj(item.file, stream, length=1024 * 1024)
    return target


def form_items(form: cgi.FieldStorage, key: str) -> list[cgi.FieldStorage]:
    if key not in form: return []
    value = form[key]
    return value if isinstance(value, list) else [value]


def create_job(form: cgi.FieldStorage) -> Job:
    job_id = uuid.uuid4().hex[:12]
    folder = UPLOADS_DIR / job_id
    folder.mkdir(parents=True, exist_ok=True)
    pre_paths = [save_upload(item, folder) for item in form_items(form, "pre") if item.filename]
    post_paths = [save_upload(item, folder) for item in form_items(form, "post") if item.filename]
    auxiliary: dict[str, str] = {}
    for key in ("field", "boundary"):
        items = form_items(form, key)
        if items and items[0].filename: auxiliary[key] = str(save_upload(items[0], folder))
    pre, post = [identify_scene(path) for path in pre_paths], [identify_scene(path) for path in post_paths]
    sensors = {scene.sensor for scene in post}
    route = "GF-3/陆探一号融合" if {"GF-3", "LT-1"} <= sensors else "GF-3单源" if "GF-3" in sensors else "陆探一号单源" if "LT-1" in sensors else "通用SAR"
    warnings: list[str] = []
    if not pre: warnings.append("至少需要一景灾前影像")
    if not post: warnings.append("至少需要一景灾后影像")
    if not auxiliary: warnings.append("未提供辅助数据，将输出完整淹水范围，不进行耕地筛选和行政区统计")
    job = Job(job_id, "rejected" if not pre or not post else "queued", route, pre, post, auxiliary,
              stages=[{"name": name, "status": "waiting", "message": "等待"} for name in STAGES], warnings=warnings)
    save_job(job)
    if job.status == "queued": threading.Thread(target=run_job, args=(job.id,), daemon=True).start()
    return job


def run_job(job_id: str) -> None:
    job = JOBS[job_id]
    try:
        with LOCK: job.status = "running"; save_job(job)
        for index in range(4):
            with LOCK:
                job.current_stage = index
                job.stages[index].update(status="running", message="处理中")
                save_job(job)
            if index == 0: time.sleep(0.15)
            elif index == 1: time.sleep(0.15)
            elif index == 2: process_rasters(job)
            elif index == 3: time.sleep(0.1)
            with LOCK:
                job.current_stage = index + 1
                job.stages[index].update(status="complete", message="完成")
                save_job(job)
        with LOCK:
            job.stages[4].update(status="running", message="正在生成矢量成果")
            save_job(job)
        vectorize_result(job)
        with LOCK:
            job.current_stage = 5
            job.stages[4].update(status="complete", message="GeoJSON和Shapefile已生成")
            job.status = "complete"; job.updated_at = time.time(); save_job(job)
    except Exception as exc:
        with LOCK:
            job.status = "failed"; job.warnings.append(f"处理失败：{exc}"); job.updated_at = time.time(); save_job(job)


def extract_product_zip(zip_path: Path, destination: Path) -> list[Path]:
    destination.mkdir(parents=True, exist_ok=True)
    root = destination.resolve()
    with zipfile.ZipFile(zip_path) as archive:
        for member in archive.infolist():
            target = (destination / member.filename).resolve()
            if root != target and root not in target.parents:
                raise ValueError(f"ZIP contains an unsafe path: {member.filename}")
            archive.extract(member, destination)
    return sorted(path for path in destination.rglob("*") if path.is_file())


def product_rasters(scenes: list[Scene], job_id: str, group: str) -> list[Path]:
    rasters: list[Path] = []
    for index, scene in enumerate(scenes):
        path = Path(scene.path)
        if path.suffix.lower() in (".tif", ".tiff"):
            rasters.append(path)
        elif path.suffix.lower() == ".zip":
            files = extract_product_zip(path, UPLOADS_DIR / job_id / "extracted" / f"{group}_{index}")
            found = [item for item in files if item.suffix.lower() in (".tif", ".tiff") and item.stat().st_size > 10_000_000]
            if not found:
                raise ValueError(f"{path.name}: no main TIFF image was found in the product ZIP")
            rasters.extend(found)
    return list(dict.fromkeys(rasters))


def has_map_georeference(path: Path) -> bool:
    import rasterio
    from affine import Affine
    with rasterio.open(path) as dataset:
        crs = dataset.crs
        return bool(crs and (crs.is_projected or crs.is_geographic) and not dataset.transform.almost_equals(Affine.identity()))


def rpc_geocode(path: Path, target_crs: Any, xres: float, yres: float, output_dir: Path, job: Job) -> Path:
    from osgeo import gdal
    gdal.UseExceptions()
    source = gdal.Open(str(path))
    if source is None: raise ValueError(f"Cannot open GF-3 image: {path.name}")
    rpc = source.GetMetadata("RPC")
    sidecars = list(path.parent.glob(f"{path.stem}*.rpb")) + list(path.parent.glob(f"{path.stem}*.RPB"))
    if not rpc:
        note = "RPB exists but was not associated" if sidecars else "matching RPB is missing"
        raise ValueError(f"{path.name} has no map coordinates; {note}. Upload the unchanged complete product folder as ZIP")
    output_dir.mkdir(parents=True, exist_ok=True)
    output = output_dir / f"{path.stem}_rpc_geocoded.tif"
    transformer_options: list[str] = []
    dem = os.environ.get("AGRO_DEM")
    if dem and Path(dem).is_file():
        transformer_options.append(f"RPC_DEM={dem}")
        mode = "RPC terrain correction with DEM"
    else:
        transformer_options.append("RPC_HEIGHT=0")
        mode = "RPC quick geocoding (zero-height approximation)"
        warning = "GF-3 L1A used RPB quick geocoding without DEM; production results require DEM terrain correction"
        if warning not in job.warnings: job.warnings.append(warning)
    options = gdal.WarpOptions(format="GTiff", dstSRS=target_crs.to_wkt(), rpc=True, xRes=xres, yRes=yres,
        resampleAlg="bilinear", multithread=True, outputType=gdal.GDT_Float32, dstNodata=-9999,
        transformerOptions=transformer_options,
        creationOptions=["TILED=YES", "COMPRESS=DEFLATE", "BIGTIFF=IF_SAFER"])
    result = gdal.Warp(str(output), source, options=options)
    if result is None: raise ValueError(f"RPC geocoding failed: {path.name}")
    result = None; source = None
    job.metrics["gf3_geocoding"] = mode
    return output


def process_rasters(job: Job) -> None:
    import numpy as np
    import rasterio
    from rasterio.transform import from_bounds
    from rasterio.warp import Resampling, reproject, transform_bounds

    pre_files = product_rasters(job.pre, job.id, "pre")
    post_files = product_rasters(job.post, job.id, "post")
    if not pre_files or not post_files:
        raise ValueError("当前计算版先支持GeoTIFF；SAFE、ZIP需先经SNAP预处理为GeoTIFF")
    with rasterio.open(pre_files[0]) as ref:
        if not ref.crs or not (ref.crs.is_projected or ref.crs.is_geographic):
            raise ValueError("The pre-event reference image must have a standard CRS")
        target_crs = ref.crs
        xres, yres = abs(ref.transform.a), abs(ref.transform.e)
    geocoded_dir = OUTPUTS_DIR / job.id / "geocoded"
    post_files = [path if has_map_georeference(path) else rpc_geocode(path, target_crs, xres, yres, geocoded_dir, job) for path in post_files]

    def union_bounds(paths: list[Path]) -> tuple[float, float, float, float]:
        values = []
        for path in paths:
            with rasterio.open(path) as ds:
                if not ds.crs: raise ValueError(f"{path.name}缺少坐标系")
                values.append(transform_bounds(ds.crs, target_crs, *ds.bounds, densify_pts=21))
        return min(v[0] for v in values), min(v[1] for v in values), max(v[2] for v in values), max(v[3] for v in values)

    pb, qb = union_bounds(pre_files), union_bounds(post_files)
    bounds = (max(pb[0], qb[0]), max(pb[1], qb[1]), min(pb[2], qb[2]), min(pb[3], qb[3]))
    if bounds[0] >= bounds[2] or bounds[1] >= bounds[3]: raise ValueError("灾前与灾后影像没有空间重叠区域")
    width, height = max(1, int((bounds[2] - bounds[0]) / xres)), max(1, int((bounds[3] - bounds[1]) / yres))
    max_pixels = 25_000_000
    if width * height > max_pixels:
        scale = (width * height / max_pixels) ** 0.5
        width, height = int(width / scale), int(height / scale)
    transform = from_bounds(*bounds, width, height)

    def composite(paths: list[Path]) -> np.ndarray:
        total = np.zeros((height, width), dtype="float32")
        count = np.zeros((height, width), dtype="uint16")
        for path in paths:
            with rasterio.open(path) as src:
                dest = np.full((height, width), np.nan, dtype="float32")
                reproject(rasterio.band(src, 1), dest, src_transform=src.transform, src_crs=src.crs,
                          dst_transform=transform, dst_crs=target_crs, dst_nodata=np.nan, resampling=Resampling.bilinear)
                valid = np.isfinite(dest)
                total[valid] += dest[valid]; count[valid] += 1
        result = np.full((height, width), np.nan, dtype="float32")
        valid = count > 0; result[valid] = total[valid] / count[valid]
        return result

    pre, post = composite(pre_files), composite(post_files)
    valid = np.isfinite(pre) & np.isfinite(post)
    if not valid.any(): raise ValueError("重叠区域没有有效像元")
    def db(array: np.ndarray) -> np.ndarray:
        finite = array[np.isfinite(array)]
        return 10 * np.log10(np.maximum(np.abs(array), 1e-8)) if np.nanmedian(finite) >= 0 else array

    def otsu_threshold(array: np.ndarray, mask: np.ndarray) -> float:
        values = array[mask]
        values = values[np.isfinite(values)]
        if values.size < 32: raise ValueError("Too few valid pixels for water extraction")
        if values.size > 2_000_000:
            values = values[::max(1, values.size // 2_000_000)]
        lower, upper = np.percentile(values, [1, 99])
        if not np.isfinite(lower) or not np.isfinite(upper) or lower >= upper:
            median = float(np.median(values))
            return median - max(abs(median) * 1e-6, 1e-6)
        histogram, edges = np.histogram(values, bins=256, range=(lower, upper))
        probability = histogram.astype("float64") / max(histogram.sum(), 1)
        omega = np.cumsum(probability)
        centers = (edges[:-1] + edges[1:]) / 2
        mean = np.cumsum(probability * centers)
        variance = (mean[-1] * omega - mean) ** 2 / np.maximum(omega * (1 - omega), 1e-12)
        return float(centers[int(np.nanargmax(variance))])

    pre_db, post_db = db(pre), db(post)
    pre_water_threshold = otsu_threshold(pre_db, valid)
    post_water_threshold = otsu_threshold(post_db, valid)
    from rasterio.features import sieve
    pre_water = sieve((valid & (pre_db <= pre_water_threshold)).astype("uint8"), size=9, connectivity=8) == 1
    post_water = sieve((valid & (post_db <= post_water_threshold)).astype("uint8"), size=9, connectivity=8) == 1
    flood = sieve((valid & post_water & ~pre_water).astype("uint8"), size=9, connectivity=8) == 1
    out_dir = OUTPUTS_DIR / job.id; out_dir.mkdir(parents=True, exist_ok=True)
    profile = {"driver": "GTiff", "height": height, "width": width, "count": 1, "dtype": "uint8", "crs": target_crs,
               "transform": transform, "nodata": 0, "compress": "deflate", "tiled": True}
    for filename, data in {"pre_water.tif": pre_water, "post_water.tif": post_water, "flood_mask.tif": flood}.items():
        with rasterio.open(out_dir / filename, "w", **profile) as dst: dst.write(data.astype("uint8"), 1)
    area_square_meters = calculate_area_square_meters(flood, transform, target_crs)
    job.metrics = {"flood_pixels": int(flood.sum()), "area_square_meters": round(area_square_meters, 2),
                   "area_hectares": round(area_square_meters / 10000, 2), "crs": str(target_crs),
                   "width": width, "height": height,
                   "pre_water_threshold_db": round(pre_water_threshold, 3),
                   "post_water_threshold_db": round(post_water_threshold, 3),
                   "pre_water_pixels": int(pre_water.sum()), "post_water_pixels": int(post_water.sum())}
    job.outputs = [
        {"name": "灾前稳定水体", "format": "GeoTIFF", "url": f"/api/jobs/{job.id}/pre_water.tif"},
        {"name": "灾后水体", "format": "GeoTIFF", "url": f"/api/jobs/{job.id}/post_water.tif"},
        {"name": "新增淹水（灾后减灾前）", "format": "GeoTIFF", "url": f"/api/jobs/{job.id}/flood_mask.tif"},
    ]
    save_job(job)


def calculate_area_square_meters(mask: Any, transform: Any, crs: Any) -> float:
    from pyproj import CRS, Geod, Transformer
    target = CRS.from_user_input(crs)
    if target.is_projected:
        factors = [axis.unit_conversion_factor or 1.0 for axis in target.axis_info[:2]]
        factor_x = factors[0] if factors else 1.0
        factor_y = factors[1] if len(factors) > 1 else factor_x
        return float(mask.sum()) * abs(transform.a * transform.e) * factor_x * factor_y
    transformer = Transformer.from_crs(target, "EPSG:4326", always_xy=True)
    geod = Geod(ellps="WGS84")
    total = 0.0
    for row, count in enumerate(mask.sum(axis=1)):
        if not count: continue
        x0, y0 = transform * (0, row)
        x1, y1 = transform * (1, row + 1)
        lon0, lat0 = transformer.transform(x0, y0)
        lon1, lat1 = transformer.transform(x1, y1)
        pixel_area, _ = geod.polygon_area_perimeter([lon0, lon1, lon1, lon0], [lat0, lat0, lat1, lat1])
        total += abs(pixel_area) * int(count)
    return total


def vectorize_result(job: Job) -> None:
    import rasterio
    from rasterio.features import shapes
    from rasterio.warp import transform_geom
    out_dir = OUTPUTS_DIR / job.id
    mask_path, geojson_path = out_dir / "flood_mask.tif", out_dir / "flood_result.geojson"
    features = []
    with rasterio.open(mask_path) as src:
        mask = src.read(1)
        for geom, value in shapes(mask, mask=mask == 1, transform=src.transform, connectivity=8):
            if value != 1: continue
            wgs84 = transform_geom(src.crs, "EPSG:4326", geom, precision=7)
            features.append({"type": "Feature", "properties": {"class": "flood", "value": 1}, "geometry": wgs84})
    collection = {"type": "FeatureCollection", "name": "flood_result", "features": features}
    geojson_path.write_text(json.dumps(collection, ensure_ascii=False), encoding="utf-8")
    create_shapefile(geojson_path, out_dir)
    job.metrics["polygon_count"] = len(features)
    job.outputs.extend([
        {"name": "地图预览图层", "format": "GeoJSON", "url": f"/api/jobs/{job.id}/flood_result.geojson"},
        {"name": "淹水矢量成果", "format": "Shapefile ZIP", "url": f"/api/jobs/{job.id}/flood_result_shp.zip"},
    ])
    save_job(job)


def create_shapefile(geojson_path: Path, out_dir: Path) -> None:
    from osgeo import gdal
    gdal.UseExceptions()
    shp_path = out_dir / "flood_result.shp"
    options = gdal.VectorTranslateOptions(format="ESRI Shapefile", dstSRS="EPSG:4326")
    result = gdal.VectorTranslate(str(shp_path), str(geojson_path), options=options)
    if result is None: raise RuntimeError("Shapefile生成失败")
    result = None
    zip_path = out_dir / "flood_result_shp.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in out_dir.glob("flood_result.*"):
            if path.suffix.lower() in (".shp", ".shx", ".dbf", ".prj", ".cpg"):
                archive.write(path, path.name)


def capabilities() -> dict[str, bool]:
    result = {name: importlib.util.find_spec(name) is not None for name in ("numpy", "rasterio", "osgeo", "pyproj")}
    result["snap_gpt"] = Path(os.environ.get("SNAP_GPT", r"D:\AgroEmergency\SNAP\bin\gpt.exe")).is_file()
    result["auxiliary_optional"] = True
    result["shapefile_output"] = result["osgeo"]
    result["gf3_product_zip"] = True
    result["rpc_geocoding"] = result["osgeo"]
    return result


class Handler(BaseHTTPRequestHandler):
    def cors(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")

    def send_json(self, code: int, data: Any) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(code); self.cors()
        self.send_header("Content-Type", "application/json; charset=utf-8"); self.send_header("Content-Length", str(len(body)))
        self.end_headers(); self.wfile.write(body)

    def send_file(self, path: Path) -> None:
        if not path.is_file(): return self.send_json(404, {"error": "not_found"})
        mime = {".json": "application/geo+json", ".geojson": "application/geo+json", ".zip": "application/zip", ".tif": "image/tiff"}.get(path.suffix.lower(), "application/octet-stream")
        self.send_response(200); self.cors(); self.send_header("Content-Type", mime); self.send_header("Content-Length", str(path.stat().st_size))
        self.send_header("Content-Disposition", f'attachment; filename="{path.name}"'); self.end_headers()
        with path.open("rb") as stream: shutil.copyfileobj(stream, self.wfile, length=1024 * 1024)

    def do_OPTIONS(self) -> None: self.send_json(204, {})

    def do_GET(self) -> None:
        if self.path == "/health": return self.send_json(200, {"status": "ok", "service": "sar-algorithm", "version": "0.4.0", "capabilities": capabilities()})
        match = re.fullmatch(r"/api/jobs/([a-z0-9]+)", self.path)
        if match and match.group(1) in JOBS: return self.send_json(200, asdict(JOBS[match.group(1)]))
        file_match = re.fullmatch(r"/api/jobs/([a-z0-9]+)/([\w.\-]+)", self.path)
        if file_match and file_match.group(1) in JOBS: return self.send_file(OUTPUTS_DIR / file_match.group(1) / file_match.group(2))
        self.send_json(404, {"error": "not_found"})

    def do_POST(self) -> None:
        if self.path != "/api/jobs": return self.send_json(404, {"error": "not_found"})
        try:
            if "multipart/form-data" not in self.headers.get("Content-Type", ""): raise ValueError("请使用multipart/form-data上传文件")
            form = cgi.FieldStorage(fp=self.rfile, headers=self.headers, environ={"REQUEST_METHOD": "POST", "CONTENT_TYPE": self.headers["Content-Type"], "CONTENT_LENGTH": self.headers.get("Content-Length", "0")})
            job = create_job(form); self.send_json(202 if job.status != "rejected" else 422, asdict(job))
        except Exception as exc: self.send_json(400, {"error": "invalid_request", "message": str(exc)})

    def log_message(self, format: str, *args: Any) -> None: return


if __name__ == "__main__":
    print(f"SAR algorithm service: http://{HOST}:{PORT}", flush=True)
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
