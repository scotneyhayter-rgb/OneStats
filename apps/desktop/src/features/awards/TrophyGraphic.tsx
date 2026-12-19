/**
 * TrophyGraphic (Awards Centre Phase 3) — a deterministic inline-SVG placeholder renderer.
 *
 * Draws genuinely distinct shapes (cup, shield, figurine, medal, plaque, crystal, pennant, flag, banner)
 * tinted by material. These are REPRESENTATIVE PLACEHOLDERS — never presented as authentic photographs
 * (Master §6.8). Award names / years / logos are drawn as text over the shape elsewhere, never baked in.
 * When an actual photograph exists it is shown instead by the caller; this component only renders the
 * vector placeholders. A faint "placeholder" ring marks outstanding artwork.
 */

import { useEffect, useId, useState } from "react";
import { api, type TrophyBadge } from "../../lib/api";

// Each material is a 4-stop metallic ramp (light → mid → shade → deep) plus an edge stroke, so the
// vector trophy reads as a cast/polished object rather than a flat shape.
const MATERIAL: Record<string, { ramp: [string, string, string, string]; edge: string }> = {
  gold: { ramp: ["#fff4cf", "#e8c86b", "#9c7518", "#6d4e08"], edge: "#7a5c12" },
  silver: { ramp: ["#ffffff", "#d7dde2", "#9aa0a6", "#6c7177"], edge: "#7f868c" },
  bronze: { ramp: ["#f0d3ad", "#c79a62", "#8a6137", "#5e4123"], edge: "#6e4e2c" },
  timber: { ramp: ["#c89a6a", "#9c6b3f", "#6f4a28", "#4a301a"], edge: "#523a22" },
  glass: { ramp: ["#eaf5ff", "#bcd9ef", "#7fa9c6", "#4d708a"], edge: "#6f93ad" },
  felt: { ramp: ["#b23247", "#8a1f2c", "#5f1620", "#3e0e14"], edge: "#4e1118" },
  heritage: { ramp: ["#b89468", "#7a5a34", "#523b22", "#352414"], edge: "#3d2b18" },
  modern: { ramp: ["#6fb0d8", "#2f6f9f", "#214f72", "#143449"], edge: "#1d4260" },
};

// A standing trophy sits on a dark plinth; fabric/plate shapes do not.
const STANDING = new Set(["cup", "shield", "figurine", "medal", "crystal"]);

function shapeBody(shape: string, fill: string, edge: string, sheen: string, base: string) {
  const sh = (d: string) => <path d={d} stroke={sheen} strokeWidth="2" fill="none" opacity="0.8"
    strokeLinecap="round" />;
  switch (shape) {
    case "shield":
      return (
        <g>
          <path d="M16 9 L48 9 V31 C48 43 38 50 32 53 C26 50 16 43 16 31 Z" fill={fill} stroke={edge} />
          <path d="M21 13 L43 13 V30 C43 40 36 46 32 48 C28 46 21 40 21 30 Z" fill="none" stroke={sheen}
            opacity="0.35" />
          {sh("M23 12 q-2 18 3 34")}
        </g>
      );
    case "figurine":
      return (
        <g>
          <circle cx="32" cy="11" r="4.5" fill={fill} stroke={edge} />
          <path d="M32 16 L40 32 L35 46 H29 L24 32 Z" fill={fill} stroke={edge} />
          <path d="M26 48 h12 l-2 5 h-8 Z" fill={base} /><rect x="23" y="53" width="18" height="4" rx="1" fill={base} />
          {sh("M30 18 q-3 13 1 26")}
        </g>
      );
    case "medal":
      return (
        <g>
          <path d="M26 8 L21 30 h8 Z" fill="#7f1f2c" /><path d="M38 8 L43 30 h-8 Z" fill="#12356a" />
          <circle cx="32" cy="40" r="16" fill={fill} stroke={edge} />
          <circle cx="32" cy="40" r="10.5" fill="none" stroke={sheen} opacity="0.45" />
          {sh("M24 30 a16 16 0 0 0 -4 14")}
        </g>
      );
    case "plaque":
      return (
        <g>
          <rect x="12" y="10" width="40" height="44" rx="3" fill={base} />
          <rect x="16" y="14" width="32" height="36" rx="2" fill={fill} stroke={edge} />
          {sh("M20 16 v32")}
        </g>
      );
    case "crystal":
      return (
        <g>
          <path d="M20 9 H44 L49 48 H15 Z" fill={fill} stroke={edge} opacity="0.92" />
          <path d="M32 9 V48 M20 9 L26 48 M44 9 L38 48" stroke={sheen} opacity="0.4" fill="none" />
          <rect x="18" y="50" width="28" height="5" rx="1" fill={base} />
        </g>
      );
    case "pennant":
      return <g><path d="M12 10 H54 L24 26 L54 42 H12 Z" fill={fill} stroke={edge} />{sh("M15 13 V39")}</g>;
    case "flag":
      return (
        <g>
          <rect x="12" y="7" width="2.5" height="50" rx="1" fill={base} />
          <path d="M14 10 h36 l-7 10 l7 10 H14 Z" fill={fill} stroke={edge} />
        </g>
      );
    case "banner":
      return <g><path d="M14 8 h36 v38 l-18 -8 l-18 8 Z" fill={fill} stroke={edge} />{sh("M19 10 v34")}</g>;
    case "cup":
    default:
      return (
        <g>
          <path d="M22 12 h20 v9 a10 10 0 0 1 -20 0 Z" fill={fill} stroke={edge} />
          <path d="M22 15 h-6 a6 6 0 0 0 6 8" fill="none" stroke={edge} strokeWidth="2.5" />
          <path d="M42 15 h6 a6 6 0 0 1 -6 8" fill="none" stroke={edge} strokeWidth="2.5" />
          <rect x="30" y="30" width="4" height="9" fill={fill} stroke={edge} />
          <path d="M24 39 h16 l-3 6 H27 Z" fill={base} /><rect x="22" y="45" width="20" height="4" rx="1" fill={base} />
          {sh("M26 13 q-2 10 1 17")}
        </g>
      );
  }
}

