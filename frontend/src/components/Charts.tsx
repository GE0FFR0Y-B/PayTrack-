import { useI18n } from "../lib/i18n";
import { fmtAmount } from "../lib/format";

export type Point = { label: string; value: number; muted?: boolean };

/** Histogramme SVG accessible (titre + description textuelle), sans dépendance. */
export function BarChart({ data, title, height = 160 }: { data: Point[]; title: string; height?: number }) {
  const { lang, t } = useI18n();
  if (!data.length) return <p className="text-sm text-slate-500">{t("common.no_data")}</p>;
  const max = Math.max(...data.map((d) => d.value), 1);
  const w = Math.max(320, data.length * 22);
  const step = Math.ceil(data.length / 12);
  return (
    <div className="overflow-x-auto">
      <svg role="img" aria-label={title} viewBox={`0 0 ${w} ${height + 28}`} width="100%" style={{ minWidth: Math.min(w, 640) }} preserveAspectRatio="xMinYMid meet">
        <title>{title}</title>
        <line x1="0" y1={height} x2={w} y2={height} stroke="#94a3b8" />
        {data.map((d, i) => {
          const bw = (w / data.length) * 0.7;
          const x = (w / data.length) * i + (w / data.length - bw) / 2;
          const h = (d.value / max) * (height - 12);
          return (
            <g key={i}>
              <rect x={x} y={height - h} width={bw} height={h} fill={d.muted ? "#cbd5e1" : "#1d4ed8"}><title>{`${d.label} : ${fmtAmount(d.value, lang)}`}</title></rect>
              {i % step === 0 && <text x={x + bw / 2} y={height + 14} fontSize="9" textAnchor="middle" fill="#475569">{d.label.slice(5)}</text>}
            </g>
          );
        })}
      </svg>
    </div>
  );
}

export function HBar({ label, value, max, text, tone = "#1d4ed8" }: { label: string; value: number; max: number; text: string; tone?: string }) {
  const pct = max > 0 ? Math.max(2, (value / max) * 100) : 0;
  return (
    <div className="mb-2">
      <div className="mb-0.5 flex justify-between text-xs"><span className="text-slate-700">{label}</span><span className="font-medium text-slate-900">{text}</span></div>
      <div className="h-2 rounded bg-slate-100"><div className="h-2 rounded" style={{ width: `${pct}%`, background: tone }} /></div>
    </div>
  );
}
