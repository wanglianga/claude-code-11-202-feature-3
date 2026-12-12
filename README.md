# 场馆公众疏散图 · 公布工具与公众看图页

用随题的 **React 19 + TypeScript + Vite 6** 实现的展览馆三层疏散图发布系统，对应题目场景：

- 展览馆开门前临时封闭二楼一段楼梯；值班员在**值班发布端**确认封闭并签发通告/批次；
- 入口公众屏不重启，观众在**公众看图页**点击「检查最新指引」即可取得当前通告（不刷新整页）；
- 通告到达后 250 ms 内撤去二楼旧路线/箭头/旧东口，改为通告中获准公开的**临时指引**并标注「图纸正在更新」；
- 新二楼改图（主线、出口、本图图例全部符合本批通告）资料到齐后 350 ms 内自动恢复完整图面，无需再次点击；
- 迟到的旧二楼资料（被代理暂缓的旧响应）按批次代次守卫丢弃，不能覆盖临时指引或已恢复的新图；
- 观众可任选两层并排查阅（默认一楼，可并看二/三楼；支持 `?floor=2&side=3` 深链）；
- 一层更正/换版不触发其他楼层大图重传：楼层资源按版本化稳定 URL 组织，会话内内存缓存 + 在途去重，换版只拉二楼新增件。

成品是**纯静态站点**（`dist/`），可直接发布到任意静态托管；另附仅用 Python 标准库的 `server.py`（静态托管 + 模拟发布 API + 鉴权交接台账）与 Docker/Compose 一键启动。

> 题目复现附件解包在任务环境 `/task-input/fixture.zip`；本工程已把其中 `materials/`（制图交接资料与四个 SVG 底图、两份批次约定）复制到仓库 `materials/`，交班人可仅凭随包源码重建两个发布批次。

---

## 1. 快速开始

### 1.1 本地开发（需要 Node 22 / npm 10；数据构建用 Python 3.10+ 标准库）

```bash
npm install            # 已配置 npmmirror 源也可直接用默认源
npm run dev            # http://127.0.0.1:5173/  公众看图页
                       # http://127.0.0.1:5173/publisher.html  值班发布端
```

### 1.2 构建静态发布件

```bash
npm run build          # 生成 public/data（默认 current=open）并 vite build 到 dist/
npm run preview        # 本地预览 dist（http://127.0.0.1:4173）
```

`npm run build` 会先执行 `python3 scripts/build_data.py`，从 `materials/` 生成**仅含审定公开内容**的 `dist/data/`（Vite 把 `public/` 拷入 `dist/`），随后构建两个 HTML 入口。

### 1.3 一键启动（含值班发布 API，推荐验收/演示）

```bash
npm run server         # 等价于 python3 server.py，默认 http://127.0.0.1:8080
```

- 公众看图页：<http://127.0.0.1:8080/>
- 值班发布端：<http://127.0.0.1:8080/publisher.html>

### 1.4 Docker / Compose（交付要求的一键启动）

```bash
docker compose up --build        # 构建并启动，宿主机 http://localhost:8080
# 或
docker build -t venue-evacuation . && docker run --rm -p 8080:8080 venue-evacuation-publication:1.0.0
```

镜像为两阶段构建：`node:22-bookworm-slim` 内装 `python3` 跑数据生成与 Vite 构建；运行阶段用 `python:3.12-slim` 运行 `server.py`（仅标准库）。Compose 带健康检查。容器内通过发布端「确认二楼封闭 · 签发封闭批次」会改写容器内 `dist/data/current.json`；重启容器回到构建默认的 open 批次。

---

## 2. 测试账号

值班发布端为**模拟站点**登录（无真实场馆账号/外部接口）：

| 账号 | 口令 | 说明 |
| --- | --- | --- |
| `duty` | `Duty@2026` | 值班员；`server.py`/Docker 模式走 `POST /api/login` 换取模拟令牌，`/api/publish` 与 `/api/handover` 需 `Authorization: Bearer venue-duty-sim-token-2026`；纯静态托管下为同口令的本地演示登录 |

