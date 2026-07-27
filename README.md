# 农灾遥感应急智能体（Agro Emergency Agent）

面向农业洪涝灾害的多源 SAR 遥感监测 MVP。系统提供多景影像接入、空间标准化、灾前/灾后水体分别提取、新增淹水识别、面积统计、矢量化、在线地图预览和成果下载，并为后续专业制图、自动报告与大语言模型接入预留模块化接口。

> 当前仓库是可运行的研发版，不等同于经过业务验收的生产系统。正式灾情结论仍需结合预处理质量、地面调查和遥感专家复核。

## 项目目标

将传统的人工应急遥感流程逐步升级为：

```text
数据上传 → 质量检查 → SAR处理 → 水体识别 → 新增淹水提取
        → 面积统计 → 矢量成果 → 专业制图 → 自动报告 → 辅助决策
```

主要应用场景：

- 洪涝灾害快速监测；
- 耕地淹水范围提取；
- 多乡镇或行政区面积统计；
- 应急专题图、监测报告和领导简报生成；
- 多源 SAR 数据处理流程验证。

## 当前状态

| 模块 | 状态 | 说明 |
|---|---|---|
| 多景灾前/灾后上传 | 已实现 | 灾前、灾后均支持多景文件 |
| GeoTIFF真实计算 | 已实现 | 支持 `.tif`、`.tiff` |
| 多景合成与像元对齐 | 已实现 | 自动重投影、重采样并取有效重叠区 |
| 灾前/灾后水体分别提取 | 已实现 | 两期分别计算 Otsu 阈值 |
| 新增淹水差集 | 已实现 | `灾后水体 AND NOT 灾前水体` |
| 面积统计 | 已实现 | 输出像元数、平方米和公顷 |
| GeoTIFF / GeoJSON / Shapefile | 已实现 | 成果可下载并在地图加载 |
| GF-3 RPB/RPC快速定位 | 实验性 | 无标准地理参考时尝试读取 RPB；生产使用建议配合 DEM |
| 耕地与行政区辅助分析 | 接口已预留 | 上传界面已提供，统计裁切逻辑仍需完善 |
| SNAP原始产品预处理 | 规划中 | SAFE 等原始产品暂需先转换为 GeoTIFF |
| QGIS专业自动制图 | 规划中 | 将使用 `.qpt` 布局模板和 PyQGIS |
| Word/PDF自动报告 | 规划中 | 将使用结构化统计、专题图和 DOCX 模板 |
| 大语言模型报告写作 | 规划中 | 仅负责文字表达，不参与面积计算 |

## 系统架构

```mermaid
flowchart LR
    A["多景 SAR 与辅助数据"] --> B["数据接入与传感器识别"]
    B --> C["Python SAR 算法服务"]
    C --> D["GeoTIFF / GeoJSON / Shapefile"]
    D --> E["OpenLayers 在线预览"]
    D --> F["QGIS 专业制图（规划）"]
    C --> G["可信统计 JSON（规划）"]
    F --> H["报告编排服务（规划）"]
    G --> H
    G --> I["大语言模型（可选，规划）"]
    I --> H
    H --> J["DOCX / PDF / 简报"]
```

### 技术组成

- 前端：React、TypeScript、Vinext/Vite；
- 在线地图：OpenLayers；
- 算法服务：Python标准库 HTTP 服务；
- 遥感/GIS：NumPy、Rasterio、GDAL、PyProj；
- 原始产品预处理：ESA SNAP（可选，待完整接入）；
- 专业制图：QGIS/PyQGIS（规划）；
- 报告生成：docxtpl、python-docx、PDF转换（规划）；
- 智能写作：可替换的大语言模型接口（规划）。

## 当前算法流程

1. 读取多景灾前和灾后 SAR 数据；
2. 以首景灾前影像的坐标系和分辨率作为参考；
3. 对不同坐标系、范围和像元网格的数据进行重投影与重采样；
4. 计算灾前、灾后数据的有效空间重叠区；
5. 对两期多景影像分别进行均值合成；
6. 判断数据是否需要转换到 dB 表达；
7. 对灾前、灾后影像分别计算 Otsu 水体阈值；
8. 分别生成灾前水体和灾后水体掩膜；
9. 计算新增淹水：`flood = post_water & ~pre_water`；
10. 使用栅格筛选移除小型孤立像元斑块；
11. 计算淹水面积并输出栅格和矢量成果。

