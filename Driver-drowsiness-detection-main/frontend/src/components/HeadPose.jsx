import { headState } from "../format";

const deg = (v) => (v == null ? "–" : `${v > 0 ? "+" : ""}${Math.round(v)}°`);

/** Head direction relative to this driver's own neutral pose: the marker moves with yaw/pitch, the face tilts with roll. */
export default function HeadPose({ head }) {
  const h = head || {}, s = headState(h.state);
  const lim = (v, m) => Math.max(-m, Math.min(m, v || 0));
  const dx = lim(h.yaw, 60) * 0.5, dy = lim(h.pitch, 45) * 0.6;
  const held = h.state === "down" ? h.head_down_s : h.state === "left" || h.state === "right" ? h.head_away_s
    : h.state === "tilted" ? h.head_tilt_s : 0;
  return (
    <div className="headpose">
      <svg viewBox="0 0 120 120" width="112" role="img" aria-label={`Head: ${s.label}`}>
        <g transform={`rotate(${lim(h.roll, 60)} 60 60)`} opacity={h.state === "unknown" || !h.state ? 0.3 : 1}>
          <ellipse cx="60" cy="60" rx="34" ry="44" className="hp-face" stroke={s.color} />
          <path d={`M${60 + dx} ${50 + dy} l-5 18 h10 z`} fill={s.color} />
          <circle cx={46 + dx} cy={48 + dy} r="3.5" fill={s.color} /><circle cx={74 + dx} cy={48 + dy} r="3.5" fill={s.color} />
        </g>
      </svg>
      <div>
        <div className="hp-state" style={{ color: s.color }}>{s.label}{held >= 0.5 ? ` · ${held.toFixed(1)} s` : ""}</div>
        <div className="hp-nums mono"><span>pitch {deg(h.pitch)}</span><span>yaw {deg(h.yaw)}</span><span>roll {deg(h.roll)}</span></div>
        <div className="muted">{Math.round(h.n_head_nod || 0)} nod{Math.round(h.n_head_nod || 0) === 1 ? "" : "s"} in the last minute</div>
      </div>
    </div>
  );
}