公众看图页**无需登录**。

---

## 3. 两个发布批次与数据契约

### 3.1 目录（构建产物 `dist/data/`）

```
data/
  current.json                    # 当前生效指针（构建默认 open；发布端/代理可切换）
  open/
    pointer.json                  # 原批次指针 seq=1
    floors/1.open.json            # 一楼完整自包含图纸（路线/出口/公开地点/标记/本图图例/问路步骤）
    floors/2.open.json            # 二楼原批次
    floors/3.open.json            # 三楼
  closed/
    pointer.json                  # 封闭批次指针 seq=2（F1/F3 仍指向 open/ 同一文件，F2 替换为 closed）
    notice.json                   # 封闭通告（标题 + 普通/无阶临时指引原文，来自 release-closed.json）
    floors/2.closed.json          # 二楼修订完整图（detour 普通路线 + 改走东口@568,110 + backup 无阶路线）
```

指针示例（`current.json`）：

```json
{
  "schema": "venue-release/2", "seq": 2, "batch": "closed",
  "issuedAt": "2026-12-12T09:06:00+08:00",
  "notice": "closed/notice.json",
  "floors": {
    "1": { "rev": "open",  "map": "open/floors/1.open.json" },
    "2": { "rev": "closed","map": "closed/floors/2.closed.json" },
    "3": { "rev": "open",  "map": "open/floors/3.open.json" }
  }
}
```

图纸 JSON 为自包含契约（`schema: venue-map/1`）：`routes`（`walk` 普通通道 / `step-free` 无阶通道，均实画并在末端生成指向当批出口的箭头）、`exits`（出口坐标/名称/颜色/引用图例）、`rooms`（仅 `visible=true` 的公开地点元组 `[key,name,x,y]`，已剥离 `internal` 工作字段）、`marks`（104 个公开标记 `[x,y,legendKey]`）、`legend`（**本图内**图例定义：出口圆形图例 + 该层标记引用的共用线稿编号；两个楼层的同名编号各自只在本图命名空间解释）、`guide`（公布的路线步骤）。

### 3.2 发布治理（零泄露）

`scripts/release_lib.py` 按随题 SVG 的审定标记过滤：

- 仅采纳 `data-approval="public"` 的路线；封闭二楼 SVG 中被改判为 staff 的旧 `main` 路线、`staff-passage` 馆内路线一律剔除；
- `<use>` 出口/标记本身须为 public，且其 `href` 指向的图例定义也必须是 public —— 因此「公开 use 却引用 staff-mark」的 `馆内测绘参考` 标记与 `馆内交班门` 一并剔除；
- 交接单中 `visible=false` 的 8 个「馆内交接点」房间（含封闭批次中改判的 2-5）不进入公开件，所有房间的 `internal`（`馆内值班-*`）字段不落盘；
- 构建后 `scripts/build_data.py` 对 `public/data` 做敏感词自检；`verify/run-acceptance.cjs` 再对整个 `dist/`、全部数据响应体与最终 DOM 做词表扫描。

完整审定/驳回台账生成在仓库 `reports/build-audit.json`（**不在**发布目录）；运行 `server.py` 后，值班端登录还可经鉴权的 `GET /api/handover` 查看逐图纳入/驳回明细（该接口读仓库 `materials/`，匿名返回 401）。

### 3.3 运行时状态机（`src/app/releaseStore.ts`）

`检查最新指引` → 拉 `current.json`（`cache:no-store`）→ 若指针带 `notice`：先取通告，同一轮提交把通告楼层切到 `temporary`（旧 SVG 卸载），并立即并行加载该楼层新全图；新图经**版次/楼层/必填通道/全部图例引用**校验后原子切换为 `map(closed)`。每个楼层有请求代次令牌 + 指针 URL 双重守卫与同 URL 在途去重：被代理暂缓的旧 `2.open.json` 晚到后判为 `stale-token`/`pointer-superseded` 丢弃；面板卸载重挂不会重复发起被延迟的请求。所有数据经会话内 `planCache` 复用，已看楼层换版不重新下载。