当前算法属于可运行的基础基线。不同传感器、极化方式、入射角、轨道方向和地表类型可能产生明显的辐射差异，后续需要增加传感器专用定标、归一化、质量控制和精度评估。

## 输入数据

### 必需数据

- 灾前 SAR：通常为多景 Sentinel-1 GeoTIFF；
- 灾后 SAR：通常为多景 GF-3 或陆探一号 GeoTIFF。

两组影像必须存在有效空间重叠。影像尺寸、范围、分辨率和坐标系可以不同，系统会自动对齐，但每景数据必须具备可解释的空间参考。

### 支持情况

- `.tif` / `.tiff`：主要计算格式；
- GF-3产品 ZIP：后端可尝试解压主 TIFF，并在缺少标准地理参考时关联 RPC/RPB；
- Sentinel SAFE：当前不直接计算，建议先使用 SNAP完成轨道校正、定标、斑点滤波和地形校正，再导出 GeoTIFF；
- 耕地范围、行政区边界：前端已提供可选入口，当前核心算法在未上传辅助数据时仍可输出完整新增淹水范围。

### GF-3数据注意事项

GF-3 L1A 原始 TIFF 可能只有工程坐标或无标准 CRS。推荐上传未经改名、结构完整的产品 ZIP，使 TIFF、XML、RPB等侧车文件保持对应关系。没有 DEM 时的 RPC 零高程定位仅适合快速预览，不应直接作为正式面积成果。

## 输出成果

每个任务可生成：

```text
pre_water.tif              灾前稳定水体
post_water.tif             灾后水体
flood_mask.tif             新增淹水栅格
flood_result.geojson       Web地图预览图层
flood_result.shp/.dbf/...  Shapefile组成文件
flood_result_shp.zip       Shapefile下载包
<job_id>.json              任务状态、指标和警告
```

主要统计指标包括：淹水像元数、平方米、公顷、输出坐标系、分析网格大小、灾前/灾后水体阈值及矢量斑块数量。

## 环境要求

### 前端

- Node.js `>= 22.13.0`；
- npm（也保留 pnpm 锁文件）。

### Python算法服务

- Python 3；
- NumPy；
- Rasterio；
- GDAL（Python模块为 `osgeo`）；
- PyProj；
- Affine（通常随 Rasterio 安装）。

可选软件：

- ESA SNAP：原始 SAR 产品预处理；
- QGIS 3.44 LTR：专业专题图模板与 PyQGIS自动制图。

## 安装与运行

### 1. 克隆项目

```powershell
git clone https://github.com/zhx010203/agro-emergency-agent.git
cd agro-emergency-agent
```

### 2. 安装前端依赖

```powershell
npm install
```

`node_modules` 由该命令在本机生成，不需要也不应提交到 Git。

### 3. 准备Python环境

示例：

```powershell
python -m pip install numpy rasterio pyproj affine
```

GDAL在Windows上的安装方式取决于Python发行版。建议使用包含 GDAL/Rasterio 的 Conda 环境，或使用项目现有的 D 盘遥感运行环境。

### 4. 启动系统

Windows可双击：

```text
Start-MVP.cmd
```

也可以分别启动：

```powershell
python backend/algorithm_service.py
npm run dev
```

默认地址：

- Web界面：`http://localhost:3000`；
- 算法健康检查：`http://127.0.0.1:8765/health`；
- 算法服务端口：`8765`。

## 配置

不要将真实密钥写入代码或提交到Git。可参考 `.env.example` 配置本机路径：

```powershell
$env:AGRO_PYTHON = "D:\AgroEmergency\runtime\python.exe"
$env:AGRO_DATA_ROOT = "D:\AgroEmergency\runtime-data"
$env:AGRO_OUTPUTS = "D:\AgroEmergency\outputs"
$env:SNAP_GPT = "D:\AgroEmergency\SNAP\bin\gpt.exe"
$env:AGRO_DEM = "D:\AgroEmergency\data\dem.tif"
```

| 变量 | 用途 |
|---|---|
| `AGRO_PYTHON` | Windows启动脚本使用的Python解释器 |
| `AGRO_DATA_ROOT` | 任务、上传文件和默认成果的根目录 |
| `AGRO_JOBS` | 单独指定任务JSON目录 |
| `AGRO_UPLOADS` | 单独指定上传缓存目录 |
| `AGRO_OUTPUTS` | 单独指定成果输出目录 |
| `SNAP_GPT` | SNAP Graph Processing Tool路径 |
| `AGRO_DEM` | GF-3 RPC地形校正使用的DEM |

