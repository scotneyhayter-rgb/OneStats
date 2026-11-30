/**
 * Shared Trophy-cabinet showcase primitives — the wood/velvet/glass "display case", lit shelves with a
 * 3-D front lip, engraved nameplates, and a trophy that sits on the shelf with a soft reflection. Used by
 * the Organisation Trophy Room and the Player Trophy Cabinet so both read as the same real cabinet.
 * Purely presentational: callers pass the trophy artwork node (a photo or the vector TrophyGraphic).
 */
import type { ReactNode } from "react";

export const ROOM = {
  // wood grain over the base timber gradient
  wood: "repeating-linear-gradient(91deg,rgba(0,0,0,.05) 0 2px,rgba(255,255,255,.015) 2px 5px)," +
    "linear-gradient(180deg,#9a6435,#6d3f22 14%,#3c2112 86%,#271008)",
  // navy velvet with a warm spotlight pooling from the top of the case
  velvet: "radial-gradient(130% 60% at 50% 0%,rgba(78,120,180,.22),transparent 60%)," +
    "linear-gradient(180deg,rgba(14,32,62,.95),rgba(7,16,34,.98))",
  plate: "linear-gradient(180deg,#f6e6a6,#e3c15c 50%,#a7831f)",
  board: "linear-gradient(180deg,#b07a46 0%,#7c4a28 42%,#4a2a16 43%,#2c160b 100%)",
  glass: "linear-gradient(118deg,rgba(255,255,255,.12) 0%,rgba(255,255,255,0) 17%)," +
    "linear-gradient(118deg,rgba(255,255,255,0) 53%,rgba(255,255,255,.06) 60%,rgba(255,255,255,0) 66%)",
};

/** The wood-framed, velvet-lined glass display case. Shelves/plates go in `children`. */
export function TrophyCase({ children, caption }: { children: ReactNode; caption?: string }) {
  return (
    <div style={{
      borderRadius: 16, padding: 14, background: ROOM.wood,
      boxShadow: "0 24px 60px rgba(0,0,0,.45), inset 0 2px 0 rgba(255,255,255,.14), inset 0 -3px 8px rgba(0,0,0,.5)",
    }}>
      <div style={{
        position: "relative", overflow: "hidden", borderRadius: 9, padding: "4px 12px 18px",
        background: ROOM.velvet,
        boxShadow: "inset 0 0 0 2px rgba(201,166,74,.35), inset 0 10px 40px rgba(0,0,0,.55)",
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
      margin: "16px auto 12px", width: "max-content", maxWidth: "92%", padding: "5px 22px", borderRadius: 5,
      background: ROOM.plate, color: "#20160a", fontWeight: 600, letterSpacing: ".16em",
      textTransform: "uppercase", fontSize: 13, textAlign: "center",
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

/** One trophy on the shelf: a warm spotlight behind it, the artwork, a faint reflection on the polished
 *  surface, and an engraved nameplate. `thumb` is the trophy artwork (photo or vector). */
export function ShelfTrophy({ thumb, name, sub, onClick, size = 60 }:
  { thumb: ReactNode; name: string; sub?: string; onClick?: () => void; size?: number }) {
  const fade = "linear-gradient(to bottom, rgba(0,0,0,.55), transparent 85%)";
  return (
    <button onClick={onClick} title={name} style={{
      display: "flex", flexDirection: "column", alignItems: "center", width: "100%", maxWidth: 180,
      background: "none", border: "none", cursor: onClick ? "pointer" : "default", padding: 0 }}>
      <div style={{ position: "relative", display: "flex", justifyContent: "center", width: "100%" }}>
        <div aria-hidden style={{ position: "absolute", width: 92, height: 92, top: 2, borderRadius: "50%",
          background: "radial-gradient(circle, rgba(255,241,205,.22), transparent 68%)", pointerEvents: "none" }} />
        <span style={{ display: "flex", flexDirection: "column", alignItems: "center", lineHeight: 0 }}>
          {thumb}
          <span aria-hidden style={{ height: Math.round(size * 0.45), overflow: "hidden", marginTop: 1,
            opacity: 0.16, WebkitMaskImage: fade, maskImage: fade }}>
            <span style={{ display: "block", transform: "scaleY(-1)" }}>{thumb}</span>
          </span>
        </span>
      </div>
      <div style={{ marginTop: -2, width: "100%", padding: "7px 8px", borderRadius: 4, textAlign: "center",
        background: ROOM.plate, boxShadow: "0 3px 6px rgba(0,0,0,.5), inset 0 1px 0 rgba(255,255,255,.55)" }}>
        <span style={{ display: "block", color: "#1c1206", fontWeight: 600, fontSize: 12, lineHeight: 1.15 }}>{name}</span>
        {sub && <span style={{ display: "block", marginTop: 2, fontSize: 10, letterSpacing: ".08em",
          textTransform: "uppercase", color: "#5a4414" }}>{sub}</span>}
      </div>
    </button>
  );
}
