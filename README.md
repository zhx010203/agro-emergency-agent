# 农灾遥感应急智能体 MVP

面向多源 SAR 洪涝监测的本地 Web 系统。支持多景灾前 Sentinel-1 与多景灾后 GF-3、陆探一号影像接入，完成影像合成与对齐、灾前/灾后水体分别提取、水体差集后处理，以及 GeoTIFF、GeoJSON、Shapefile 成果发布。

## 核心流程

1. 上传多景灾前和灾后 SAR GeoTIFF。
2. 自动投影、重采样并取有效覆盖区域。
3. 分别生成灾前水体与灾后水体掩膜。
4. 计算新增淹水：`灾后水体 AND NOT 灾前水体`。
5. 可选叠加耕地和行政区数据，并生成矢量成果。

> 原始 GF-3、陆探一号产品建议先完成定标、斑点滤波和地形校正。系统可接入 SNAP，但算法输入以带有效地理参考的 GeoTIFF 为主。

## 本地运行

环境要求：Node.js 22.13+、Python 3，以及 `numpy`、`rasterio`、`GDAL`、`pyproj`。处理原始卫星产品时还需要 SNAP。

```powershell
npm install
```

Windows 用户可双击 `Start-MVP.cmd`。也可分别启动：

```powershell
python backend/algorithm_service.py
npm run dev
```

浏览器访问 `http://localhost:3000`，算法服务健康检查地址为 `http://127.0.0.1:8765/health`。

若 Python 或数据需要放在其他盘，可在启动前设置：

```powershell
$env:AGRO_PYTHON = "D:\AgroEmergency\runtime\python.exe"
$env:AGRO_DATA_ROOT = "D:\AgroEmergency\runtime-data"
```

## 数据位置

默认运行数据位于 `backend/runtime-data/`，其中包括上传文件、任务状态和结果。该目录及遥感影像不会进入 Git。正式部署建议通过 `AGRO_DATA_ROOT` 或 `AGRO_OUTPUTS` 指向大容量数据盘。

## 团队协作

请阅读 [CONTRIBUTING.md](CONTRIBUTING.md)。不要提交 SAR 影像、计算结果、运行缓存、密钥或个人环境文件。