---

## 4. 重建两个发布批次（交班流程）

```bash
npm run build-batches
# 生成 release-open/   （完整站点，data/current.json 指向 open，原批次）
# 生成 release-closed/ （完整站点，data/current.json 指向 closed，封闭批次）
```

也可手动分别构建：

```bash
npm run build:open-dir      # = npm run build 后复制 dist -> release-open
npm run build:closed-dir   # = MAPS_RELEASE=closed npm run build 后复制 dist -> release-closed
```

按题目复现说明，可用两个目录 + 任意静态服务器/浏览器测试代理，在**同一地址**先提供 `release-open/`、再切换到 `release-closed/` 来复现发布；本工程的验收代理 `verify/test-proxy.cjs` 直接在同一 `dist` 上虚拟切换 `current.json` 并注入延迟/挂起，等价且更精确。

---

## 5. 验证方式与实测结果

### 5.1 自动化三时序验收（Chromium 1000×740）

```bash
npm run verify
```

脚本会自动启动 `verify/test-proxy.cjs`（127.0.0.1:8099，支持批次切换、按 URL 延迟、挂起/放行、字节与请求记录），用 Playwright Chromium 跑三个空白会话场景，产出：

- `verify/acceptance-results.json`（全部断言与原始计时/网络记录）
- `verify/report.md`（人读记录，含每场景等待资料、公共图例重复获取、出画时点）
- `verify/shots/*.png`（各关键帧截图）

> 本机已预装全局 Playwright 与 Chromium（`~/.cache/ms-playwright/chromium-1255`），脚本会优先用项目内 `playwright`，找不到时回退 `/opt/node-22/lib/node_modules/playwright`。在其他机器上可 `npm i -D playwright && npx playwright install chromium`。

另含发布端/API/问路单验收：

```bash
npm run verify:publisher   # 自启 server.py:8090，19 项断言（登录/鉴权边界/签发/公众页联动/观察窗/五份问路单）
npm run verify:mono        # 二楼黑白图三链：几何/泄露审计 + Chromium 下载/断网/打印 + 150dpi 纸面核对
```

`verify:mono` 的纸面像素分析依赖 Pillow 与 PyMuPDF（仅测试期、非交付运行依赖），首次使用先建虚拟环境：

```bash
/opt/python-3.12/bin/python3 -m venv .venv
.venv/bin/pip install -i https://pypi.tuna.tsinghua.edu.cn/simple pillow pymupdf
```

### 5.2 本次实际执行结果（2026-12-12，容器内普通本地连接，连续多轮稳定）

**`npm run verify`：29/29 断言通过，三场景全部 ✅**（2026-12-12 连续三轮稳定）。S3 给封闭新图注入 800ms 代理延迟，使临时指引相位在旧图挂起期间有确定可见帧，避免零延迟下临时帧仅存数毫秒被立即替换的时序竞态（应用内 250/350ms 计时口径不变）。关键实测：

| 核对项 | 上限 | 实测 | 结论 |
| --- | --- | --- | --- |
| S1 空白会话 一楼→并看二楼，实收 current+F1+F2 数据 | 18 KiB（18432 B） | **13655 B**（268+6689+6698） | ✅ 余量 4777 B |
| S2 二楼紧急新增 notice+2.closed 文件 | 12 KiB（12288 B） | **6988 B**（225+6763，按文件实际字节） | ✅ 余量 5300 B |
| 通告到达→临时指引出画（应用内 performance 计时） | 250 ms | **1.2 ms**（S2/S3 均 ~1–5 ms 量级） | ✅ |
| 最后新资料到达→新版全图可查阅 | 350 ms | **1.9 ms**（S2）/ **8.5 ms**（S3） | ✅ |
| 换版后一楼/三楼已看几何/图例重复下载 | 0 | `refetch13=[]`；`2.closed` 仅请求 1 次 | ✅ |
| S3 迟到旧 `2.open` 放行后覆盖新图 | 不得覆盖 | 仍为 `closed`，旧响应记 `stale-response-discarded` | ✅ |
| dist / 两批次目录 / 运行时数据 / 最终 DOM 敏感内容 | 0 | 词表扫描全部 clean | ✅ |
| 页面 JS 错误 | 0 | 三场景均无 | ✅ |

