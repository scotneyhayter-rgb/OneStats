/**
 * TrophyGraphic (Awards Centre Phase 3) — a deterministic inline-SVG placeholder renderer.
 *
 * Draws genuinely distinct shapes (cup, shield, figurine, medal, plaque, crystal, pennant, flag, banner)
 * tinted by material. These are REPRESENTATIVE PLACEHOLDERS — never presented as authentic photographs
 * (Master §6.8). Award names / years / logos are drawn as text over the shape elsewhere, never baked in.
 * When an actual photograph exists it is shown instead by the caller; this component only renders the
 * vector placeholders. A faint "placeholder" ring marks outstanding artwork.
 */

import { useEffect, useState } from "react";
import { api, type TrophyBadge } from "../../lib/api";

const MATERIAL: Record<string, { fill: string; edge: string }> = {
  gold: { fill: "#d4af37", edge: "#a8841f" },
  silver: { fill: "#c7ccd1", edge: "#9aa0a6" },
  bronze: { fill: "#b08d57", edge: "#8a6d3f" },
  timber: { fill: "#9c6b3f", edge: "#6f4a28" },
  glass: { fill: "#bcd6e8", edge: "#8fb3cc" },
  felt: { fill: "#8a1f2c", edge: "#5f1620" },
  heritage: { fill: "#7a5a34", edge: "#523b22" },
  modern: { fill: "#2f6f9f", edge: "#214f72" },
};

function shapePath(shape: string) {
  switch (shape) {
    case "shield":
      return <path d="M32 6 L54 14 V34 C54 48 44 56 32 60 C20 56 10 48 10 34 V14 Z" />;
    case "figurine":
      return <path d="M32 6 a5 5 0 1 1 -0.1 0 M32 14 L40 30 L36 48 H28 L24 30 Z M26 54 h12 v4 H26 Z" />;
    case "medal":
      return <g><path d="M24 6 h16 l-6 16 h-4 Z" /><circle cx="32" cy="40" r="18" /></g>;
    case "plaque":
      return <rect x="12" y="10" width="40" height="44" rx="3" />;
    case "crystal":
      return <path d="M20 10 H44 L50 54 H14 Z" />;
    case "pennant":
      return <path d="M12 10 H54 L24 26 L54 42 H12 Z" />;
    case "flag":
      return <path d="M14 8 v48 M14 10 h36 l-7 10 l7 10 H14 Z" />;
    case "banner":
      return <path d="M14 8 h36 v38 l-18 -8 l-18 8 Z" />;
    case "cup":
    default:
      return (
        <g>
          <path d="M20 10 h24 v10 a12 12 0 0 1 -24 0 Z" />
          <path d="M20 14 h-6 a6 6 0 0 0 6 8 M44 14 h6 a6 6 0 0 1 -6 8" fill="none" strokeWidth="3" />
          <rect x="29" y="30" width="6" height="12" /><rect x="22" y="42" width="20" height="5" rx="1" />
        </g>
      );
  }
}

export function TrophyGraphic({ shape = "cup", material = "gold", size = 56, outstanding = false }:
  { shape?: string | null; material?: string | null; size?: number; outstanding?: boolean }) {
  const m = MATERIAL[material ?? "gold"] ?? MATERIAL.gold;
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" role="img"
      aria-label={`${shape ?? "cup"} trophy (representative placeholder)`}
      style={{ fill: m.fill, stroke: m.edge }}>
      {outstanding && <circle cx="32" cy="32" r="31" fill="none" stroke={m.edge} strokeOpacity="0.25"
        strokeDasharray="3 3" />}
      <g strokeWidth="1.5">{shapePath(shape ?? "cup")}</g>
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
  useEffect(() => {
    let active = true;
    let created: string | null = null;
    if (assetId) {
      api.awardsDesignAssetImageUrl(w, assetId).then((u) => {
        if (!active) { if (u) URL.revokeObjectURL(u); return; }
        created = u; setUrl(u);
      }).catch(() => {});
    } else {
      setUrl(null);
    }
    return () => { active = false; if (created) URL.revokeObjectURL(created); };
  }, [w, assetId]);
  if (assetId && url) {
    return <img src={url} alt="" className="shrink-0 rounded object-cover"
      style={{ width: size, height: size }} />;
  }
  return <TrophyGraphic shape={trophy?.shape ?? "cup"} material={trophy?.material ?? "gold"}
    size={size} outstanding={trophy?.outstanding ?? true} />;
}
