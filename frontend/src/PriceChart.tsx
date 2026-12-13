import { useEffect, useMemo, useRef, useState } from "react";
import type { PointerEvent } from "react";

export type PricePoint = { supplier: string; observed_at: string; net_price: string; currency: string };

// Farbe folgt dem Lieferanten, nicht seinem Rang: feste Reihenfolge, nie zyklisch.
const SERIES = ["var(--series-1)", "var(--series-2)", "var(--series-3)"];
const KNOWN_SUPPLIERS = ["Sauerländer Solarmarkt", "mg-solar-shop", "DINI ENERGY"];
const HEIGHT = 260;
const MARGIN = { top: 16, right: 16, bottom: 32, left: 64 };

const day = new Intl.DateTimeFormat("de-DE", { day: "2-digit", month: "2-digit", timeZone: "Europe/Berlin" });
const stamp = new Intl.DateTimeFormat("de-DE", { dateStyle: "medium", timeStyle: "short", timeZone: "Europe/Berlin" });

function colorFor(supplier: string) {
  const index = KNOWN_SUPPLIERS.indexOf(supplier);
  return index >= 0 ? SERIES[index] : "var(--series-other)";
}

function niceTicks(min: number, max: number, count = 4) {
  const span = max - min || Math.abs(max) || 1;
  const raw = span / count;
  const magnitude = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map(f => f * magnitude).find(s => s >= raw)!;
  const start = Math.floor(min / step) * step;
  const end = Math.ceil(max / step) * step;
  const ticks = [];
  for (let value = start; value <= end + step / 2; value += step) ticks.push(Number(value.toFixed(6)));
  return ticks;
}

export function PriceChart({ prices }: { prices: PricePoint[] }) {
  const frame = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(800);
  const [hoverTime, setHoverTime] = useState<number>();

  useEffect(() => {
    const element = frame.current;
    if (!element) return;
    const observer = new ResizeObserver(([entry]) => setWidth(Math.max(320, entry.contentRect.width)));
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  const series = useMemo(() => {
    const bySupplier = new Map<string, { time: number; value: number }[]>();
    for (const price of prices) {
      const points = bySupplier.get(price.supplier) ?? [];
      points.push({ time: new Date(price.observed_at).getTime(), value: Number(price.net_price) });
      bySupplier.set(price.supplier, points);
    }
    return [...bySupplier]
      .map(([supplier, points]) => ({ supplier, points: points.sort((a, b) => a.time - b.time) }))
      .sort((a, b) => colorFor(a.supplier).localeCompare(colorFor(b.supplier)));
  }, [prices]);

  const all = series.flatMap(line => line.points);
  if (!all.length) return null;
  const currency = prices[0]?.currency ?? "EUR";
  const money = new Intl.NumberFormat("de-DE", { style: "currency", currency });
  const times = all.map(point => point.time);
  const values = all.map(point => point.value);
  const [minTime, maxTime] = [Math.min(...times), Math.max(...times)];
  const ticks = niceTicks(Math.min(...values), Math.max(...values));
  const [low, high] = [ticks[0], ticks[ticks.length - 1]];
  const plotWidth = width - MARGIN.left - MARGIN.right;
  const plotHeight = HEIGHT - MARGIN.top - MARGIN.bottom;
  const x = (time: number) => MARGIN.left + (maxTime === minTime ? plotWidth / 2 : (time - minTime) / (maxTime - minTime) * plotWidth);
  const y = (value: number) => MARGIN.top + (high === low ? plotHeight / 2 : (high - value) / (high - low) * plotHeight);
  const dayTicks = [...new Set(times.map(time => day.format(time)))];
  const xTicks = dayTicks.length <= 6 ? dayTicks : dayTicks.filter((_, i) => i % Math.ceil(dayTicks.length / 6) === 0);
  const xTickTime = (label: string) => times.find(time => day.format(time) === label)!;

  function track(event: PointerEvent<SVGSVGElement>) {
    const box = event.currentTarget.getBoundingClientRect();
    const pointer = (event.clientX - box.left) / box.width * width;
    // Fadenkreuz rastet auf die nächstgelegene Erfassung ein.
    const nearest = times.reduce((best, time) => Math.abs(x(time) - pointer) < Math.abs(x(best) - pointer) ? time : best, times[0]);
    setHoverTime(nearest);
  }

  const hovered = hoverTime === undefined ? [] : series.map(line => ({
    supplier: line.supplier,
    point: line.points.reduce((best, point) => Math.abs(point.time - hoverTime) < Math.abs(best.time - hoverTime) ? point : best),
  }));
  const tooltipLeft = hoverTime === undefined ? 0 : x(hoverTime) / width * 100;

  return <figure className="chart" aria-label="Netto-Stückpreis je Lieferant im Zeitverlauf">
    {series.length > 1 && <ul className="legend">
      {series.map(line => <li key={line.supplier}>
        <svg width="16" height="8" aria-hidden="true"><line x1="0" x2="16" y1="4" y2="4" stroke={colorFor(line.supplier)} strokeWidth="2" strokeLinecap="round" /></svg>
        {line.supplier}
      </li>)}
    </ul>}
    <div className="chart-frame" ref={frame}>
      <svg viewBox={`0 0 ${width} ${HEIGHT}`} width="100%" height={HEIGHT} role="img"
        aria-label="Liniendiagramm; die Werte stehen auch in der Tabelle darunter"
        onPointerMove={track} onPointerLeave={() => setHoverTime(undefined)}>
        {ticks.map(tick => <g key={tick}>
          <line className="grid" x1={MARGIN.left} x2={width - MARGIN.right} y1={y(tick)} y2={y(tick)} />
          <text className="axis" x={MARGIN.left - 8} y={y(tick)} dy="0.32em" textAnchor="end">{money.format(tick)}</text>
        </g>)}
        {xTicks.map(label => <text key={label} className="axis" x={x(xTickTime(label))} y={HEIGHT - 8} textAnchor="middle">{label}</text>)}
        {series.map(line => <g key={line.supplier}>
          <polyline fill="none" stroke={colorFor(line.supplier)} strokeWidth="2" strokeLinejoin="round" strokeLinecap="round"
            points={line.points.map(point => `${x(point.time)},${y(point.value)}`).join(" ")} />
          {line.points.length <= 40 && line.points.map(point =>
            <circle key={point.time} cx={x(point.time)} cy={y(point.value)} r="4" fill={colorFor(line.supplier)} stroke="var(--surface-1)" strokeWidth="2" />)}
        </g>)}
        {hoverTime !== undefined && <line className="crosshair" x1={x(hoverTime)} x2={x(hoverTime)} y1={MARGIN.top} y2={HEIGHT - MARGIN.bottom} />}
        <rect x={MARGIN.left} y={MARGIN.top} width={plotWidth} height={plotHeight} fill="transparent" />
      </svg>
      {hoverTime !== undefined && <div className="tooltip" role="status"
        style={{ left: `${tooltipLeft}%`, transform: `translateX(${tooltipLeft > 60 ? "-105%" : "5%"})` }}>
        <strong>{stamp.format(hoverTime)}</strong>
        {hovered.map(({ supplier, point }) => <div key={supplier} className="tooltip-row">
          <svg width="12" height="8" aria-hidden="true"><line x1="0" x2="12" y1="4" y2="4" stroke={colorFor(supplier)} strokeWidth="2" strokeLinecap="round" /></svg>
          <span>{supplier}</span><span className="tooltip-value">{money.format(point.value)}</span>
        </div>)}
      </div>}
    </div>
  </figure>;
}