**`npm run verify:publisher`：19/19 通过**，含五份标准问路单（`2-1 普通`、`2-8 无阶`、`1-1 普通`、`2-36 无阶`、`3-71 无阶`）按 README 规则拼出的接入侧（y<120 展厅侧 / 120≤y<215 服务台侧 / y≥215 休息区侧）与对应楼层公布步骤全部正确；观察窗 0–6 裁切（窗 1=`70,45,290,140`）正确。

### 5.3 手动复现题目三时序

1. **时序 A**：`npm run server`（或 `npm run preview`），空白 Chromium 1000×740 打开 `http://127.0.0.1:8080/`，确认默认一楼完整图；在「并排楼层」选「2 层 · 二楼」，确认二楼原批次图（main/backup、东口@568,62）。DevTools Network 中 `current.json + 1.open.json + 2.open.json` 合计 13655 B。
2. **时序 B**：另开空白会话，先选并排「3 层」看完一楼+三楼，再改并看「2 层」；在发布端（另一标签 `/publisher.html`，`duty/Duty@2026`）点「确认二楼封闭 · 签发封闭批次」（server 模式即写指针），或用 `verify/test-proxy.cjs` 的 `/__ctrl/delay`（匹配 `closed/floors/2.closed.json`，2000 ms）+ `/__ctrl/switch {mode:'closed'}` 模拟通告先到、新图迟到 2 秒；回到公众页点「检查最新指引」：250 ms 内二楼变为临时指引+「图纸正在更新」，旧 main/箭头/旧东口消失；等待期间切换并看一楼/三楼，图面与缓存不变；约 2 秒后二楼自动出 `closed` 新图（detour→改走东口）。
3. **时序 C**：用代理 `/__ctrl/hold`（匹配 `open/floors/2.open.json`）挂起旧二楼，打开 `/?floor=2` 看到加载态；切 closed 后点检查，先收通告显临时指引、新图正常出画；再 `POST /__ctrl/release` 放行旧响应，确认二楼仍是 closed 新图（旧资料被丢弃）。

更完整的逐帧记录见 [`docs/验收记录.md`](docs/验收记录.md) 与自动生成的 [`verify/report.md`](verify/report.md)（含截图）。

---

## 6. 代码结构

```
index.html / publisher.html      两个 Vite 入口（公众页 / 发布端）
src/
  viewer.tsx                     公众看图页（楼层选择、检查最新指引、布局）
  publisher.tsx                  值班发布端（登录、批次签发、生效表、交接台账、重建说明）
  styles.css                     两入口共用样式
  types.ts                       数据契约与控制器接口
  app/releaseStore.ts            发布指针/缓存/状态机/时限里程碑（useSyncExternalStore）
  app/views.ts                   640×300 坐标、观察窗 0-6、接入侧判定
  app/instrument.ts              事件环与 performance 计时
  components/MapFigure.tsx       SVG 实画（路线/箭头/出口/标记/地点，保留 data-* 验收钩子）
  components/MapPanel.tsx        楼层面板（loading/temporary/map 三相位、观察窗、图例）
  components/MonoPrintSection.tsx 二楼黑白补印图入口（预览/下载 SVG/两尺寸打印包装页）
  components/TemporaryGuide.tsx  通告临时指引
  components/Wayfinder.tsx      问路指引 + 五份标准问路单
scripts/release_lib.py           审定过滤/数据组装/交接台账（构建与 server 共用）
scripts/build_data.py            生成 public/data + 泄露自检 + 字节核算
scripts/build_mono_sheet.py      生成单份可断网二楼黑白 SVG（public/print/floor-2-mono.svg）
public/print/print.html          166.4×78 / 115.2×54 mm 两命名页面打印包装页
verify/run-mono-print.cjs        1000×740 下载 + 断网打开 + 两尺寸 PDF（13 项断言）
verify/analyze-paper.py          PDF 150dpi 灰度纸面像素核对（80 项断言，.venv 依赖）
verify/check-mono-geometry.cjs   黑白 SVG 几何 ≤5 单位与零泄露静态审计（16 项断言）
scripts/build-batches.sh         重建 release-open / release-closed
server.py                        静态服务 + /api/login|state|publish|handover（标准库）
verify/test-proxy.cjs            时序/延迟/挂起/字节代理
verify/run-acceptance.cjs       三场景 Chromium 验收与报告
verify/run-publisher-flow.cjs   发布端/API/问路单验收
materials/                       随题交接原件（plans.json、release-*.json、4 个 SVG）
Dockerfile / docker-compose.yml / .dockerignore
```

