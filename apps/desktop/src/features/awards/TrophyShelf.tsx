/**
 * Shared Trophy-cabinet showcase primitives — a wood-framed, velvet-curtained glass display case with a
 * brass title plate, lit shelves with a 3-D front lip, a featured hero trophy, engraved nameplates, and
 * trophies that stand on the shelf with a soft reflection. Used by the Organisation Trophy Room and the
 * Player Trophy Cabinet so both read as the same real, club-grade cabinet. Purely presentational: callers
 * pass the trophy artwork node (a photo or the vector TrophyGraphic).
 */
import type { ReactNode } from "react";

const SERIF = "Georgia, 'Times New Roman', serif";

export const ROOM = {
  // wood grain over the base timber gradient
  wood: "repeating-linear-gradient(91deg,rgba(0,0,0,.05) 0 2px,rgba(255,255,255,.015) 2px 5px)," +
    "linear-gradient(180deg,#9a6435,#6d3f22 14%,#3c2112 86%,#271008)",
  // royal-blue velvet with vertical curtain pleats and a warm spotlight pooling from the top
  velvet: "repeating-linear-gradient(90deg,rgba(255,255,255,.055) 0,rgba(255,255,255,0) 10px," +
    "rgba(0,0,0,.30) 22px,rgba(255,255,255,0) 34px,rgba(255,255,255,.055) 44px)," +
    "radial-gradient(130% 55% at 50% 0%,rgba(96,136,196,.24),transparent 60%)," +
    "linear-gradient(180deg,#17315d,#0b1a3a 70%,#060f26)",
  plate: "linear-gradient(180deg,#f6e6a6,#e3c15c 50%,#a7831f)",
  board: "linear-gradient(180deg,#b07a46 0%,#7c4a28 42%,#4a2a16 43%,#2c160b 100%)",
  glass: "linear-gradient(118deg,rgba(255,255,255,.12) 0%,rgba(255,255,255,0) 17%)," +
    "linear-gradient(118deg,rgba(255,255,255,0) 53%,rgba(255,255,255,.06) 60%,rgba(255,255,255,0) 66%)",
};

const PLATE_SHADOW = "0 2px 6px rgba(0,0,0,.55), inset 0 1px 0 rgba(255,255,255,.65), inset 0 -2px 3px rgba(120,90,20,.5)";

/** The wood-framed, velvet-lined glass display case. An optional brass title plate sits on the top rail. */
export function TrophyCase({ children, caption, title }: { children: ReactNode; caption?: string; title?: string }) {
  return (
    <div style={{
      borderRadius: 16, padding: 14, background: ROOM.wood,
      boxShadow: "0 24px 60px rgba(0,0,0,.45), inset 0 2px 0 rgba(255,255,255,.14), inset 0 -3px 8px rgba(0,0,0,.5)",
    }}>
      {title && (
        <div style={{ display: "flex", justifyContent: "center", padding: "2px 0 12px" }}>
          <div style={{
            padding: "7px 30px", borderRadius: 5, background: ROOM.plate, color: "#20160a",
            fontFamily: SERIF, fontSize: 18, letterSpacing: ".04em", textAlign: "center",
            boxShadow: PLATE_SHADOW, textShadow: "0 1px 0 rgba(255,255,255,.4)",
          }}>{title}</div>
        </div>
      )}
      <div style={{
        position: "relative", overflow: "hidden", borderRadius: 9, padding: "4px 12px 18px",
        background: ROOM.velvet,
        boxShadow: "inset 0 0 0 2px rgba(201,166,74,.4), inset 0 10px 40px rgba(0,0,0,.6)",
      }}>
        <div aria-hidden style={{ position: "absolute", inset: 0, zIndex: 3, pointerEvents: "none",
          background: ROOM.glass, mixBlendMode: "screen" }} />
        {children}
      </div>
      {caption && (
        <p style={{ marginTop: 8, textAlign: "center", fontSize: 12, color: "rgba(244,234,208,.78)" }}>{caption}</p>
      )}
    </div>
  );
}

/** Engraved brass shelf plate / section title. */
export function RoomPlate({ children }: { children: ReactNode }) {
  return (
    <div style={{
      margin: "16px auto 12px", width: "max-content", maxWidth: "92%", padding: "5px 24px", borderRadius: 5,
      background: ROOM.plate, color: "#20160a", fontFamily: SERIF, fontWeight: 600, letterSpacing: ".18em",
      textTransform: "uppercase", fontSize: 12.5, textAlign: "center",
      boxShadow: "0 2px 5px rgba(0,0,0,.5), inset 0 1px 0 rgba(255,255,255,.6)",
    }}>{children}</div>
  );
}