默认运行数据位于 `backend/runtime-data/`。真实影像、任务缓存和计算成果均已通过 `.gitignore` 排除。

## API

### 健康检查

```http
GET /health
```

返回算法依赖和能力状态。

### 创建任务

```http
POST /api/jobs
Content-Type: multipart/form-data
```

表单字段：

- `pre`：一景或多景灾前影像；
- `post`：一景或多景灾后影像；
- `field`：可选耕地范围；
- `boundary`：可选行政区边界。

### 查询任务

```http
GET /api/jobs/{job_id}
```

### 下载成果

```http
GET /api/jobs/{job_id}/{filename}
```

## 专业制图与自动报告规划

计划采用“确定性算法负责数据，大语言模型负责表达”的双引擎架构：

1. 算法服务生成可信的 `report_data.json`；
2. PyQGIS加载固定 `.qpt` 模板，更新地图范围、标题、图例、比例尺、指北针和统计文字；
3. 导出300 DPI PNG和矢量PDF专题图；
4. 规则模板生成基础报告文字；
5. 可选大语言模型根据结构化统计数据生成摘要、分析、结论和建议；
6. 数字校验器检查正文、表格和图表的一致性；
7. docxtpl/python-docx填充 Word 模板，并导出 DOCX/PDF。

大语言模型不得计算或修改面积、比例和空间统计，也不应接收原始SAR影像。未配置模型时，系统应自动退回固定模板报告。

## 测试

```powershell
npm run build
npm test
python backend/test_api.py
```

测试前确认算法服务使用的是包含 Rasterio、GDAL和PyProj的Python环境。

## 目录结构

```text
agro-emergency-agent/
├─ app/                         Web界面、上传、进度和地图
├─ backend/
│  ├─ algorithm_service.py     SAR算法与HTTP服务
│  └─ test_api.py              API测试
├─ public/                      前端静态资源
├─ tests/                       前端测试
├─ worker/                      Web运行入口
├─ Start-MVP.cmd               Windows本地启动
├─ Push-to-GitHub.cmd          当前维护者的一键推送工具
├─ .env.example                本地配置示例
└─ README.md
```

后续报告模块建议使用：

```text
backend/report/
├─ data_builder.py
├─ validation.py
├─ qgis_renderer.py
├─ chart_generator.py
├─ llm_client.py
└─ document_builder.py

templates/
├─ flood_map_layout.qpt
├─ flood_report.docx
└─ styles/*.qml
```

## 数据安全

本仓库为公开仓库，请勿提交：

- 原始SAR影像和未公开灾情成果；
- 行政区、耕地或DEM等受限数据；
- API密钥、访问令牌、账号和密码；
- `.env`、任务缓存、运行日志和输出目录；
- 包含个人或单位敏感信息的报告。

提交前请检查：

```powershell
git status
```

## 协作开发

请阅读 [CONTRIBUTING.md](CONTRIBUTING.md)。推荐流程：

```powershell
git checkout main
git pull
git checkout -b feature/功能名称

# 完成修改后
git add .
git commit -m "说明本次修改"
git push -u origin feature/功能名称
```

随后在GitHub发起 Pull Request，经代码审查和测试后合并到 `main`。

## 路线图

- [x] 多景灾前/灾后 SAR 数据接入；
- [x] 影像自动对齐与有效重叠区计算；
- [x] 灾前/灾后水体分别提取；
- [x] 新增淹水栅格和矢量成果；
- [x] OpenLayers在线预览与下载；
- [ ] 耕地掩膜和分行政区统计；
- [ ] 传感器专用定标与质量控制；
- [ ] SNAP批处理图接入；
- [ ] QGIS专业制图模板；
- [ ] 标准化 `report_data.json`；
- [ ] Word/PDF自动报告；
- [ ] 可替换的大语言模型接口；
- [ ] 数字一致性与精度校验；
- [ ] 任务队列、权限、审计和正式部署。

## 许可证

当前仓库尚未声明开源许可证。在添加许可证前，公开可见不代表自动授权复制、修改或商用。团队应根据项目归属和数据合规要求补充合适的 `LICENSE`。