## 7. 运行时与边界说明

- 仅使用题目指定的 React/TypeScript/Vite 栈与 Python 标准库构建脚本；不依赖外部地图/字体/接口，所有媒体与数据均为本地合成样本。
- 公众页与发布端均为静态构建；`server.py` 的发布 API 是「模拟站点」的一部分，用于让值班员动作在本机/容器内真实改写当前指针并供验收联动；静态托管（如对象存储 + CDN）下，发布动作由 `npm run build-batches` 产出的批次目录/部署流程完成，发布端会明确给出降级指引。
- 本任务交付的是带业务操作页面的前端/全栈工程，按约束不要求 OpenAPI/Swagger；`server.py` 的四个 JSON 接口已在上方与代码中说明。

---

## 8. 二楼黑白补印图（202-3，可断网 SVG · 两种纸面）

临时围挡改线后，值班员需要一张整层黑白张贴图与一张较小的前台递阅图。本功能在**公众看图页内**提供「二楼黑白补印图」入口（`src/components/MonoPrintSection.tsx`），交付**单份、可断网打开、自带打印所需内容**的 SVG。

### 8.1 数据来源与制图约定

构建时 `scripts/build_mono_sheet.py`（已挂入 `npm run build`，Docker 构建同样执行）只读取经审定的公开资料：

- `materials/floor-2-closed.svg`：复用 `release_lib.parse_svg_public`，仅取 `data-approval="public"` 的 `detour`（普通）/`backup`（无阶）两条中心线，`main`、`staff-passage` 等停用/馆内路线在解析阶段即被剔除；
- `materials/plans.json`：`visible=true` 的 63 个公开地点与 104 个公开标记线稿（剥离 `internal`、剔除 8 个馆内交接点）；
- `materials/mono-print-sheets.json`：随题黑白制图截面（共用段 138,164→300,164、上跨范围 438,124,24,24、纸面核对位置、两种纸面毫米尺寸）。

黑白画法（**图例与图中画法逐项一致**）：

| 图意 | 画法 |
| --- | --- |
| 普通路线 | 黑色实线 |
| 无阶路线 | 黑色虚线（dash 9/6） |
| 共用段 | 实线与虚线在原中心线两侧平行（偏移 ±3.5，笔画外沿恰好落在中心线 ±5.0 图纸单位内） |
| 上跨·不可转线 | 白底黑框**桥面板**：无阶虚线自板面跨越，普通实线在板边明确中断（不是路口），旁注「不可转线」 |
| 出口 / 终点箭头 | 黑色实心圆（位置同公开图）+ 两路线各一个实心箭头指向本路线获准出口 |
| 楼层识别 | 图内标题「二楼黑白疏散图 · 2F」 |

路线在**共用段之前、共用段、分岔之后**三段连续可追读；分岔后普通实线沿 y=164 到「改走东口」，无阶虚线沿 y=136 下行到「东侧无阶出口」。

### 8.2 交付物与两种纸面

