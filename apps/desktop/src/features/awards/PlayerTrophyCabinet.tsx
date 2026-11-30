/**
 * Player / Person Trophy Cabinet (Awards Centre Phase 6) — a section on a profile showing every award
 * presented to that person, across every organisation (including predecessor/merged clubs). Reads the
 * SAME canonical award presentations as the Organisation Trophy Cabinet (single source of truth,
 * Master §5/§8), so a winner recorded from Records & Achievements appears here automatically. Each entry
 * shows the historically correct award name for its year; nothing is inferred.
 */
import { useEffect, useState } from "react";
import { Badge } from "../../components/ui/badge";
import { api, ApiError, type PersonCabinet } from "../../lib/api";
import { useWorkspace } from "../../lib/workspace-context";
import { WinTrophy } from "./TrophyGraphic";

const KIND_LABEL: Record<string, string> = {
  statistical: "Statistical", non_statistical: "Award", hybrid: "Hybrid", service: "Service",
};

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

  const namedSection = named.length > 0 && (
    <div className="rounded-lg border border-border bg-surface p-3">
      <p className="text-sm font-medium">Awards named in their honour</p>
      <p className="text-xs text-muted">Commemorative — not counted as wins.</p>
      <ul className="mt-1 text-sm">
        {named.map((n) => <li key={n.award_definition_id}>{n.current_name}</li>)}
      </ul>
    </div>
  );

  if (error) return <p className="text-sm text-danger">{error}</p>;
  if (!cab) return <p className="text-sm text-muted">Loading trophy cabinet…</p>;
  if (cab.total === 0) return <>{namedSection || <p className="text-sm text-muted">No awards recorded yet.</p>}</>;

  return (
    <div className="space-y-3">
      {namedSection}
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <span className="font-medium">{cab.total} award{cab.total === 1 ? "" : "s"}</span>
        {Object.entries(cab.by_kind).map(([k, n]) => (
          <Badge key={k} variant="muted">{KIND_LABEL[k] ?? k}: {n}</Badge>
        ))}
      </div>
      <div className="grid gap-2 sm:grid-cols-2">
        {cab.presentations.map((p) => (
          <div key={p.presentation_id} className="flex gap-3 rounded-lg border border-border bg-surface p-3">
            <WinTrophy w={w ?? ""} trophy={p.trophy} size={44} />
            <div className="min-w-0 flex-1">
              <div className="flex items-start justify-between gap-2">
                <span className="font-medium">{p.award_name ?? p.current_name}</span>
                <Badge variant={p.verification_status === "verified" ? "success" : "muted"}>
                  {p.verification_status}
                </Badge>
              </div>
              <p className="mt-0.5 text-xs text-muted">
                {p.organisation_name}
                {p.presentation_year ? ` · ${p.presentation_year}` : p.season_label ? ` · ${p.season_label}` : ""}
              </p>
              {p.role === "joint_recipient" && p.joint_with.length > 0 && (
                <p className="mt-1 text-xs text-muted">Joint with {p.joint_with.filter(Boolean).join(", ")}</p>
              )}
              {p.citation && <p className="mt-1 text-xs">{p.citation}</p>}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
