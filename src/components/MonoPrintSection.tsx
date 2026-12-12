/**
 * 二楼黑白补印图入口（公众站点内）。
 *
 * 交付单份可断网打开的 SVG（public/print/floor-2-mono.svg，构建时由
 * scripts/build_mono_sheet.py 从审定公开资料生成）：
 * - 普通路线黑色实线、无阶路线黑色虚线、共用段实线/虚线平行；
 * - 上跨步道以桥面板表达，实线在板边中断，明确不可转线；
 * - 两路线各有终点箭头指向获准出口；图例与图中画法一致。
 * 同一 SVG 适配两种纸面：166.4×78 mm 整层图、115.2×54 mm 前台递阅图。
 */
const SVG_HREF = `${import.meta.env.BASE_URL}print/floor-2-mono.svg`;
const PRINT_HREF = `${import.meta.env.BASE_URL}print/print.html`;

export function MonoPrintSection() {
  return (
    <section className="mono-section" aria-labelledby="mono-title" data-mono-entry="floor-2">
      <header className="mono-head">
        <h2 id="mono-title">二楼黑白补印图（可断网 SVG · 两种纸面）</h2>
        <p className="mono-sub">
          临时围挡改线后的二楼整层黑白图，单文件自带全部图面与图例，下载后断网也能打开/打印：
          普通路线为黑色实线，无阶路线为黑色虚线，共用段以实线与虚线平行绘制；
          上跨步道处桥面板表示立体跨越、<strong>不可转线</strong>。
        </p>
      </header>

      <div className="mono-card">
        <figure className="mono-preview">
          <img
            id="mono-preview"
            src={SVG_HREF}
            alt="二楼黑白疏散路线图：普通路线实线、无阶路线虚线、共用段平行双线、上跨处不可转线"
            width={640}
            height={300}
          />
          <figcaption>
            二楼（2F）封闭改线版 · 图纸坐标 640×300 · 出口与公开标记同当前生效公开图
          </figcaption>
        </figure>

        <dl className="mono-meta">
          <dt>整层张贴图框</dt>
          <dd>166.4 × 78 毫米</dd>
          <dt>前台递阅图框</dt>
          <dd>115.2 × 54 毫米（同一 SVG 等比缩放）</dd>
          <dt>文件大小</dt>
          <dd>单份 SVG ≤ 18 KiB，无外部字体/图片/脚本依赖</dd>
        </dl>

        <div className="mono-actions">
          <a
            id="mono-download"
            className="btn btn-primary"
            href={SVG_HREF}
            download="floor-2-mono.svg"
            type="image/svg+xml"
          >
            下载二楼黑白图 SVG
          </a>
          <a
            id="mono-print"
            className="btn btn-ghost"
            href={PRINT_HREF}
            target="_blank"
            rel="noreferrer"
          >
            打开两尺寸打印包装页
          </a>
        </div>
        <p className="mono-hint">
          打印包装页内含两个命名页面（166.4×78 mm、115.2×54 mm，页边距 0），浏览器打印为 PDF 即得两种图框；
          也可将下载的 SVG 直接插入文档按上述尺寸等比缩放。
        </p>
      </div>
    </section>
  );
}