- `public/print/floor-2-mono.svg`：**单份 12858 B（≤18 KiB）**，无脚本、无外链图片/字体/href，仅有一个 SVG 命名空间 URI（不产生网络请求），断网 `file://` 可直接打开与打印；
- `public/print/print.html`：打印包装页，含两个命名 `@page`——`166.4mm × 78mm`（整层张贴）与 `115.2mm × 54mm`（前台递阅），页边距 0，同一 SVG 等比适配；浏览器「打印为 PDF」一次输出两页。

### 8.3 实测验证（2026-12-12，容器内，Playwright Chromium 1000×740）

一条命令复跑三条链：`npm run verify:mono`（纸面分析依赖装在项目 `.venv` 的 Pillow/PyMuPDF，非交付运行依赖）。

**① 几何与零泄露静态审计 `verify/check-mono-geometry.cjs`：17/17 通过**

- 单份 SVG 12858 B ≤ 18432 B；`dist` 内文件与源文件逐字节一致；
- 对全部路线笔迹（按 M/L/H/V 路径解析后逐段采样）求到两条公开中心线的距离，**最大偏差 5.00 单位 ≤ 5**；
- 三个出口圆点 (30,90)/(568,110)/(568,252) 与公开图同位置；零馆内标注/未批准图例/停用路线/脚本。

**② Chromium 下载与断网打开 `verify/run-mono-print.cjs`：13/13 通过**

- 1000×740 打开公众站点，从黑白入口下载的字节与 `dist/print/floor-2-mono.svg` 完全一致，响应 `Content-Type: image/svg+xml`；
- 另开**断网** Chromium（http/https 全部 abort）以 `file://` 独立打开同一份文件：零外部请求、零页面错误、SVG 正常渲染；
- 断网上下文按 166.4×78mm、115.2×54mm 各打印一份 PDF，包装页再输出两页 PDF（产物在 `verify/mono-pdf/`，已 gitignore）。

**③ 150 dpi 黑白纸面核对 `verify/analyze-paper.py`：80/80 通过（4 张纸面 × 20 项）**

PDF 以 150 dpi 灰度渲染并二值化，按随题截面位置做带域像素统计。图框实测：

| 纸面 | 目标尺寸 | 实测（mm） | 偏差 | 150 dpi 像素 |
| --- | --- | --- | --- | --- |
| 整层（直接打印） | 166.4×78 | 166.54×78.32 | 0.14 / 0.32 | 984×463 |
| 递阅（直接打印） | 115.2×54 | 115.40×54.36 | 0.20 / 0.36 | 682×321 |
| 包装页·整层 | 166.4×78 | 166.54×77.98 | 0.14 / 0.02 | 984×461 |
| 包装页·递阅 | 115.2×54 | 115.40×54.02 | 0.20 / 0.02 | 682×319 |

宽高偏差均 ≤ 0.5mm。核对结论（含最小递阅图）：

- **共用段 (180,164)/(260,164)**：上实线带、下虚线带黑占比显著高于中心白缝带，两线都可走、不会看成一条；该处 (255,162) 的公开标记 31 会在白缝留下细笔迹，属正常底图元素，粗路线仍明显可分；
- **分岔后**：普通实线沿 y=164、无阶虚线沿 y=136 各自连续，分别抵达对应出口与终点箭头；
- **上跨处**：两侧虚线连续，普通竖线在桥面上方 (450,116)、下方 (450,155) 各有继续，桥面内部竖线带黑占比 **0.00**（彻底中断，无转向连接），「不可转线」标注有字迹；
- 两个终点箭头、三个出口、楼层标题与六项图例在两种纸面均有可辨字迹（留档裁剪见 `verify/mono-paper/`，已 gitignore；机读结果 `verify/mono-paper-results.json`）。

> 预览可辨性与缩小后混淆记录：图例、桥面板、共用段平行双线在 1000×740 预览中清晰；缩小到 115.2×54mm（682×319px）后，桥面板的实线中断与「不可转线」仍可辨，未与另一条路线混淆；共用段两粗线间始终保留白缝，不会并成单线。

