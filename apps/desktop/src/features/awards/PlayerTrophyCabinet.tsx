/**
 * Player / Person Trophy Cabinet (Awards Centre Phase 6) — a section on a profile showing every award
 * presented to that person, across every organisation (including predecessor/merged clubs). Reads the
 * SAME canonical award presentations as the Organisation Trophy Cabinet (single source of truth,
 * Master §5/§8), so a winner recorded from Records & Achievements appears here automatically. Each entry
 * shows the historically correct award name for its year; nothing is inferred.
 */
import { useEffect, useMemo, useState } from "react";
import { Badge } from "../../components/ui/badge";
import { api, ApiError, type PersonCabinet, type PersonCabinetEntry } from "../../lib/api";
import { useWorkspace } from "../../lib/workspace-context";
import { WinTrophy } from "./TrophyGraphic";
import { RoomPlate, ShelfBoard, ShelfRow, ShelfTrophy, TrophyCase } from "./TrophyShelf";

const KIND_LABEL: Record<string, string> = {
  statistical: "Statistical", non_statistical: "Award", hybrid: "Hybrid", service: "Service",
};

// Chronological sort key for a win: its presentation year, or the start year parsed from the season label.
const chron = (p: PersonCabinetEntry) =>
  p.presentation_year ?? (p.season_label ? parseInt(p.season_label.slice(0, 4), 10) || 0 : 0);

export function PlayerTrophyCabinet({ personId }: { personId: string }) {
  const { current } = useWorkspace();
  const w = current?.id;
  const [cab, setCab] = useState<PersonCabinet | null>(null);
  const [named, setNamed] = useState<Awaited<ReturnType<typeof api.awardsNamedFor>>>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!w) return;
    api.awardsPersonCabinet(w, personId)
      .then((c) => { setCab(c); setError(null); })
      .catch((e) => setError(e instanceof ApiError ? e.message : String(e)));
    api.awardsNamedFor(w, personId).then(setNamed).catch(() => setNamed([]));
  }, [w, personId]);

  // Group wins by the club that presented them (own + predecessor/merged clubs), each its own shelf —
  // mirroring the Organisation Trophy Room so a player's cabinet reads the same way. Within a shelf, wins
  // read chronologically left→right (oldest first), via `chron` below.
  const shelves = useMemo(() => {
    const map = new Map<string, PersonCabinetEntry[]>();
    for (const p of cab?.presentations ?? []) {
      const key = p.organisation_name ?? "Awards";
      const arr = map.get(key) ?? [];
      arr.push(p);
      map.set(key, arr);
    }
    for (const arr of map.values()) arr.sort((a, b) => chron(a) - chron(b));
    return [...map.entries()];
  }, [cab]);

  const namedSection = named.length > 0 && (
    <div className="rounded-lg border border-border bg-surface p-3">
      <p className="text-sm font-medium">Awards named in their honour</p>
      <p className="text-xs text-muted-foreground">Commemorative — not counted as wins.</p>
      <ul className="mt-1 text-sm">
        {named.map((n) => <li key={n.award_definition_id}>{n.current_name}</li>)}
      </ul>
    </div>
  );

  if (error) return <p className="text-sm text-danger">{error}</p>;
  if (!cab) return <p className="text-sm text-muted-foreground">Loading trophy cabinet…</p>;
  if (cab.total === 0) return <>{namedSection || <p className="text-sm text-muted-foreground">No awards recorded yet.</p>}</>;

  const winSub = (p: PersonCabinetEntry) =>
    p.presentation_year ? String(p.presentation_year) : (p.season_label ?? undefined);

  return (
    <div className="space-y-3">
      {namedSection}
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <span className="font-medium">{cab.total} award{cab.total === 1 ? "" : "s"}</span>
        {Object.entries(cab.by_kind).map(([k, n]) => (
          <Badge key={k} variant="muted">{KIND_LABEL[k] ?? k}: {n}</Badge>
        ))}
      </div>
      <TrophyCase title="Trophy Cabinet"
        caption="Every award presented to this player. Hover a trophy for its award and year.">
        {shelves.map(([org, wins]) => (
          <div key={org}>
            <RoomPlate>{org}</RoomPlate>
            <ShelfRow>
              {wins.map((p) => (
                <ShelfTrophy key={p.presentation_id}
                  thumb={<WinTrophy w={w ?? ""} trophy={p.trophy} size={60} />}
                  name={p.award_name ?? p.current_name ?? "Award"}
                  sub={winSub(p)} />
              ))}
            </ShelfRow>
            <ShelfBoard />
          </div>
        ))}
      </TrophyCase>
    </div>
  );
}