export function TrophyGraphic({ shape = "cup", material = "gold", size = 56, outstanding = false }:
  { shape?: string | null; material?: string | null; size?: number; outstanding?: boolean }) {
  const m = MATERIAL[material ?? "gold"] ?? MATERIAL.gold;
  const uid = useId().replace(/:/g, "");
  const grad = `g${uid}`, sheen = `s${uid}`, basegrad = `b${uid}`, shadow = `d${uid}`;
  const s = shape ?? "cup";
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" role="img"
      aria-label={`${s} trophy (representative placeholder)`}>
      <defs>
        <linearGradient id={grad} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor={m.ramp[0]} /><stop offset="0.4" stopColor={m.ramp[1]} />
          <stop offset="0.75" stopColor={m.ramp[2]} /><stop offset="1" stopColor={m.ramp[3]} />
        </linearGradient>
        <linearGradient id={sheen} x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stopColor="#fff" stopOpacity="0" /><stop offset="0.5" stopColor="#fff" stopOpacity="0.85" />
          <stop offset="1" stopColor="#fff" stopOpacity="0" />
        </linearGradient>
        <linearGradient id={basegrad} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#3a2a18" /><stop offset="1" stopColor="#140c06" />
        </linearGradient>
        <filter id={shadow} x="-40%" y="-20%" width="180%" height="150%">
          <feDropShadow dx="0" dy="1.2" stdDeviation="1.3" floodColor="#000" floodOpacity="0.5" />
        </filter>
      </defs>
      {outstanding && <circle cx="32" cy="32" r="31" fill="none" stroke={m.edge} strokeOpacity="0.25"
        strokeDasharray="3 3" />}
      <g strokeWidth="1.3" strokeLinejoin="round" filter={`url(#${shadow})`}>
        {shapeBody(s, `url(#${grad})`, m.edge, `url(#${sheen})`,
          STANDING.has(s) ? `url(#${basegrad})` : `url(#${grad})`)}
      </g>
    </svg>
  );
}

/**
 * WinTrophy — one win's trophy: the resolved per-period photograph when one exists, otherwise the
 * placeholder shape. Used in the player cabinet and the honour board so each individual win shows its
 * own era's trophy.
 */
export function WinTrophy({ w, trophy, size = 40 }:
  { w: string; trophy?: TrophyBadge | null; size?: number }) {
  const [url, setUrl] = useState<string | null>(null);
  const assetId = trophy?.has_image ? trophy.asset_id : null;
  // Fallback: the award's own uploaded photo, fetched by definition id.
  const photoDefId = trophy?.has_image && !assetId ? (trophy.photo_definition_id ?? null) : null;
  useEffect(() => {
    let active = true;
    let created: string | null = null;
    const apply = (u: string | null) => {
      if (!active) { if (u) URL.revokeObjectURL(u); return; }
      created = u; setUrl(u);
    };
    if (assetId) api.awardsDesignAssetImageUrl(w, assetId).then(apply).catch(() => {});
    else if (photoDefId) api.awardsTrophyPhotoUrl(w, photoDefId).then(apply).catch(() => {});
    else setUrl(null);
    return () => { active = false; if (created) URL.revokeObjectURL(created); };
  }, [w, assetId, photoDefId]);
  if ((assetId || photoDefId) && url) {
    return <img src={url} alt="" className="shrink-0 rounded object-cover"
      style={{ width: size, height: size }} />;
  }
  return <TrophyGraphic shape={trophy?.shape ?? "cup"} material={trophy?.material ?? "gold"}
    size={size} outstanding={trophy?.outstanding ?? true} />;
}