/** A wooden display shelf with a lit top edge, dark underside and a thin brass strip. */
export function ShelfBoard() {
  return (
    <div style={{ position: "relative", height: 16, margin: "2px 8px 0", borderRadius: 3, background: ROOM.board,
      boxShadow: "0 12px 18px rgba(0,0,0,.55), inset 0 1px 0 rgba(255,220,170,.4)" }}>
      <div style={{ position: "absolute", left: 0, right: 0, top: "42%", height: 1.5,
        background: "linear-gradient(90deg,transparent,rgba(217,185,104,.8),transparent)" }} />
    </div>
  );
}

/** A responsive row of trophies standing on a shelf. */
export function ShelfRow({ children }: { children: ReactNode }) {
  return (
    <div style={{ display: "grid", gap: 14, justifyItems: "center", padding: "6px 4px 0",
      gridTemplateColumns: "repeat(auto-fit,minmax(118px,1fr))" }}>{children}</div>
  );
}

function reflection(thumb: ReactNode, size: number) {
  const fade = "linear-gradient(to bottom, rgba(0,0,0,.55), transparent 85%)";
  return (
    <span style={{ display: "flex", flexDirection: "column", alignItems: "center", lineHeight: 0 }}>
      {thumb}
      <span aria-hidden style={{ height: Math.round(size * 0.45), overflow: "hidden", marginTop: 1,
        opacity: 0.16, WebkitMaskImage: fade, maskImage: fade }}>
        <span style={{ display: "block", transform: "scaleY(-1)" }}>{thumb}</span>
      </span>
    </span>
  );
}

function nameplate(name: string, sub: string | undefined, big: boolean) {
  return (
    <div style={{ marginTop: -2, width: "100%", maxWidth: big ? 300 : undefined, padding: big ? "9px 16px" : "7px 8px",
      borderRadius: 4, textAlign: "center", background: ROOM.plate,
      boxShadow: "0 3px 6px rgba(0,0,0,.5), inset 0 1px 0 rgba(255,255,255,.55)" }}>
      <span style={{ display: "block", color: "#1c1206", fontFamily: SERIF, fontWeight: 600,
        fontSize: big ? 15 : 12, lineHeight: 1.15 }}>{name}</span>
      {sub && <span style={{ display: "block", marginTop: 2, fontSize: big ? 10.5 : 10, letterSpacing: ".1em",
        textTransform: "uppercase", color: "#5a4414", fontWeight: 600 }}>{sub}</span>}
    </div>
  );
}

/** One trophy on the shelf: a warm spotlight behind it, the artwork, a faint reflection, and a nameplate. */
export function ShelfTrophy({ thumb, name, sub, onClick, size = 60 }:
  { thumb: ReactNode; name: string; sub?: string; onClick?: () => void; size?: number }) {
  return (
    <button onClick={onClick} title={name} style={{
      display: "flex", flexDirection: "column", alignItems: "center", width: "100%", maxWidth: 180,
      background: "none", border: "none", cursor: onClick ? "pointer" : "default", padding: 0 }}>
      <div style={{ position: "relative", display: "flex", justifyContent: "center", width: "100%" }}>
        <div aria-hidden style={{ position: "absolute", width: 92, height: 92, top: 2, borderRadius: "50%",
          background: "radial-gradient(circle, rgba(255,241,205,.22), transparent 68%)", pointerEvents: "none" }} />
        {reflection(thumb, size)}
      </div>
      {nameplate(name, sub, false)}
    </button>
  );
}

/** A featured trophy, larger and centred, for the headline award at the top of a cabinet. */
export function HeroTrophy({ thumb, name, sub, onClick, size = 140 }:
  { thumb: ReactNode; name: string; sub?: string; onClick?: () => void; size?: number }) {
  return (
    <div style={{ display: "flex", justifyContent: "center", padding: "10px 0 2px" }}>
      <button onClick={onClick} title={name} style={{
        display: "flex", flexDirection: "column", alignItems: "center", maxWidth: 320,
        background: "none", border: "none", cursor: onClick ? "pointer" : "default", padding: 0 }}>
        <div style={{ position: "relative", display: "flex", justifyContent: "center" }}>
          <div aria-hidden style={{ position: "absolute", width: size * 1.5, height: size * 1.5, top: -size * 0.12,
            borderRadius: "50%", background: "radial-gradient(circle, rgba(255,241,205,.3), transparent 66%)",
            pointerEvents: "none" }} />
          {reflection(thumb, size)}
        </div>
        {nameplate(name, sub, true)}
      </button>
    </div>
  );
}
