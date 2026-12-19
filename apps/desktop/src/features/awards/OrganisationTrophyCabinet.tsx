/**
 * Organisation Trophy Cabinet (Awards Centre Phase 2) — rendered prominently on Records & Achievements.
 *
 * Displays every configured award for one organisation (current, historical, retired and renamed), each
 * clickable to its honour board (all recorded presentations with the historically correct name). Admins
 * manage awards and record winners directly from here (Admin §1/§3/§9) — controls are permission-gated
 * (award.define / award.record / award.edit), on top of backend enforcement. Nothing is invented: unknown
 * recipients / dates / versions are explicit, and when the historically applicable version is uncertain the
 * form requires a choice rather than guessing (Admin §7).
 */
import { type ChangeEvent, useCallback, useEffect, useId, useMemo, useRef, useState } from "react";
import { Badge } from "../../components/ui/badge";
import { Button } from "../../components/ui/button";
import { Card, CardContent } from "../../components/ui/card";
import { ConfirmDialog, Modal } from "../../components/ui/dialog";
import { Input, Textarea } from "../../components/ui/input";
import { Select } from "../../components/ui/select";
import { useAuth } from "../../lib/auth";
import {
  api, ApiError, type AwardDefinition, type AwardPresentation, type CabinetTrophy,
  type LinkableRecognition, type PeriodDesign, type Person, type PremiershipGroup,
  type SavedReportLite, type ServiceLeadershipRow,
} from "../../lib/api";
import { can } from "../../lib/permissions";
import { useToast } from "../../lib/toast";
import { useWorkspace } from "../../lib/workspace-context";
import { TrophyGraphic, WinTrophy } from "./TrophyGraphic";
import { HeroTrophy, RoomPlate, ShelfBoard, ShelfRow, ShelfTrophy, TrophyCase } from "./TrophyShelf";

const KINDS = [
  ["non_statistical", "Non-statistical"], ["statistical", "Statistical"],
  ["hybrid", "Hybrid"], ["service", "Service"],
];
const DET_METHODS = [
  ["committee", "Committee-selected"], ["voting", "Voting"], ["points", "Points"],
  ["statistical", "Statistical"], ["hybrid", "Hybrid"], ["historical_record", "Historical record"],
  ["other", "Other"],
];
const DATE_PRECISION = [
  ["year", "Year only"], ["season", "Cricket season"], ["exact", "Exact date"],
  ["approx", "Approximate"], ["unknown", "Unknown"],
];
const RECIPIENT_TYPES = [
  ["player", "Player"], ["former_player", "Former player"], ["administrator", "Administrator"],
  ["volunteer", "Volunteer"], ["coach", "Coach"], ["umpire", "Umpire"], ["scorer", "Scorer"],
  ["life_member", "Life Member"], ["honorary_member", "Honorary Member"],
  ["contributor", "Contributor"], ["other", "Other"],
];
const VERIFICATION = [
  ["unverified", "Unverified"], ["supported", "Supported"], ["verified", "Verified"],
  ["disputed", "Disputed"], ["corrected", "Corrected"],
];

function msg(e: unknown): string {
  return e instanceof ApiError ? e.message : e instanceof Error ? e.message : String(e);
}

export function OrganisationTrophyCabinet({ organisationId, organisationName }:
  { organisationId: string; organisationName?: string }) {
  const { current } = useWorkspace();
  const { user } = useAuth();
  const toast = useToast();
  const w = current?.id;
  const canDefine = can(user, current, "award.define");
  const canRecord = can(user, current, "award.record");
  const canApprove = can(user, current, "award.approve");
  const canDesign = can(user, current, "trophy.design.manage");

  const [trophies, setTrophies] = useState<CabinetTrophy[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [manageOpen, setManageOpen] = useState(false);
  const [integrateOpen, setIntegrateOpen] = useState(false);
  const [historicalOpen, setHistoricalOpen] = useState(false);
  const [exportOpen, setExportOpen] = useState(false);
  const canPublish = can(user, current, "award.publish.approve");
  const [addOpen, setAddOpen] = useState(false);
  const [addPreselect, setAddPreselect] = useState<string | undefined>();
  const [detailId, setDetailId] = useState<string | null>(null);
  // Merged clubs: optionally include predecessor orgs' award history (e.g. Moyston & Rhymney).
  const [includePredecessors, setIncludePredecessors] = useState(false);
  const [view, setView] = useState("trophy_room");

  const load = useCallback(() => {
    if (!w) return;
    api.awardsCabinet(w, organisationId, { includePredecessors })
      .then((t) => { setTrophies(t); setError(null); })
      .catch((e) => { setError(msg(e)); setTrophies([]); });
  }, [w, organisationId, includePredecessors]);

  useEffect(load, [load]);

  if (!w) return null;

  return (
    <Card>
      <CardContent className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-lg font-semibold">Organisation Trophy Cabinet</h2>
            <p className="text-sm text-muted-foreground">
              {organisationName ? `${organisationName} — ` : ""}current, historical and renamed awards.
            </p>
          </div>
          <div className="flex gap-2">
            {canRecord && (
              <Button onClick={() => { setAddPreselect(undefined); setAddOpen(true); }}>
                Add Award Winner
              </Button>
            )}
            {canRecord && (
              <Button variant="outline" onClick={() => setHistoricalOpen(true)}>Historical Award Entry</Button>
            )}
            {canRecord && (
              <Button variant="outline" onClick={() => setIntegrateOpen(true)}>Integrate recognition</Button>
            )}
            {canDefine && (
              <Button variant="outline" onClick={() => setManageOpen(true)}>Manage Awards</Button>
            )}
            {canPublish && (
              <Button variant="outline" onClick={() => setExportOpen(true)}>Public export preview</Button>
            )}
          </div>
        </div>

        <label className="flex items-center gap-2 text-xs text-muted-foreground">
          <input type="checkbox" checked={includePredecessors}
            onChange={(e) => setIncludePredecessors(e.target.checked)} />
          Include predecessor clubs (merged / amalgamated)
        </label>

        {error && <p className="text-sm text-danger">{error}</p>}

        <div className="flex flex-wrap gap-1">
          {[["cabinet", "Trophy Cabinet"], ["trophy_room", "Trophy Room"], ["most_decorated", "Most Decorated"],
            ["season", "By Season"], ["historical_timeline", "Timeline"]].map(([v, l]) => (
            <button key={v} onClick={() => setView(v)}
              className={`rounded px-2 py-1 text-xs ${view === v ? "bg-brand text-brand-foreground" : "bg-muted/30 text-muted-foreground"}`}>
              {l}
            </button>
          ))}
        </div>

        {view !== "cabinet" && view !== "trophy_room" && (
          <OrgViewPanel w={w} organisationId={organisationId} mode={view}
            includePredecessors={includePredecessors} />
        )}

        {view === "trophy_room" && (
          <TrophyRoomView w={w} organisationId={organisationId} organisationName={organisationName}
            trophies={trophies} onOpen={(id) => setDetailId(id)} />
        )}

        {view === "cabinet" && (trophies === null ? (
          <p className="text-sm text-muted-foreground">Loading…</p>
        ) : trophies.length === 0 ? (
          <p className="text-sm text-muted-foreground">
            No awards configured yet.{canDefine ? " Use “Manage Awards” to add the first one." : ""}
          </p>
        ) : (
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {trophies.map((t) => (
              <button key={t.id} onClick={() => setDetailId(t.id)}
                className="rounded-lg border border-border bg-surface p-3 text-left transition hover:border-brand">
                <div className="flex items-start gap-3">
                  <TrophyThumb w={w} t={t} size={44} />
                  <div className="min-w-0 flex-1">
                    <div className="flex items-start justify-between gap-2">
                      <span className="font-medium">{t.current_name ?? t.code}</span>
                      {t.status === "retired" && <Badge variant="muted">Retired</Badge>}
                    </div>
                    {t.design?.authenticity && (
                      <p className="text-[10px] text-muted-foreground">{t.design.authenticity}</p>
                    )}
                  </div>
                </div>
                {t.is_predecessor && t.organisation_name && (
                  <p className="mt-0.5 text-xs text-brand">Predecessor club: {t.organisation_name}</p>
                )}
                {t.renamed && (
                  <p className="mt-0.5 text-xs text-muted-foreground">
                    formerly {t.historical_names.filter((n) => n !== t.current_name).join(", ")}
                  </p>
                )}
                <div className="mt-2 flex flex-wrap gap-1">
                  <Badge variant="outline">{t.award_kind.replace("_", "-")}</Badge>
                  <Badge variant="muted">{t.presentation_count} recorded</Badge>
                </div>
                {t.latest && (
                  <p className="mt-2 text-xs text-muted-foreground">
                    Latest {t.latest.presentation_year ?? t.latest.season_label ?? ""}:{" "}
                    {t.latest.presentation_status === "presented"
                      ? (t.latest.recipients.filter(Boolean).join(" & ") || "—")
                      : t.latest.presentation_status.replace("_", " ")}
                  </p>
                )}
              </button>
            ))}
          </div>
        ))}
        {view !== "trophy_room" && <PremiershipCabinetSection w={w} organisationId={organisationId} canDesign={canDesign} />}
        <ServiceLeadershipSection w={w} organisationId={organisationId} />
      </CardContent>

      {integrateOpen && (
        <IntegrateRecognitionModal w={w} organisationId={organisationId}
          onClose={() => { setIntegrateOpen(false); load(); }} />
      )}
      {historicalOpen && (
        <HistoricalEntryModal w={w} organisationId={organisationId}
          onClose={() => { setHistoricalOpen(false); load(); }} />
      )}
      {exportOpen && <PublicExportModal w={w} organisationId={organisationId} onClose={() => setExportOpen(false)} />}
      {manageOpen && (
        <ManageAwardsModal w={w} organisationId={organisationId} canDesign={canDesign}
          onClose={() => { setManageOpen(false); load(); }} />
      )}
      {addOpen && (
        <AddAwardWinnerModal w={w} organisationId={organisationId} preselectDefinitionId={addPreselect}
          onClose={() => { setAddOpen(false); load(); }}
          onSaved={() => toast.success("Award winner recorded")} />
      )}
      {detailId && (
        <TrophyDetailModal w={w} definitionId={detailId} canRecord={canRecord} canApprove={canApprove}
          canEdit={can(user, current, "award.edit")}
          canHeritage={can(user, current, "heritage.manage")} canDesign={canDesign}
          onAddWinner={(id) => { setDetailId(null); setAddPreselect(id); setAddOpen(true); }}
          onClose={() => { setDetailId(null); load(); }} />
      )}
    </Card>
  );
}

// --------------------------------------------------------------------------- Manage Awards

/** Cabinet thumbnail: the award's real photograph when one is uploaded, else the SVG placeholder. */
function TrophyThumb({ w, t, size, reflect = false }:
  { w: string; t: CabinetTrophy; size: number; reflect?: boolean }) {
  const [url, setUrl] = useState<string | null>(null);
  const designAsset = t.design?.asset;
  // A resolved photograph design asset (e.g. a per-period image) renders as a real image too.
  const photoAssetId = designAsset?.asset_kind === "photograph" && designAsset.media_asset_id
    ? designAsset.id : undefined;
  useEffect(() => {
    let active = true;
    let created: string | null = null;
    const apply = (u: string | null) => {
      if (!active) { if (u) URL.revokeObjectURL(u); return; }
      created = u; setUrl(u);
    };
    if (t.has_photo) api.awardsTrophyPhotoUrl(w, t.id).then(apply).catch(() => {});
    else if (photoAssetId) api.awardsDesignAssetImageUrl(w, photoAssetId).then(apply).catch(() => {});
    else setUrl(null);
    return () => { active = false; if (created) URL.revokeObjectURL(created); };
  }, [w, t.id, t.has_photo, photoAssetId]);
  const node = (t.has_photo || photoAssetId) && url
    ? <img src={url} alt="" className="rounded object-cover shrink-0" style={{ width: size, height: size }} />
    : <TrophyGraphic shape={t.design?.asset?.shape ?? t.design?.svg_key?.split(":")[0] ?? "cup"}
        material={t.design?.asset?.material ?? t.design?.svg_key?.split(":")[1] ?? "gold"}
        size={size} outstanding={t.design?.asset?.is_artwork_outstanding ?? true} />;
  if (!reflect) return node;
  // A faint, upside-down echo on the polished shelf so the trophy sits on a surface. Clipped to ~45% so
  // only the base's reflection pools near the shelf rather than a full-height ghost.
  const fade = "linear-gradient(to bottom, rgba(0,0,0,.55), transparent 85%)";
  return (
    <span style={{ display: "flex", flexDirection: "column", alignItems: "center", lineHeight: 0 }}>
      {node}
      <span aria-hidden style={{ height: Math.round(size * 0.45), overflow: "hidden", marginTop: 1,
        opacity: 0.16, WebkitMaskImage: fade, maskImage: fade }}>
        <span style={{ display: "block", transform: "scaleY(-1)" }}>{node}</span>
      </span>
    </span>
  );
}

/** Per-award photo control in Manage Awards: upload / replace / remove a real trophy photograph. */
function AwardPhotoControl({ w, definitionId, hasPhoto, canDesign, onChanged }:
  { w: string; definitionId: string; hasPhoto: boolean; canDesign: boolean; onChanged: () => void }) {
  const toast = useToast();
  const [url, setUrl] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  useEffect(() => {
    let active = true;
    let created: string | null = null;
    if (hasPhoto) {
      api.awardsTrophyPhotoUrl(w, definitionId).then((u) => {
        if (!active) { if (u) URL.revokeObjectURL(u); return; }
        created = u; setUrl(u);
      }).catch(() => {});
    } else {
      setUrl(null);
    }
    return () => { active = false; if (created) URL.revokeObjectURL(created); };
  }, [w, definitionId, hasPhoto]);
  const onFile = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    setBusy(true);
    try { await api.awardsUploadTrophyPhoto(w, definitionId, file); toast.success("Photo uploaded"); onChanged(); }
    catch (err) { toast.error(msg(err)); } finally { setBusy(false); }
  };
  const remove = async () => {
    setBusy(true);
    try { await api.awardsClearTrophyPhoto(w, definitionId); toast.success("Photo removed"); onChanged(); }
    catch (err) { toast.error(msg(err)); } finally { setBusy(false); }
  };
  if (!canDesign) {
    return hasPhoto && url ? <img src={url} alt="" className="h-8 w-8 rounded object-cover" /> : null;
  }
  return (
    <div className="flex items-center gap-1">
      {hasPhoto && url && <img src={url} alt="" className="h-8 w-8 rounded object-cover" />}
      <input ref={inputRef} type="file" accept="image/*" className="hidden" onChange={onFile} />
      <Button variant="ghost" disabled={busy} onClick={() => inputRef.current?.click()}>
        {hasPhoto ? "Replace photo" : "Add photo"}
      </Button>
      {hasPhoto && <Button variant="ghost" disabled={busy} onClick={remove}>Remove</Button>}
    </div>
  );
}

function ManageAwardsModal({ w, organisationId, canDesign, onClose }:
  { w: string; organisationId: string; canDesign: boolean; onClose: () => void }) {
  const toast = useToast();
  const [defs, setDefs] = useState<AwardDefinition[]>([]);
  const [name, setName] = useState("");
  const [kind, setKind] = useState("non_statistical");
  const [classification, setClassification] = useState("");
  const [busy, setBusy] = useState(false);
  const [renaming, setRenaming] = useState<AwardDefinition | null>(null);
  const [retiring, setRetiring] = useState<AwardDefinition | null>(null);
  const [coverage, setCoverage] = useState<{ all_categories_meet_minimum: boolean; professional_artwork_outstanding: boolean } | null>(null);
  const [seeding, setSeeding] = useState(false);
  const [criteria, setCriteria] = useState("");
  const [sponsor, setSponsor] = useState("");
  const [fromSeason, setFromSeason] = useState("");
  const [toSeason, setToSeason] = useState("");
  const [reportId, setReportId] = useState("");
  const [reports, setReports] = useState<SavedReportLite[]>([]);
  const [editing, setEditing] = useState<AwardDefinition | null>(null);

  const load = useCallback(() => {
    api.awardsDefinitions(w, organisationId).then(setDefs).catch((e) => toast.error(msg(e)));
    api.awardsDesignCoverage(w, organisationId).then(setCoverage).catch(() => setCoverage(null));
    api.listSavedReports(w).then(setReports).catch(() => setReports([]));
  }, [w, organisationId]);
  useEffect(load, [load]);

  const seedDesigns = async () => {
    setSeeding(true);
    try {
      const r = await api.awardsSeedDesignLibrary(w);
      toast.success(r.created > 0 ? `Seeded ${r.created} placeholder designs` : "Design library already seeded");
      load();
    } catch (e) { toast.error(msg(e)); } finally { setSeeding(false); }
  };

  const statistical = kind === "statistical" || kind === "hybrid";
  const create = async () => {
    if (!name.trim()) return;
    setBusy(true);
    try {
      await api.awardsCreateDefinition(w, {
        organisation_id: organisationId, official_name: name.trim(), award_kind: kind,
        statistical_classification: classification.trim() || undefined,
        qualification_criteria: criteria.trim() || undefined,
        sponsor: sponsor.trim() || undefined,
        effective_from_season: fromSeason.trim() || undefined,
        effective_to_season: toSeason.trim() || undefined,
        saved_report_id: statistical ? (reportId || undefined) : undefined,
      });
      setName(""); setClassification(""); setCriteria(""); setSponsor("");
      setFromSeason(""); setToSeason(""); setReportId("");
      toast.success("Award created"); load();
    } catch (e) { toast.error(msg(e)); } finally { setBusy(false); }
  };

  return (
    <Modal open title="Manage Awards" onClose={onClose}>
      <div className="space-y-4">
        <div className="rounded-lg border border-border p-3 space-y-2">
          <p className="text-sm font-medium">New award</p>
          <Input placeholder="Official name (e.g. Best &amp; Fairest)" value={name}
            onChange={(e) => setName(e.target.value)} />
          <div className="flex gap-2">
            <Select value={kind} onChange={(e) => setKind(e.target.value)}>
              {KINDS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            </Select>
            <Input placeholder="Statistical classification (optional)" value={classification}
              onChange={(e) => setClassification(e.target.value)} />
          </div>
          <Textarea placeholder="Criteria — how it's awarded (optional)" value={criteria} rows={2}
            onChange={(e) => setCriteria(e.target.value)} />
          <Input placeholder="Sponsor (optional)" value={sponsor} onChange={(e) => setSponsor(e.target.value)} />
          <div className="flex gap-2">
            <Input placeholder="First awarded, e.g. 1950-51 (optional)" value={fromSeason}
              onChange={(e) => setFromSeason(e.target.value)} />
            <Input placeholder="Last awarded — blank = still current" value={toSeason}
              onChange={(e) => setToSeason(e.target.value)} />
          </div>
          {statistical && (
            <Select value={reportId} onChange={(e) => setReportId(e.target.value)}>
              <option value="">Link a statistical report (optional)…</option>
              {reports.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
            </Select>
          )}
          <Button onClick={create} disabled={busy || !name.trim()}>Create award</Button>
        </div>

        <div className="rounded-lg border border-border p-3 space-y-2">
          <p className="text-sm font-medium">Trophy designs</p>
          <p className="text-xs text-muted-foreground">
            Seed the representative placeholder design library (four distinct options per category).
            These are placeholders — professional artwork and actual photographs remain outstanding.
          </p>
          {coverage && (
            <p className="text-xs text-muted-foreground">
              Coverage: {coverage.all_categories_meet_minimum ? "every category has ≥4 designs" : "incomplete"}
              {coverage.professional_artwork_outstanding ? " · real artwork outstanding" : ""}
            </p>
          )}
          <Button variant="outline" disabled={seeding} onClick={seedDesigns}>Seed placeholder designs</Button>
        </div>

        {canDesign && <OrgImageSection w={w} organisationId={organisationId} />}

        <div className="space-y-2">
          <p className="text-sm font-medium">Existing awards ({defs.length})</p>
          {defs.length === 0 && <p className="text-sm text-muted-foreground">None yet.</p>}
          {defs.map((d) => (
            <div key={d.id} className="flex items-center justify-between gap-2 rounded border border-border p-2">
              <div>
                <span className="font-medium">{d.current_name}</span>
                {awardSpan(d) && <span className="ml-2 text-xs tabular-nums text-muted-foreground">{awardSpan(d)}</span>}
                {d.versions.length > 1 && (
                  <span className="ml-1 text-xs text-muted-foreground">({d.versions.length} versions)</span>
                )}
                {d.status === "retired" && <Badge variant="muted" className="ml-2">Retired</Badge>}
              </div>
              <div className="flex items-center gap-1">
                <AwardPhotoControl w={w} definitionId={d.id} hasPhoto={!!d.photo_media_asset_id}
                  canDesign={canDesign} onChanged={load} />
                <Button variant="ghost" onClick={() => setEditing(d)}>Edit</Button>
                <Button variant="ghost" onClick={() => setRenaming(d)}>Rename</Button>
                {d.status !== "retired" && (
                  <Button variant="ghost" onClick={() => setRetiring(d)}>Retire</Button>
                )}
              </div>
            </div>
          ))}
        </div>
      </div>

      {editing && (
        <EditAwardModal w={w} def={editing} reports={reports} canDesign={canDesign}
          onClose={() => setEditing(null)} onDone={() => { setEditing(null); load(); }} />
      )}
      {renaming && (
        <RenameModal w={w} def={renaming} onClose={() => setRenaming(null)}
          onDone={() => { setRenaming(null); load(); }} />
      )}
      {retiring && (
        <ConfirmDialog open title="Retire award"
          description={`Retire “${retiring.current_name}”? Its history is preserved; it can be reactivated.`}
          confirmLabel="Retire"
          onCancel={() => setRetiring(null)}
          onConfirm={async () => {
            try { await api.awardsRetireDefinition(w, retiring.id, {}); toast.success("Award retired"); }
            catch (e) { toast.error(msg(e)); }
            setRetiring(null); load();
          }} />
      )}
    </Modal>
  );
}

function awardSpan(d: AwardDefinition): string {
  const cv = d.versions.find((v) => v.status === "active") ?? d.versions[d.versions.length - 1];
  const from = cv?.effective_from_season;
  const to = cv?.effective_to_season;
  if (from && to) return `${from} – ${to}`;
  if (from) return `since ${from}`;
  if (to) return `until ${to}`;
  return "";
}

/** Organisation default trophy image — the club's house image, shown for any award or premiership
 *  that has no image of its own. (The club crest in the Trophy Room is the separate organisation logo.) */
function OrgImageSection({ w, organisationId }: { w: string; organisationId: string }) {
  const toast = useToast();
  const [assetId, setAssetId] = useState<string | null>(null);
  const [url, setUrl] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  const load = useCallback(() => {
    api.awardsOrgDefaultTrophy(w, organisationId)
      .then((r) => setAssetId(r.has_image ? r.asset_id : null))
      .catch(() => setAssetId(null));
  }, [w, organisationId]);
  useEffect(load, [load]);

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

  const onFile = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    setBusy(true);
    try { await api.awardsUploadOrgDefaultTrophy(w, organisationId, file); toast.success("Organisation image set"); load(); }
    catch (err) { toast.error(msg(err)); } finally { setBusy(false); }
  };
  const remove = async () => {
    setBusy(true);
    try { await api.awardsClearOrgDefaultTrophy(w, organisationId); toast.success("Organisation image removed"); load(); }
    catch (err) { toast.error(msg(err)); } finally { setBusy(false); }
  };

  return (
    <div className="rounded-lg border border-border p-3 space-y-2">
      <p className="text-sm font-medium">Organisation trophy image</p>
      <p className="text-xs text-muted-foreground">
        One house image for this club. Any award or premiership with no image of its own shows it, ahead of
        a placeholder. Award-specific and per-period images always take precedence.
      </p>
      <div className="flex items-center gap-2">
        <div className="h-12 w-12 shrink-0 overflow-hidden rounded bg-muted/30">
          {url
            ? <img src={url} alt="" className="h-full w-full object-cover" />
            : <div className="flex h-full w-full items-center justify-center text-[9px] text-muted-foreground">none</div>}
        </div>
        <input ref={inputRef} type="file" accept="image/*" className="hidden" onChange={onFile} />
        <Button variant="outline" disabled={busy} onClick={() => inputRef.current?.click()}>
          {assetId ? "Replace image" : "Upload image"}
        </Button>
        {assetId && <Button variant="ghost" disabled={busy} onClick={remove}>Remove</Button>}
      </div>
    </div>
  );
}

function PeriodStylesSection({ w, def }: { w: string; def: AwardDefinition }) {
  const toast = useToast();
  const org = def.organisation_id;
  const [pds, setPds] = useState<PeriodDesign[] | null>(null);
  const [urls, setUrls] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState<string | null>(null);
  const [addOpen, setAddOpen] = useState(false);
  const [pName, setPName] = useState("");
  const [pFrom, setPFrom] = useState("");
  const [pTo, setPTo] = useState("");
  const fileRefs = useRef<Record<string, HTMLInputElement | null>>({});

  const load = useCallback(() => {
    api.awardsPeriodDesigns(w, def.id, org).then(setPds).catch(() => setPds([]));
  }, [w, def.id, org]);
  useEffect(load, [load]);

  useEffect(() => {
    (pds ?? []).forEach((pd) => {
      if (pd.has_image && pd.asset && !urls[pd.asset.id]) {
        const aid = pd.asset.id;
        api.awardsDesignAssetImageUrl(w, aid).then((u) => { if (u) setUrls((prev) => ({ ...prev, [aid]: u })); }).catch(() => {});
      }
    });
  }, [pds, w, urls]);

  const upload = async (periodId: string, file: File) => {
    setBusy(periodId);
    try { await api.awardsUploadPeriodImage(w, def.id, periodId, file); toast.success("Image set for this period"); load(); }
    catch (e) { toast.error(msg(e)); } finally { setBusy(null); }
  };
  const clear = async (periodId: string) => {
    setBusy(periodId);
    try { await api.awardsClearPeriodImage(w, def.id, periodId); toast.success("Image removed"); load(); }
    catch (e) { toast.error(msg(e)); } finally { setBusy(null); }
  };
  const seed = async () => {
    try { await api.awardsSeedPeriods(w, org); toast.success("Default periods added"); load(); }
    catch (e) { toast.error(msg(e)); }
  };
  const addPeriod = async () => {
    if (!pName.trim()) return;
    try {
      await api.awardsCreatePeriod(w, { organisation_id: org, name: pName.trim(),
        start_year: pFrom ? Number(pFrom) : null, end_year: pTo ? Number(pTo) : null });
      setPName(""); setPFrom(""); setPTo(""); setAddOpen(false); toast.success("Period added"); load();
    } catch (e) { toast.error(msg(e)); }
  };
  const rangeLabel = (p: PeriodDesign["period"]) => `${p.start_year ?? "…"}–${p.end_year ?? "present"}`;

  return (
    <div className="rounded-lg border border-border p-3 space-y-2">
      <p className="text-sm font-medium">Trophy style by period</p>
      <p className="text-xs text-muted-foreground">
        Upload a different image per era; a winner's year shows the image for its period, and periods with
        no image fall back to the placeholder.
      </p>
      {pds === null ? (
        <p className="text-xs text-muted-foreground">Loading…</p>
      ) : pds.length === 0 ? (
        <Button variant="outline" onClick={seed}>Add the default periods</Button>
      ) : (
        <div className="space-y-1.5">
          {pds.map((pd) => (
            <div key={pd.period.id} className="flex items-center gap-2 rounded border border-border p-2">
              <div className="h-10 w-10 shrink-0 overflow-hidden rounded bg-muted/30">
                {pd.has_image && pd.asset && urls[pd.asset.id]
                  ? <img src={urls[pd.asset.id]} alt="" className="h-full w-full object-cover" />
                  : <div className="flex h-full w-full items-center justify-center text-[9px] text-muted-foreground">placeholder</div>}
              </div>
              <div className="min-w-0 flex-1">
                <span className="text-sm font-medium">{pd.period.name}</span>
                <span className="ml-1 text-xs tabular-nums text-muted-foreground">{rangeLabel(pd.period)}</span>
              </div>
              <input ref={(el) => { fileRefs.current[pd.period.id] = el; }} type="file" accept="image/*" className="hidden"
                onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) upload(pd.period.id, f); }} />
              <Button variant="ghost" disabled={busy === pd.period.id}
                onClick={() => fileRefs.current[pd.period.id]?.click()}>
                {pd.has_image ? "Replace" : "Upload"}
              </Button>
              {pd.has_image && (
                <Button variant="ghost" disabled={busy === pd.period.id} onClick={() => clear(pd.period.id)}>Remove</Button>
              )}
            </div>
          ))}
        </div>
      )}
      {addOpen ? (
        <div className="space-y-2 rounded border border-border p-2">
          <Input placeholder="Period name, e.g. 1850–1900" value={pName} onChange={(e) => setPName(e.target.value)} />
          <div className="flex gap-2">
            <Input placeholder="From year" value={pFrom} onChange={(e) => setPFrom(e.target.value)} />
            <Input placeholder="To year (blank = open)" value={pTo} onChange={(e) => setPTo(e.target.value)} />
          </div>
          <div className="flex gap-2">
            <Button onClick={addPeriod} disabled={!pName.trim()}>Add period</Button>
            <Button variant="ghost" onClick={() => setAddOpen(false)}>Cancel</Button>
          </div>
        </div>
      ) : (
        pds !== null && pds.length > 0 && <Button variant="ghost" onClick={() => setAddOpen(true)}>+ Add a custom period</Button>
      )}
    </div>
  );
}

function EditAwardModal({ w, def, reports, canDesign, onClose, onDone }:
  { w: string; def: AwardDefinition; reports: SavedReportLite[]; canDesign: boolean;
    onClose: () => void; onDone: () => void }) {
  const toast = useToast();
  const cur = def.versions.find((v) => v.status === "active") ?? def.versions[def.versions.length - 1];
  const [criteria, setCriteria] = useState(cur?.qualification_criteria ?? "");
  const [sponsor, setSponsor] = useState(cur?.sponsor ?? "");
  const [fromSeason, setFromSeason] = useState(cur?.effective_from_season ?? "");
  const [toSeason, setToSeason] = useState(cur?.effective_to_season ?? "");
  const [current, setCurrent] = useState(!cur?.effective_to_season);
  const [gradeScope, setGradeScope] = useState(cur?.applicable_grade_scope ?? "");
  const [reportId, setReportId] = useState(cur?.saved_report_id ?? "");
  const [classification, setClassification] = useState(def.statistical_classification ?? "");
  const [kind, setKind] = useState(def.award_kind);
  const [busy, setBusy] = useState(false);
  const statistical = kind === "statistical" || kind === "hybrid";

  const save = async () => {
    if (!cur) { toast.error("This award has no version to edit"); return; }
    setBusy(true);
    try {
      await api.awardsCorrectVersion(w, cur.id, {
        qualification_criteria: criteria.trim() || undefined,
        sponsor: sponsor.trim() || undefined,
        effective_from_season: fromSeason.trim() || undefined,
        effective_to_season: current ? "" : (toSeason.trim() || ""),
        applicable_grade_scope: gradeScope.trim() || undefined,
        saved_report_id: statistical ? (reportId || undefined) : undefined,
        change_reason: "Award setup",
      });
      await api.awardsUpdateDefinition(w, def.id, {
        award_kind: kind,
        statistical_classification: classification.trim() || undefined,
      });
      toast.success("Award updated"); onDone();
    } catch (e) { toast.error(msg(e)); setBusy(false); }
  };

  return (
    <Modal open title={`Edit — ${def.current_name ?? "award"}`} onClose={onClose}>
      <div className="space-y-3">
        <Field label="Award type">
          <Select value={kind} onChange={(e) => setKind(e.target.value)}>
            {KINDS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </Select>
        </Field>
        <Field label="Criteria — how it's awarded">
          <Textarea value={criteria} onChange={(e) => setCriteria(e.target.value)} rows={2}
            placeholder="e.g. Highest batting average in home &amp; away matches, min 200 runs" />
        </Field>
        {statistical && (
          <p className="-mt-1 text-xs text-muted-foreground">
            This is a description only. To fill winners automatically, link a saved statistical report below
            — the typed criteria doesn't drive the calculation.
          </p>
        )}
        <div className="grid grid-cols-2 gap-2">
          <Field label="Sponsor (optional)">
            <Input value={sponsor} onChange={(e) => setSponsor(e.target.value)} /></Field>
          <Field label="First awarded (season)">
            <Input value={fromSeason} onChange={(e) => setFromSeason(e.target.value)} placeholder="e.g. 1950-51" /></Field>
        </div>
        <Field label="Last awarded (season)">
          <div className="flex items-center gap-2">
            <Input value={current ? "" : toSeason} disabled={current} placeholder="e.g. 1993-94"
              onChange={(e) => setToSeason(e.target.value)} />
            <label className="flex shrink-0 items-center gap-1 text-sm">
              <input type="checkbox" checked={current}
                onChange={(e) => { setCurrent(e.target.checked); if (e.target.checked) setToSeason(""); }} />
              Still current
            </label>
          </div>
        </Field>
        {statistical && (
          <Field label="Linked statistical report (drives Calculate winner)">
            <Select value={reportId} onChange={(e) => setReportId(e.target.value)}>
              <option value="">— none (determine manually) —</option>
              {reports.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
            </Select>
          </Field>
        )}
        {statistical && reports.length === 0 && (
          <p className="text-xs text-muted-foreground">
            No saved reports yet — build the ranking in Statistics (e.g. batting average, home &amp; away,
            min 200 runs), save it, then come back and link it here.
          </p>
        )}
        <div className="grid grid-cols-2 gap-2">
          <Field label="Statistical classification (optional)">
            <Input value={classification} onChange={(e) => setClassification(e.target.value)} /></Field>
          <Field label="Applies to grade (optional)">
            <Input value={gradeScope} onChange={(e) => setGradeScope(e.target.value)} placeholder="e.g. A Grade" /></Field>
        </div>
        {canDesign && <PeriodStylesSection w={w} def={def} />}
        <p className="text-xs text-muted-foreground">
          Edits the award's current era in place. To change the name for a new era, use Rename instead.
        </p>
        <div className="flex justify-end gap-2 pt-1">
          <Button variant="ghost" onClick={onClose}>Cancel</Button>
          <Button onClick={save} disabled={busy}>Save</Button>
        </div>
      </div>
    </Modal>
  );
}

function RenameModal({ w, def, onClose, onDone }:
  { w: string; def: AwardDefinition; onClose: () => void; onDone: () => void }) {
  const toast = useToast();
  const [name, setName] = useState("");
  const [fromSeason, setFromSeason] = useState("");
  const [mode, setMode] = useState<"rename" | "correction">("rename");
  const [busy, setBusy] = useState(false);
  const currentVersion = def.versions.find((v) => v.status === "active") ?? def.versions[def.versions.length - 1];

  const save = async () => {
    setBusy(true);
    try {
      if (mode === "correction" && currentVersion) {
        await api.awardsCorrectVersion(w, currentVersion.id, { official_name: name.trim() });
        toast.success("Name corrected in place");
      } else {
        await api.awardsAddVersion(w, def.id, {
          official_name: name.trim(), effective_from_season: fromSeason.trim() || undefined,
          change_type: "rename",
        });
        toast.success("Award renamed (new historical version)");
      }
      onDone();
    } catch (e) { toast.error(msg(e)); setBusy(false); }
  };

  return (
    <Modal open title={`Change “${def.current_name}”`} onClose={onClose}>
      <div className="space-y-3">
        <div className="flex flex-col gap-1 text-sm">
          <label className="flex items-center gap-2">
            <input type="radio" checked={mode === "rename"} onChange={() => setMode("rename")} />
            Rename — a new historical version (earlier winners keep the previous name)
          </label>
          <label className="flex items-center gap-2">
            <input type="radio" checked={mode === "correction"} onChange={() => setMode("correction")} />
            Correct the current name in place (spelling fix — no new version)
          </label>
        </div>
        <Input placeholder={mode === "rename" ? "New official name" : "Corrected name"} value={name}
          onChange={(e) => setName(e.target.value)} />
        {mode === "rename" && (
          <Input placeholder="Effective from season (e.g. 2015) — optional" value={fromSeason}
            onChange={(e) => setFromSeason(e.target.value)} />
        )}
        <Button disabled={busy || !name.trim()} onClick={save}>
          {mode === "rename" ? "Save new name" : "Save correction"}
        </Button>
      </div>
    </Modal>
  );
}

// --------------------------------------------------------------------------- Trophy detail (honour board)

// Chronological key for an honour-board row: its presentation year, or the start year of the season label.
const presChron = (p: AwardPresentation) =>
  p.presentation_year ?? (p.season_label ? parseInt(p.season_label.slice(0, 4), 10) || 0 : 0);

function TrophyDetailModal({ w, definitionId, canRecord, canApprove, canEdit, canHeritage, canDesign, onAddWinner, onClose }:
  { w: string; definitionId: string; canRecord: boolean; canApprove: boolean; canEdit: boolean;
    canHeritage: boolean; canDesign: boolean; onAddWinner: (id: string) => void; onClose: () => void }) {
  const toast = useToast();
  const [def, setDef] = useState<Awaited<ReturnType<typeof api.awardsDefinition>> | null>(null);
  const [season, setSeason] = useState("");
  const [seasons, setSeasons] = useState<string[]>([]);
  const [cands, setCands] = useState<Awaited<ReturnType<typeof api.awardsCalculateCandidates>> | null>(null);
  const [calcBusy, setCalcBusy] = useState(false);
  const [editing, setEditing] = useState<AwardPresentation | null>(null);
  const [removing, setRemoving] = useState<AwardPresentation | null>(null);
  const [editingAward, setEditingAward] = useState(false);
  const [reports, setReports] = useState<SavedReportLite[]>([]);
  useEffect(() => { api.listSavedReports(w).then(setReports).catch(() => setReports([])); }, [w]);

  const reload = useCallback(() => {
    api.awardsDefinition(w, definitionId).then(setDef).catch((e) => toast.error(msg(e)));
  }, [w, definitionId]);
  useEffect(reload, [reload]);

  // Seasons the winner can be calculated for (within the award's range), newest first — so a season is
  // picked from a list and the calculation is scoped to exactly that season.
  const statistical = def?.award_kind === "statistical" || def?.award_kind === "hybrid";
  useEffect(() => {
    if (!statistical) return;
    api.awardsSeasons(w, definitionId).then((r) => {
      setSeasons(r.seasons);
      setSeason((s) => s || r.seasons[0] || "");
    }).catch(() => setSeasons([]));
  }, [statistical, w, definitionId]);

  const calculate = async () => {
    setCalcBusy(true);
    try { setCands(await api.awardsCalculateCandidates(w, definitionId, { season_label: season || undefined })); }
    catch (e) { toast.error(msg(e)); } finally { setCalcBusy(false); }
  };
  const confirm = async (personId: string) => {
    try {
      await api.awardsConfirmCandidate(w, definitionId, { person_id: personId, season_label: season || undefined });
      toast.success("Winner confirmed"); setCands(null); reload();
    } catch (e) { toast.error(msg(e)); }
  };

  return (
    <Modal open title={def?.current_name ?? "Trophy"} onClose={onClose}>
      {!def ? <p className="text-sm text-muted-foreground">Loading…</p> : (
        <div className="space-y-4">
          {canEdit && (
            <div className="flex justify-end">
              <Button variant="outline" onClick={() => setEditingAward(true)}>Edit criteria &amp; setup</Button>
            </div>
          )}
          {def.versions.length > 1 && (
            <div>
              <p className="text-sm font-medium">Historical names</p>
              <ul className="mt-1 space-y-0.5 text-sm text-muted-foreground">
                {def.versions.map((v) => (
                  <li key={v.id}>
                    {v.official_name}
                    {v.effective_from_season || v.effective_to_season
                      ? ` (${v.effective_from_season ?? "?"}–${v.effective_to_season ?? "present"})` : ""}
                    {v.status === "active" && " — current"}
                  </li>
                ))}
              </ul>
            </div>
          )}
          <HeritageBlock w={w} definitionId={def.id}
            story={def.heritage} canHeritage={canHeritage} onSaved={reload} />

          {canRecord && (def.award_kind === "statistical" || def.award_kind === "hybrid") && (
            <div className="rounded-lg border border-border p-3 space-y-2">
              <p className="text-sm font-medium">Calculate winner for a season</p>
              {(() => {
                const cur = def.versions.find((v) => v.status === "active") ?? def.versions[def.versions.length - 1];
                const lr = reports.find((r) => r.id === cur?.saved_report_id);
                return (
                  <p className="text-xs text-muted-foreground">
                    Ranked from report: <span className="font-medium">{lr?.name
                      ?? "none linked — set one in “Edit criteria & setup”"}</span>
                  </p>
                );
              })()}
              <div className="flex gap-2">
                <Select value={season} onChange={(e) => setSeason(e.target.value)} className="flex-1">
                  {seasons.length === 0 && <option value="">No seasons in this award's range</option>}
                  {seasons.map((s) => <option key={s} value={s}>{s}</option>)}
                </Select>
                <Button variant="outline" disabled={calcBusy || !season} onClick={calculate}>Calculate</Button>
              </div>
              {cands && (
                <div className="space-y-1">
                  {cands.season_label && (
                    <p className="text-xs font-medium">Top candidates for {cands.season_label}</p>
                  )}
                  {cands.season_scoped === false && (
                    <p className="text-xs text-warning">This linked report isn't season-scoped, so the
                      result isn't limited to {cands.season_label ?? "the chosen season"} — link a
                      season-aware report before confirming.</p>
                  )}
                  {cands.message && <p className="text-xs text-warning">{cands.message}</p>}
                  {cands.note && <p className="text-[11px] text-muted-foreground">{cands.note}</p>}
                  {cands.candidates.map((c) => (
                    <div key={c.rank} className="flex items-center justify-between gap-2 text-sm">
                      <span>{c.rank}. {c.name ?? "—"} {c.value != null ? `(${String(c.value)})` : ""}
                        {!c.qualified && <span className="ml-1 text-xs text-warning">unqualified</span>}</span>
                      {canApprove && c.person_id && (
                        <Button variant="ghost" onClick={() => confirm(c.person_id!)}>Confirm as winner</Button>
                      )}
                    </div>
                  ))}
                  {cands.candidates.length === 0 && !cands.message && (
                    <p className="text-xs text-muted-foreground">No rows for {cands.season_label ?? "this season"} from
                      the linked report. Check that the right report is linked and that its filters/qualification
                      don't exclude this season (use “Edit criteria &amp; setup”).</p>
                  )}
                </div>
              )}
            </div>
          )}

          {canRecord && (def.award_kind === "statistical" || def.award_kind === "hybrid") && (
            <AllSeasonsPanel w={w} definitionId={def.id} canApprove={canApprove}
              onConfirmed={() => { setCands(null); reload(); }} />
          )}
          <div className="flex items-center justify-between">
            <p className="text-sm font-medium">Honour board ({def.presentations.length})</p>
            {canRecord && <Button onClick={() => onAddWinner(def.id)}>Add winner</Button>}
          </div>
          {def.presentations.length === 0 ? (
            <p className="text-sm text-muted-foreground">No recipients recorded yet.</p>
          ) : (
            <table className="w-full text-sm">
              <thead className="text-left text-muted-foreground">
                <tr><th className="py-1"></th><th>Year</th><th>Award name</th><th>Recipient(s)</th><th>Status</th>{canEdit && <th></th>}</tr>
              </thead>
              <tbody>
                {[...def.presentations].sort((a, b) => presChron(a) - presChron(b)).map((p) => (
                  <tr key={p.id} className="border-t border-border">
                    <td className="py-1"><WinTrophy w={w} trophy={p.trophy} size={26} /></td>
                    <td className="py-1">{p.presentation_year ?? p.season_label ?? "—"}</td>
                    <td>{p.version_name ?? def.current_name}</td>
                    <td>
                      {p.presentation_status === "presented"
                        ? (p.recipients.map((r) => r.name).filter(Boolean).join(" & ") || "—")
                        : <span className="text-muted-foreground">{p.presentation_status.replace("_", " ")}</span>}
                    </td>
                    <td><Badge variant={p.verification_status === "verified" ? "success" : "muted"}>
                      {p.verification_status}</Badge></td>
                    {canEdit && (
                      <td className="whitespace-nowrap text-right">
                        <Button variant="ghost" onClick={() => setEditing(p)}>Edit</Button>
                        <Button variant="ghost" onClick={() => setRemoving(p)}>Remove</Button>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {removing && (
            <ConfirmDialog open danger title="Remove winner"
              description={`Remove this ${removing.presentation_year ?? removing.season_label ?? ""} record? This withdraws the presentation — it is audited and an admin can re-add it.`}
              confirmLabel="Remove"
              onCancel={() => setRemoving(null)}
              onConfirm={async () => {
                try { await api.awardsWithdrawPresentation(w, removing.id); toast.success("Winner removed"); setRemoving(null); reload(); }
                catch (e) { toast.error(msg(e)); }
              }} />
          )}
          {editing && (
            <EditWinnerModal w={w} presentation={editing} versions={def.versions}
              onClose={() => setEditing(null)} onSaved={() => { setEditing(null); reload(); }} />
          )}
          {editingAward && (
            <EditAwardModal w={w} def={def} reports={reports} canDesign={canDesign}
              onClose={() => setEditingAward(false)}
              onDone={() => { setEditingAward(false); reload(); }} />
          )}
        </div>
      )}
    </Modal>
  );
}

/** Calculate suggested winners for every season of a statistical award at once, then confirm the chosen
 *  ones in a single batch. Seasons already recorded are shown but never re-recorded. */
function AllSeasonsPanel({ w, definitionId, canApprove, onConfirmed }:
  { w: string; definitionId: string; canApprove: boolean; onConfirmed: () => void }) {
  const toast = useToast();
  const [data, setData] = useState<Awaited<ReturnType<typeof api.awardsCalculateAllSeasons>> | null>(null);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [busy, setBusy] = useState(false);

  const run = async () => {
    setBusy(true);
    try {
      const res = await api.awardsCalculateAllSeasons(w, definitionId, {});
      setData(res);
      setSelected(new Set((res.seasons ?? [])
        .filter((s) => !s.already_recorded && s.top?.person_id)
        .map((s) => s.season_label)));
    } catch (e) { toast.error(msg(e)); } finally { setBusy(false); }
  };

  const toggle = (label: string) => setSelected((prev) => {
    const next = new Set(prev);
    next.has(label) ? next.delete(label) : next.add(label);
    return next;
  });

  const confirmSelected = async () => {
    if (!data) return;
    const selections = (data.seasons ?? [])
      .filter((s) => selected.has(s.season_label) && s.top?.person_id)
      .map((s) => ({ season_label: s.season_label, person_id: s.top!.person_id! }));
    if (selections.length === 0) { toast.error("No seasons selected"); return; }
    setBusy(true);
    try {
      const res = await api.awardsConfirmCandidatesBatch(w, definitionId, { selections });
      toast.success(`Recorded ${res.created_count} season${res.created_count === 1 ? "" : "s"}` +
        (res.skipped_count ? `, skipped ${res.skipped_count}` : ""));
      setData(null); setSelected(new Set()); onConfirmed();
    } catch (e) { toast.error(msg(e)); } finally { setBusy(false); }
  };

  const selectable = (data?.seasons ?? []).filter((s) => !s.already_recorded && s.top?.person_id);

  // Seasons that need a human's attention rather than a clean one-click confirm.
  type SeasonRow = NonNullable<typeof data>["seasons"][number];
  const flagOf = (s: SeasonRow): string | null => {
    if (s.already_recorded) {
      return s.top?.name && s.recorded_winners.length && !s.recorded_winners.includes(s.top.name)
        ? "Recorded winner differs from the data — review" : null;
    }
    if (!s.top || !s.top.person_id) return "No candidate — enter manually";
    if (s.top.qualified === false) return "Top candidate unqualified — review";
    return null;
  };
  const flaggedCount = (data?.seasons ?? []).filter((s) => flagOf(s)).length;

  return (
    <div className="rounded-lg border border-border p-3 space-y-2">
      <div className="flex items-center justify-between gap-2">
        <p className="text-sm font-medium">Calculate every season at once</p>
        <Button variant="outline" disabled={busy} onClick={run}>
          {data ? "Recalculate" : "Calculate all seasons"}
        </Button>
      </div>
      <p className="text-xs text-muted-foreground">
        Suggests a winner for each season in the award's range from its linked report. Nothing is official
        until you confirm; seasons already recorded are shown but never re-recorded.
      </p>
      {data && (
        <>
          {data.message && <p className="text-xs text-warning">{data.message}</p>}
          {data.note && <p className="text-[11px] text-muted-foreground">{data.note}</p>}
          {data.season_scoped === false && (
            <p className="text-xs text-warning">This report is not season-scoped — every season shows the
              same ranking. Link a season-aware report before confirming.</p>
          )}
          {flaggedCount > 0 && (
            <p className="text-xs text-warning">⚠ {flaggedCount} season{flaggedCount === 1 ? "" : "s"} need
              attention — flagged in the table below.</p>
          )}
          {(data.seasons ?? []).length === 0 && !data.message && (
            <p className="text-xs text-muted-foreground">No seasons found in this award's range.</p>
          )}
          {(data.seasons ?? []).length > 0 && (
            <table className="w-full text-sm">
              <thead className="text-left text-muted-foreground">
                <tr><th className="py-1 w-6"></th><th>Season</th><th>Suggested winner</th><th>Status</th></tr>
              </thead>
              <tbody>
                {data.seasons!.map((s) => {
                  const canPick = canApprove && !s.already_recorded && !!s.top?.person_id;
                  return (
                    <tr key={s.season_label} className="border-t border-border">
                      <td className="py-1">
                        {canPick && (
                          <input type="checkbox" checked={selected.has(s.season_label)}
                            onChange={() => toggle(s.season_label)} />
                        )}
                      </td>
                      <td className="py-1 tabular-nums">{s.season_label}</td>
                      <td>
                        {s.top
                          ? <>{s.top.name ?? "—"}{s.top.value != null ? ` (${String(s.top.value)})` : ""}
                              {s.top.qualified === false && <span className="ml-1 text-xs text-warning">unqualified</span>}</>
                          : <span className="text-muted-foreground">no candidate</span>}
                      </td>
                      <td>
                        {s.already_recorded
                          ? <Badge variant="success">Recorded{s.recorded_winners.length ? `: ${s.recorded_winners.join(", ")}` : ""}</Badge>
                          : <span className="text-xs text-muted-foreground">not recorded</span>}
                        {flagOf(s) && (
                          <span className="ml-2 inline-flex items-center gap-1 text-xs text-warning"
                            title={flagOf(s)!}>⚠ {flagOf(s)}</span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
          {canApprove && selectable.length > 0 && (
            <Button disabled={busy || selected.size === 0} onClick={confirmSelected}>
              Confirm {selected.size} selected season{selected.size === 1 ? "" : "s"}
            </Button>
          )}
        </>
      )}
    </div>
  );
}

function EditWinnerModal({ w, presentation, versions, onClose, onSaved }:
  { w: string; presentation: AwardPresentation; versions: AwardDefinition["versions"];
    onClose: () => void; onSaved: () => void }) {
  const toast = useToast();
  const p = presentation;
  const [year, setYear] = useState(p.presentation_year != null ? String(p.presentation_year) : "");
  const [seasonLabel, setSeasonLabel] = useState(p.season_label ?? "");
  const [datePrecision, setDatePrecision] = useState(p.date_precision || "year");
  const [detMethod, setDetMethod] = useState(p.determination_method || "committee");
  const [status, setStatus] = useState(p.presentation_status || "presented");
  const [verification, setVerification] = useState(p.verification_status || "unverified");
  const [citation, setCitation] = useState(p.citation ?? "");
  const [reason, setReason] = useState("");
  const [publicVisible, setPublicVisible] = useState(!!p.public_visible);
  const [versionId, setVersionId] = useState<string | undefined>(p.award_version_id ?? undefined);
  const [recipients, setRecipients] = useState<RecipientDraft[]>(
    p.recipients.length
      ? p.recipients.map((r) => ({
          person: r.person_id ? ({ id: r.person_id, display_name: r.name ?? "" } as Person) : null,
          recipient_type: r.recipient_type, role: r.role }))
      : [{ person: null, recipient_type: "player", role: "recipient" }]);
  const [busy, setBusy] = useState(false);
  const [seasonOptions, setSeasonOptions] = useState<string[]>([]);
  useEffect(() => { api.statsUsedSeasons(w).then(setSeasonOptions).catch(() => setSeasonOptions([])); }, [w]);
  const sortedSeasons = useMemo(() => [...seasonOptions].sort().reverse(), [seasonOptions]);
  const yearOptions = useMemo(() => {
    const starts = seasonOptions.map((s) => parseInt(s.slice(0, 4), 10)).filter((n) => !Number.isNaN(n));
    const max = new Date().getFullYear();
    const min = starts.length ? Math.min(...starts) : max - 50;
    const out: number[] = [];
    for (let y = max; y >= min; y--) out.push(y);
    return out;
  }, [seasonOptions]);
  const withPresented = status === "presented";

  const save = async () => {
    const payloadRecipients = withPresented
      ? recipients.filter((r) => r.person).map((r, i) => ({
          person_id: r.person!.id, recipient_type: r.recipient_type,
          role: i === 0 ? "recipient" : "joint_recipient", sort_order: i }))
      : [];
    if (withPresented && payloadRecipients.length === 0) { toast.error("Select at least one recipient"); return; }
    setBusy(true);
    try {
      await api.awardsUpdatePresentation(w, p.id, {
        award_version_id: versionId,
        recipients: payloadRecipients,
        presentation_year: year ? Number(year) : undefined,
        season_label: seasonLabel.trim() || undefined,
        date_precision: datePrecision,
        determination_method: detMethod,
        citation: citation.trim() || undefined,
        correction_reason: reason.trim() || undefined,
        verification_status: verification,
        public_visible: publicVisible,
        presentation_status: status,
      });
      toast.success("Winner updated"); onSaved(); onClose();
    } catch (e) { toast.error(msg(e)); setBusy(false); }
  };

  return (
    <Modal open title="Edit winner" onClose={onClose}>
      <div className="space-y-3">
        <div className="grid grid-cols-2 gap-2">
          <Field label="Presentation year">
            <Select value={year} onChange={(e) => setYear(e.target.value)}>
              <option value="">— none —</option>
              {yearOptions.map((y) => <option key={y} value={y}>{y}</option>)}
            </Select>
          </Field>
          <Field label="Season (optional)">
            <Select value={seasonLabel} onChange={(e) => setSeasonLabel(e.target.value)}>
              <option value="">— none —</option>
              {sortedSeasons.map((s) => <option key={s} value={s}>{s}</option>)}
            </Select>
          </Field>
        </div>
        {versions.length > 1 && (
          <Field label="Historical version (name for this year)">
            <Select value={versionId ?? ""} onChange={(e) => setVersionId(e.target.value || undefined)}>
              <option value="">— unset —</option>
              {versions.map((v) => <option key={v.id} value={v.id}>{v.official_name}</option>)}
            </Select>
          </Field>
        )}
        <Field label="Determination method">
          <Select value={detMethod} onChange={(e) => setDetMethod(e.target.value)}>
            {DET_METHODS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </Select>
        </Field>
        <Field label="Outcome">
          <Select value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="presented">Presented to a recipient</option>
            <option value="not_presented">Not presented this year</option>
            <option value="unknown_recipient">Recipient unknown</option>
            <option value="disputed">Disputed</option>
          </Select>
        </Field>
        {withPresented && (
          <div className="space-y-2">
            <p className="text-sm font-medium">Recipient(s)</p>
            {recipients.map((r, i) => (
              <RecipientRow key={i} w={w} draft={r} isFirst={i === 0}
                onChange={(d) => setRecipients((prev) => prev.map((x, j) => (j === i ? d : x)))}
                onRemove={recipients.length > 1 ? () => setRecipients((prev) => prev.filter((_, j) => j !== i)) : undefined} />
            ))}
            <Button variant="ghost"
              onClick={() => setRecipients((prev) => [...prev, { person: null, recipient_type: "player", role: "joint_recipient" }])}>
              + Add joint recipient
            </Button>
          </div>
        )}
        <div className="grid grid-cols-2 gap-2">
          <Field label="Date precision">
            <Select value={datePrecision} onChange={(e) => setDatePrecision(e.target.value)}>
              {DATE_PRECISION.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            </Select>
          </Field>
          <Field label="Verification">
            <Select value={verification} onChange={(e) => setVerification(e.target.value)}>
              {VERIFICATION.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            </Select>
          </Field>
        </div>
        <Field label="Citation (optional)">
          <Input value={citation} onChange={(e) => setCitation(e.target.value)} />
        </Field>
        <Field label="Reason for the correction (optional)">
          <Textarea value={reason} onChange={(e) => setReason(e.target.value)} rows={2} />
        </Field>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={publicVisible} onChange={(e) => setPublicVisible(e.target.checked)} />
          Eligible for public website (not published automatically)
        </label>
        <div className="flex justify-end gap-2 pt-1">
          <Button variant="ghost" onClick={onClose}>Cancel</Button>
          <Button onClick={save} disabled={busy}>Save changes</Button>
        </div>
      </div>
    </Modal>
  );
}

// --------------------------------------------------------------------------- Add Award Winner

interface RecipientDraft { person: Person | null; recipient_type: string; role: string; }

function AddAwardWinnerModal({ w, organisationId, preselectDefinitionId, onClose, onSaved }:
  { w: string; organisationId: string; preselectDefinitionId?: string; onClose: () => void;
    onSaved: () => void }) {
  const toast = useToast();
  const [defs, setDefs] = useState<AwardDefinition[]>([]);
  const [definitionId, setDefinitionId] = useState(preselectDefinitionId ?? "");
  const [year, setYear] = useState("");
  const [seasonLabel, setSeasonLabel] = useState("");
  const [datePrecision, setDatePrecision] = useState("year");
  const [detMethod, setDetMethod] = useState("committee");
  const [citation, setCitation] = useState("");
  const [reason, setReason] = useState("");
  const [verification, setVerification] = useState("unverified");
  const [publicVisible, setPublicVisible] = useState(false);
  const [status, setStatus] = useState("presented");
  const [recipients, setRecipients] = useState<RecipientDraft[]>([{ person: null, recipient_type: "player", role: "recipient" }]);
  const [versionId, setVersionId] = useState<string | undefined>();
  const [versionHint, setVersionHint] = useState<string | null>(null);
  const [needVersionChoice, setNeedVersionChoice] = useState(false);
  const [busy, setBusy] = useState(false);
  const [seasonOptions, setSeasonOptions] = useState<string[]>([]);

  useEffect(() => {
    api.awardsDefinitions(w, organisationId, false).then(setDefs).catch((e) => toast.error(msg(e)));
    api.statsUsedSeasons(w).then(setSeasonOptions).catch(() => setSeasonOptions([]));
  }, [w, organisationId]);

  // Seasons the club actually has (reused from the stats engine), newest first, plus a year range derived
  // from them — so the year/season fields are pickers rather than free text.
  const sortedSeasons = useMemo(() => [...seasonOptions].sort().reverse(), [seasonOptions]);
  const yearOptions = useMemo(() => {
    const starts = seasonOptions.map((s) => parseInt(s.slice(0, 4), 10)).filter((n) => !Number.isNaN(n));
    const max = new Date().getFullYear();
    const min = starts.length ? Math.min(...starts) : max - 50;
    const out: number[] = [];
    for (let y = max; y >= min; y--) out.push(y);
    return out;
  }, [seasonOptions]);

  const selectedDef = useMemo(() => defs.find((d) => d.id === definitionId), [defs, definitionId]);

  // Resolve the historically applicable version for the chosen year (Admin §7).
  useEffect(() => {
    setVersionId(undefined); setNeedVersionChoice(false); setVersionHint(null);
    if (!definitionId) return;
    const y = year ? Number(year) : undefined;
    api.awardsApplicableVersion(w, definitionId, { year: y, season: seasonLabel || undefined })
      .then((res) => {
        if (res.certain && res.version) {
          setVersionId(res.version.id);
          setVersionHint(`Applies as “${res.version.official_name}”.`);
        } else if (res.candidates.length > 1) {
          setNeedVersionChoice(true);
          setVersionHint("The applicable version is uncertain — choose one.");
        }
      }).catch(() => undefined);
  }, [w, definitionId, year, seasonLabel]);

  const withPresented = status === "presented";

  const save = async () => {
    if (!definitionId) { toast.error("Choose an award"); return; }
    const payloadRecipients = withPresented
      ? recipients.filter((r) => r.person).map((r, i) => ({
          person_id: r.person!.id, recipient_type: r.recipient_type,
          role: i === 0 ? "recipient" : "joint_recipient", sort_order: i,
        }))
      : [];
    if (withPresented && payloadRecipients.length === 0) { toast.error("Select at least one recipient"); return; }
    setBusy(true);
    try {
      await api.awardsCreatePresentation(w, {
        organisation_id: organisationId, award_definition_id: definitionId,
        award_version_id: versionId,
        recipients: payloadRecipients,
        presentation_year: year ? Number(year) : undefined,
        season_label: seasonLabel.trim() || undefined,
        date_precision: datePrecision,
        determination_method: detMethod,
        citation: citation.trim() || undefined,
        reason: reason.trim() || undefined,
        verification_status: verification,
        public_visible: publicVisible,
        presentation_status: status,
      });
      onSaved(); onClose();
    } catch (e) {
      const m = msg(e);
      if (m === "version_uncertain") { setNeedVersionChoice(true); setVersionHint("Choose the applicable version."); }
      else toast.error(m);
      setBusy(false);
    }
  };

  return (
    <Modal open title="Add Award Winner" onClose={onClose}>
      <div className="space-y-3">
        <Field label="Award">
          <Select value={definitionId} onChange={(e) => setDefinitionId(e.target.value)}>
            <option value="">Select an award…</option>
            {defs.map((d) => <option key={d.id} value={d.id}>{d.current_name}</option>)}
          </Select>
        </Field>

        <div className="grid grid-cols-2 gap-2">
          <Field label="Presentation year">
            <Select value={year} onChange={(e) => setYear(e.target.value)}>
              <option value="">— none —</option>
              {yearOptions.map((y) => <option key={y} value={y}>{y}</option>)}
            </Select>
          </Field>
          <Field label="Season (optional)">
            <Select value={seasonLabel} onChange={(e) => setSeasonLabel(e.target.value)}>
              <option value="">— none —</option>
              {sortedSeasons.map((s) => <option key={s} value={s}>{s}</option>)}
            </Select>
          </Field>
        </div>

        {versionHint && (
          <p className={`text-xs ${needVersionChoice ? "text-warning" : "text-muted-foreground"}`}>{versionHint}</p>
        )}
        {needVersionChoice && selectedDef && (
          <Field label="Applicable historical version">
            <Select value={versionId ?? ""} onChange={(e) => setVersionId(e.target.value || undefined)}>
              <option value="">Choose…</option>
              {selectedDef.versions.map((v) => <option key={v.id} value={v.id}>{v.official_name}</option>)}
            </Select>
          </Field>
        )}

        <Field label="Determination method">
          <Select value={detMethod} onChange={(e) => setDetMethod(e.target.value)}>
            {DET_METHODS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </Select>
        </Field>

        <Field label="Outcome">
          <Select value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="presented">Presented to a recipient</option>
            <option value="not_presented">Not presented this year</option>
            <option value="unknown_recipient">Recipient unknown</option>
            <option value="disputed">Disputed</option>
          </Select>
        </Field>

        {withPresented && (
          <div className="space-y-2">
            <p className="text-sm font-medium">Recipient(s)</p>
            {recipients.map((r, i) => (
              <RecipientRow key={i} w={w} draft={r} isFirst={i === 0}
                onChange={(d) => setRecipients((prev) => prev.map((x, j) => (j === i ? d : x)))}
                onRemove={recipients.length > 1 ? () => setRecipients((prev) => prev.filter((_, j) => j !== i)) : undefined} />
            ))}
            <Button variant="ghost"
              onClick={() => setRecipients((prev) => [...prev, { person: null, recipient_type: "player", role: "joint_recipient" }])}>
              + Add joint recipient
            </Button>
          </div>
        )}

        <div className="grid grid-cols-2 gap-2">
          <Field label="Date precision">
            <Select value={datePrecision} onChange={(e) => setDatePrecision(e.target.value)}>
              {DATE_PRECISION.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            </Select>
          </Field>
          <Field label="Verification">
            <Select value={verification} onChange={(e) => setVerification(e.target.value)}>
              {VERIFICATION.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            </Select>
          </Field>
        </div>

        <Field label="Citation (optional)">
          <Input value={citation} onChange={(e) => setCitation(e.target.value)} />
        </Field>
        <Field label="Reason / notes (optional)">
          <Textarea value={reason} onChange={(e) => setReason(e.target.value)} rows={2} />
        </Field>

        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={publicVisible} onChange={(e) => setPublicVisible(e.target.checked)} />
          Eligible for public website (not published automatically)
        </label>

        <div className="flex justify-end gap-2 pt-1">
          <Button variant="ghost" onClick={onClose}>Cancel</Button>
          <Button onClick={save} disabled={busy || !definitionId}>Record winner</Button>
        </div>
      </div>
    </Modal>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="block space-y-1">
      <span className="text-sm text-muted-foreground">{label}</span>
      {children}
    </label>
  );
}

function RecipientRow({ w, draft, isFirst, onChange, onRemove }:
  { w: string; draft: RecipientDraft; isFirst: boolean; onChange: (d: RecipientDraft) => void;
    onRemove?: () => void }) {
  const toast = useToast();
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<Person[]>([]);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    if (query.trim().length < 2) { setResults([]); return; }
    const t = setTimeout(() => {
      api.listPeople(w, { search: query.trim() })
        .then((rows) => setResults(rows.slice(0, 8))).catch(() => setResults([]));
    }, 200);
    return () => clearTimeout(t);
  }, [w, query]);

  const createPerson = async () => {
    if (query.trim().length < 2) return;
    try {
      const created = await api.createPerson(w, { display_name: query.trim() }) as { id: string; display_name: string };
      onChange({ ...draft, person: { id: created.id, display_name: created.display_name } as Person });
      setOpen(false); setQuery(""); toast.success("Person created");
    } catch (e) { toast.error(e instanceof ApiError ? e.message : String(e)); }
  };

  return (
    <div className="rounded border border-border p-2 space-y-2">
      <div className="flex items-center gap-2">
        {draft.person ? (
          <span className="flex-1 text-sm">{draft.person.display_name}</span>
        ) : (
          <div className="relative flex-1">
            <Input placeholder="Search person…" value={query}
              onFocus={() => setOpen(true)} onChange={(e) => { setQuery(e.target.value); setOpen(true); }} />
            {open && query.trim().length >= 2 && (
              <div className="absolute left-0 top-full z-30 mt-1 max-h-56 w-full overflow-auto rounded-md border border-border bg-surface shadow-lg">
                {results.map((p) => (
                  <button key={p.id} className="block w-full px-3 py-2 text-left text-sm hover:bg-muted/30"
                    onClick={() => { onChange({ ...draft, person: p }); setOpen(false); setQuery(""); }}>
                    {p.display_name}
                  </button>
                ))}
                <button className="block w-full border-t border-border px-3 py-2 text-left text-sm text-brand hover:bg-muted/30"
                  onClick={createPerson}>+ Create “{query.trim()}” as a new person</button>
              </div>
            )}
          </div>
        )}
        {draft.person && (
          <Button variant="ghost" onClick={() => onChange({ ...draft, person: null })}>Change</Button>
        )}
        {onRemove && <Button variant="ghost" onClick={onRemove}>Remove</Button>}
      </div>
      <Select value={draft.recipient_type} onChange={(e) => onChange({ ...draft, recipient_type: e.target.value })}>
        {RECIPIENT_TYPES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
      </Select>
      {!isFirst && <span className="text-xs text-muted-foreground">Joint recipient</span>}
    </div>
  );
}

// --------------------------------------------------------------------------- Integrate existing recognition

function IntegrateRecognitionModal({ w, organisationId, onClose }:
  { w: string; organisationId: string; onClose: () => void }) {
  const toast = useToast();
  const [rows, setRows] = useState<LinkableRecognition[]>([]);
  const [defs, setDefs] = useState<AwardDefinition[]>([]);
  const [choice, setChoice] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState<string | null>(null);

  const load = useCallback(() => {
    api.awardsLinkableRecognition(w, organisationId).then(setRows).catch((e) => toast.error(msg(e)));
    api.awardsDefinitions(w, organisationId, false).then(setDefs).catch(() => undefined);
  }, [w, organisationId]);
  useEffect(load, [load]);

  const link = async (r: LinkableRecognition) => {
    const defId = choice[r.id];
    if (!defId) { toast.error("Choose an award to link to"); return; }
    setBusy(r.id);
    try {
      const body = { award_definition_id: defId, organisation_id: r.organisation_id ?? organisationId };
      if (r.source === "honour") await api.awardsLinkHonour(w, r.id, body);
      else await api.awardsLinkRecognition(w, r.id, body);
      toast.success("Recognition integrated"); load();
    } catch (e) { toast.error(msg(e)); } finally { setBusy(null); }
  };

  return (
    <Modal open title="Integrate existing recognition" onClose={onClose}>
      <div className="space-y-3">
        <p className="text-sm text-muted-foreground">
          Link existing recognition records to a configured award — once, without re-entering them. The
          original record is preserved and is never marked verified automatically.
        </p>
        {rows.length === 0 ? (
          <p className="text-sm text-muted-foreground">No unlinked recognition records to integrate.</p>
        ) : rows.map((r) => (
          <div key={r.id} className="rounded border border-border p-2 space-y-2">
            <div className="text-sm">
              <span className="font-medium">{r.person ?? "Unknown recipient"}</span>
              {" — "}{r.title ?? r.recognition_type}
              {r.season_label ? ` (${r.season_label})` : ""}
              <Badge variant="muted" className="ml-2">{r.source}</Badge>
            </div>
            <div className="flex gap-2">
              <Select value={choice[r.id] ?? ""} onChange={(e) => setChoice((c) => ({ ...c, [r.id]: e.target.value }))}>
                <option value="">Link to award…</option>
                {defs.map((d) => <option key={d.id} value={d.id}>{d.current_name}</option>)}
              </Select>
              <Button disabled={busy === r.id || !choice[r.id]} onClick={() => link(r)}>Link</Button>
            </div>
          </div>
        ))}
      </div>
    </Modal>
  );
}

// --------------------------------------------------------------------------- Historical Award Entry (bulk)

interface BulkRow { award_definition_id: string; presentation_year: string; person_name: string;
  presentation_status: string; }
const EMPTY_ROW: BulkRow = { award_definition_id: "", presentation_year: "", person_name: "",
  presentation_status: "presented" };
const STATUS_BADGE: Record<string, "success" | "warning" | "muted" | "danger"> = {
  ok: "success", duplicate: "warning", needs_review: "warning", error: "danger",
};

function HistoricalEntryModal({ w, organisationId, onClose }:
  { w: string; organisationId: string; onClose: () => void }) {
  const toast = useToast();
  const [defs, setDefs] = useState<AwardDefinition[]>([]);
  const [rows, setRows] = useState<BulkRow[]>([{ ...EMPTY_ROW }, { ...EMPTY_ROW }, { ...EMPTY_ROW }]);
  const [preview, setPreview] = useState<{ index: number; status: string; message: string }[] | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.awardsDefinitions(w, organisationId, false).then(setDefs).catch((e) => toast.error(msg(e)));
  }, [w, organisationId]);

  const payload = () => rows
    .filter((r) => r.award_definition_id && (r.person_name.trim() || r.presentation_year || r.presentation_status !== "presented"))
    .map((r) => ({
      award_definition_id: r.award_definition_id,
      presentation_year: r.presentation_year ? Number(r.presentation_year) : undefined,
      person_name: r.presentation_status === "presented" ? (r.person_name.trim() || undefined) : undefined,
      presentation_status: r.presentation_status,
    }));

  const doPreview = async () => {
    setBusy(true);
    try { setPreview(await api.awardsHistoricalPreview(w, payload())); }
    catch (e) { toast.error(msg(e)); } finally { setBusy(false); }
  };
  const doCommit = async () => {
    setBusy(true);
    try {
      const res = await api.awardsHistoricalCommit(w, organisationId, payload());
      toast.success(`Recorded ${res.created_count}; skipped ${res.skipped.length}`);
      onClose();
    } catch (e) { toast.error(msg(e)); setBusy(false); }
  };

  const set = (i: number, patch: Partial<BulkRow>) =>
    setRows((prev) => prev.map((r, j) => (j === i ? { ...r, ...patch } : r)));

  return (
    <Modal open title="Historical Award Entry" onClose={onClose}>
      <div className="space-y-3">
        <p className="text-sm text-muted-foreground">
          Enter an honour board across seasons. Preview checks each row for duplicates and unresolved
          recipients before anything is saved.
        </p>
        <div className="space-y-2">
          {rows.map((r, i) => {
            const pv = preview?.find((p) => p.index === i);
            return (
              <div key={i} className="grid grid-cols-[1fr_5rem_1fr_7rem] items-center gap-2">
                <Select value={r.award_definition_id} onChange={(e) => set(i, { award_definition_id: e.target.value })}>
                  <option value="">Award…</option>
                  {defs.map((d) => <option key={d.id} value={d.id}>{d.current_name}</option>)}
                </Select>
                <Input placeholder="Year" value={r.presentation_year}
                  onChange={(e) => set(i, { presentation_year: e.target.value })} />
                <Input placeholder="Recipient" value={r.person_name}
                  disabled={r.presentation_status !== "presented"}
                  onChange={(e) => set(i, { person_name: e.target.value })} />
                <Select value={r.presentation_status} onChange={(e) => set(i, { presentation_status: e.target.value })}>
                  <option value="presented">Presented</option>
                  <option value="unknown_recipient">Unknown</option>
                  <option value="not_presented">Not presented</option>
                  <option value="disputed">Disputed</option>
                </Select>
                {pv && (
                  <div className="col-span-4 -mt-1 text-xs">
                    <Badge variant={STATUS_BADGE[pv.status] ?? "muted"}>{pv.status}</Badge>
                    <span className="ml-2 text-muted-foreground">{pv.message}</span>
                  </div>
                )}
              </div>
            );
          })}
        </div>
        <Button variant="ghost" onClick={() => setRows((p) => [...p, { ...EMPTY_ROW }])}>+ Add row</Button>
        <div className="flex justify-end gap-2 pt-1">
          <Button variant="outline" disabled={busy} onClick={doPreview}>Preview</Button>
          <Button disabled={busy} onClick={doCommit}>Commit</Button>
        </div>
      </div>
    </Modal>
  );
}

// --------------------------------------------------------------------------- Public export preview

function PublicExportModal({ w, organisationId, onClose }:
  { w: string; organisationId: string; onClose: () => void }) {
  const toast = useToast();
  const [data, setData] = useState<Awaited<ReturnType<typeof api.awardsPublicExport>> | null>(null);
  useEffect(() => {
    api.awardsPublicExport(w, organisationId).then(setData).catch((e) => toast.error(msg(e)));
  }, [w, organisationId]);
  return (
    <Modal open title="Public export preview" onClose={onClose}>
      {!data ? <p className="text-sm text-muted-foreground">Loading…</p> : (
        <div className="space-y-2 text-sm">
          <p className="text-xs text-muted-foreground">{data.note}</p>
          <p>{data.trophy_count} award{data.trophy_count === 1 ? "" : "s"} with public winners ·
            {" "}{data.premiership_count} premierships eligible for publishing.</p>
          {data.trophy_count === 0 && (
            <p className="text-xs text-warning">
              Nothing is marked public yet — set “Eligible for public website” on award winners first.
            </p>
          )}
          <ul className="space-y-1">
            {data.trophies.map((t, i) => (
              <li key={i} className="border-b border-border py-1">
                <span className="font-medium">{t.current_name}</span>
                <span className="ml-2 text-xs text-muted-foreground">{t.honour_board.length} public winner(s)</span>
              </li>
            ))}
          </ul>
          <p className="text-[11px] text-muted-foreground">Publishing to the website is a separate, manually-approved
            step — nothing is published from here.</p>
        </div>
      )}
    </Modal>
  );
}

// --------------------------------------------------------------------------- Heritage story

function HeritageBlock({ w, definitionId, story, canHeritage, onSaved }:
  { w: string; definitionId: string;
    story: { brief_story: string | null; extended_story: string | null; commemorated_person: string | null;
      relationship_type: string | null } | null; canHeritage: boolean; onSaved: () => void }) {
  const toast = useToast();
  const [editing, setEditing] = useState(false);
  const [brief, setBrief] = useState(story?.brief_story ?? "");
  const [extended, setExtended] = useState(story?.extended_story ?? "");
  const [busy, setBusy] = useState(false);

  const save = async () => {
    setBusy(true);
    try {
      await api.awardsPutStory(w, definitionId, { brief_story: brief || undefined, extended_story: extended || undefined });
      toast.success("Heritage story saved"); setEditing(false); onSaved();
    } catch (e) { toast.error(e instanceof ApiError ? e.message : String(e)); } finally { setBusy(false); }
  };

  const hasStory = story && (story.brief_story || story.extended_story || story.commemorated_person);
  if (!hasStory && !canHeritage) return null;
  return (
    <div className="rounded-lg border border-border p-3 space-y-2">
      <div className="flex items-center justify-between">
        <p className="text-sm font-medium">The Story Behind the Trophy</p>
        {canHeritage && !editing && <Button variant="ghost" onClick={() => setEditing(true)}>Edit</Button>}
      </div>
      {editing ? (
        <div className="space-y-2">
          <Input placeholder="Brief (cabinet caption)" value={brief} onChange={(e) => setBrief(e.target.value)} />
          <Textarea placeholder="Extended story" rows={3} value={extended} onChange={(e) => setExtended(e.target.value)} />
          <p className="text-[11px] text-muted-foreground">Saved as a draft (unverified). Do not record unknown facts.</p>
          <div className="flex gap-2">
            <Button variant="ghost" onClick={() => setEditing(false)}>Cancel</Button>
            <Button disabled={busy} onClick={save}>Save</Button>
          </div>
        </div>
      ) : hasStory ? (
        <div className="text-sm text-muted-foreground">
          {story?.commemorated_person && (
            <p className="text-xs">In honour of <span className="font-medium">{story.commemorated_person}</span></p>
          )}
          {story?.brief_story && <p>{story.brief_story}</p>}
          {story?.extended_story && <p className="mt-1 text-xs">{story.extended_story}</p>}
        </div>
      ) : (
        <p className="text-xs text-muted-foreground">No story recorded.</p>
      )}
    </div>
  );
}

// --------------------------------------------------------------------------- Viewing modes

function OrgViewPanel({ w, organisationId, mode, includePredecessors }:
  { w: string; organisationId: string; mode: string; includePredecessors: boolean }) {
  const [data, setData] = useState<Awaited<ReturnType<typeof api.awardsView>> | null>(null);
  useEffect(() => {
    setData(null);
    api.awardsView(w, organisationId, mode, includePredecessors).then(setData).catch(() => setData(null));
  }, [w, organisationId, mode, includePredecessors]);
  if (!data) return <p className="text-sm text-muted-foreground">Loading…</p>;
  if (mode === "most_decorated" || mode === "player") {
    if (!data.rows?.length) return <p className="text-sm text-muted-foreground">No recipients recorded.</p>;
    return (
      <ol className="space-y-1 text-sm">
        {data.rows.map((r, i) => (
          <li key={r.person_id} className="flex justify-between border-b border-border py-1">
            <span>{i + 1}. {r.name}</span><Badge variant="muted">{r.awards} award{r.awards === 1 ? "" : "s"}</Badge>
          </li>
        ))}
      </ol>
    );
  }
  if (mode === "season") {
    if (!data.seasons?.length) return <p className="text-sm text-muted-foreground">No seasons recorded.</p>;
    return (
      <div className="space-y-2 text-sm">
        {[...data.seasons].sort((a, b) => a.season.localeCompare(b.season)).map((s) => (
          <div key={s.season} className="border-b border-border pb-1">
            <p className="font-medium">{s.season}</p>
            {s.winners.map((wn, i) => (
              <p key={i} className="text-xs text-muted-foreground">{wn.award_name} — {wn.recipients.filter(Boolean).join(" & ") || "—"}</p>
            ))}
          </div>
        ))}
      </div>
    );
  }
  if (!data.events?.length) return <p className="text-sm text-muted-foreground">No events recorded.</p>;
  return (
    <ul className="space-y-1 text-sm">
      {data.events.map((e, i) => (
        <li key={i} className="flex gap-2 border-b border-border py-1">
          <span className="w-12 text-muted-foreground">{e.presentation_year ?? e.season_label ?? "—"}</span>
          <span>{e.award_name} — {e.recipients.filter(Boolean).join(" & ") || "—"}</span>
        </li>
      ))}
    </ul>
  );
}

// --------------------------------------------------------------------------- Premiership Cabinet

// --------------------------------------------------------------------------- Trophy Room (showcase view)
// The wood/velvet/glass case, shelves, nameplates and hero trophy live in the shared ./TrophyShelf kit
// so the Organisation and Player cabinets read identically.

/** The club's crest (its organisation logo) above a Trophy Room shelf. Renders nothing if the club has
 *  no logo set — the crest is the organisation logo, distinct from the default trophy image. */
function RoomCrest({ w, orgId }: { w: string; orgId: string }) {
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    let active = true;
    let created: string | null = null;
    api.orgLogoObjectUrl(w, orgId).then((u) => {
      if (!active) { if (u) URL.revokeObjectURL(u); return; }
      created = u; setUrl(u);
    }).catch(() => {});
    return () => { active = false; if (created) URL.revokeObjectURL(created); };
  }, [w, orgId]);
  if (!url) return null;
  return (
    <img src={url} alt="" style={{
      width: 56, height: 56, marginTop: 10, objectFit: "contain", borderRadius: "50%",
      background: "radial-gradient(circle at 50% 38%,#fbf0cf,#d9b968 70%,#9d7a1d)", padding: 4,
      boxShadow: "0 3px 7px rgba(0,0,0,.55), inset 0 0 0 2px rgba(201,166,74,.7)",
    }} />
  );
}

function RoomPennant({ season, grade, team }: { season: string | null; grade: string | null; team: string }) {
  const initials = team.split(/\s+/).filter(Boolean).map((x) => x[0]).join("").slice(0, 4).toUpperCase() || "—";
  const uid = useId().replace(/:/g, "");
  return (
    <svg width="80" height="140" viewBox="0 0 84 150" aria-hidden="true"
      style={{ filter: "drop-shadow(0 8px 10px rgba(0,0,0,.5))", maxWidth: "100%", height: "auto" }}>
      <defs>
        <linearGradient id={`pen${uid}`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#1c3a63" /><stop offset="1" stopColor="#0d1b36" />
        </linearGradient>
      </defs>
      {/* swallowtail: a notch cut into the hanging edge */}
      <path d="M8 6 H76 L76 112 L42 96 L8 112 Z" fill={`url(#pen${uid})`} stroke="#e3c15c" strokeWidth="2" />
      <path d="M14 13 H70 L70 100 L42 88 L14 100 Z" fill="none" stroke="#e3c15c" strokeWidth="1" opacity=".45" />
      <path d="M12 9 V104" stroke="#fff" strokeWidth="2" opacity=".12" />
      <text x="42" y="37" textAnchor="middle" fontFamily="Georgia,serif" fontSize="15" fontWeight="700" fill="#e3c15c">{initials}</text>
      <text x="42" y="57" textAnchor="middle" fontFamily="sans-serif" fontSize="12" fill="#f4ead0">{season ?? ""}</text>
      <text x="42" y="74" textAnchor="middle" fontFamily="sans-serif" fontSize="10" fill="#cdb98a">{grade ?? ""}</text>
      <text x="42" y="91" textAnchor="middle" fontFamily="Georgia,serif" fontSize="8.5" letterSpacing="1.2" fill="#e3c15c">PREMIERS</text>
    </svg>
  );
}

function TrophyRoomView({ w, organisationId, organisationName, trophies, onOpen }:
  { w: string; organisationId: string; organisationName?: string; trophies: CabinetTrophy[] | null;
    onOpen: (id: string) => void }) {
  const [prem, setPrem] = useState<Awaited<ReturnType<typeof api.awardsPremiershipCabinet>> | null>(null);
  useEffect(() => {
    api.awardsPremiershipCabinet(w, organisationId).then(setPrem).catch(() => setPrem(null));
  }, [w, organisationId]);

  const { hero, shelves } = useMemo(() => {
    const list = trophies ?? [];
    const own = list.filter((t) => !t.is_predecessor);
    const ownAwards = own.filter((t) => t.award_kind !== "service");       // trophies & statistical
    const ownMembership = own.filter((t) => t.award_kind === "service");   // Life / Honorary Member
    // The headline trophy: the own-club award with the most recipients, featured at the top.
    const heroPick = ownAwards.length
      ? [...ownAwards].sort((a, b) => (b.presentation_count - a.presentation_count)
        || (a.current_name ?? "").localeCompare(b.current_name ?? ""))[0]
      : undefined;
    const predMap = new Map<string, CabinetTrophy[]>();
    for (const t of list.filter((t) => t.is_predecessor)) {
      const k = t.organisation_name ?? "Predecessor club";
      if (!predMap.has(k)) predMap.set(k, []);
      predMap.get(k)!.push(t);
    }
    const out: { key: string; title: string; orgId?: string; items: CabinetTrophy[] }[] = [];
    const clubAwards = ownAwards.filter((t) => t.id !== heroPick?.id);
    if (clubAwards.length) out.push({ key: "club", title: "Club Awards", orgId: organisationId, items: clubAwards });
    for (const [, items] of predMap) out.push({ key: items[0]?.organisation_id ?? items[0]?.id ?? "pred",
      title: items[0]?.organisation_name ?? "Predecessor club", orgId: items[0]?.organisation_id, items });
    if (ownMembership.length) out.push({ key: "membership", title: "Club Membership", items: ownMembership });
    return { hero: heroPick, shelves: out };
  }, [trophies, organisationId]);

  if (trophies === null) return <p className="text-sm text-muted-foreground">Loading…</p>;
  if (trophies.length === 0) return <p className="text-sm text-muted-foreground">No awards to display yet.</p>;

  return (
    <TrophyCase title="The Trophy Cabinet"
      caption="Tap any trophy for its honour board. Trophies show their uploaded photo where one exists, otherwise a placeholder.">
      {hero && (
        <>
          <HeroTrophy thumb={<TrophyThumb w={w} t={hero} size={140} />}
            name={hero.current_name ?? hero.code}
            sub={`${hero.presentation_count} recipient${hero.presentation_count === 1 ? "" : "s"}`}
            onClick={() => onOpen(hero.id)} />
          <ShelfBoard />
        </>
      )}
      {shelves.map((sh) => (
        <div key={sh.key}>
          <div style={{ display: "flex", flexDirection: "column", alignItems: "center" }}>
            {sh.orgId && <RoomCrest w={w} orgId={sh.orgId} />}
            <RoomPlate>{sh.title}</RoomPlate>
          </div>
          <ShelfRow>
            {sh.items.map((t) => (
              <ShelfTrophy key={t.id} thumb={<TrophyThumb w={w} t={t} size={60} />}
                name={t.current_name ?? t.code}
                sub={`${t.presentation_count} winner${t.presentation_count === 1 ? "" : "s"}`}
                onClick={() => onOpen(t.id)} />
            ))}
          </ShelfRow>
          <ShelfBoard />
        </div>
      ))}

      {prem && prem.premiership_count > 0 && (
        <div>
          <RoomPlate>Premiership Pennants</RoomPlate>
          <div style={{
            display: "grid", gap: 12, justifyItems: "center", padding: "6px 4px 0",
            gridTemplateColumns: "repeat(auto-fit,minmax(72px,1fr))",
          }}>
            {[...prem.premierships].sort((a, b) => (a.season_label ?? "").localeCompare(b.season_label ?? "")).map((p) => (
              <RoomPennant key={p.id} season={p.season_label} grade={p.grade_name}
                team={p.winning_teams[0] ?? organisationName ?? ""} />
            ))}
          </div>
          <ShelfBoard />
        </div>
      )}
    </TrophyCase>
  );
}

function PremiershipCabinetSection({ w, organisationId, canDesign }:
  { w: string; organisationId: string; canDesign: boolean }) {
  const toast = useToast();
  const [data, setData] = useState<Awaited<ReturnType<typeof api.awardsPremiershipGroups>> | null>(null);
  const [urls, setUrls] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState<string | null>(null);
  const fileRefs = useRef<Record<string, HTMLInputElement | null>>({});

  const load = useCallback(() => {
    api.awardsPremiershipGroups(w, organisationId).then(setData).catch(() => setData(null));
  }, [w, organisationId]);
  useEffect(load, [load]);

  useEffect(() => {
    (data?.groups ?? []).forEach((g) => {
      if (g.has_image && g.style_asset && !urls[g.style_asset.id]) {
        const aid = g.style_asset.id;
        api.awardsDesignAssetImageUrl(w, aid).then((u) => { if (u) setUrls((p) => ({ ...p, [aid]: u })); }).catch(() => {});
      }
    });
  }, [data, w, urls]);

  if (!data || data.premiership_count === 0) return null;

  const keyOf = (g: PremiershipGroup) => `${g.competition_id ?? "-"}|${g.grade_id ?? "-"}`;
  const scopeOf = (g: PremiershipGroup) => ({ competition_id: g.competition_id, grade_id: g.grade_id });
  const upload = async (g: PremiershipGroup, file: File) => {
    const k = keyOf(g); setBusy(k);
    try { await api.awardsUploadPremiershipStyle(w, organisationId, scopeOf(g), file); toast.success("Premiership image set"); load(); }
    catch (e) { toast.error(msg(e)); } finally { setBusy(null); }
  };
  const clear = async (g: PremiershipGroup) => {
    const k = keyOf(g); setBusy(k);
    try { await api.awardsClearPremiershipStyle(w, organisationId, scopeOf(g)); toast.success("Image removed"); load(); }
    catch (e) { toast.error(msg(e)); } finally { setBusy(null); }
  };

  return (
    <div className="border-t border-border pt-3">
      <h3 className="text-sm font-semibold">Premiership Cabinet</h3>
      <p className="text-xs text-muted-foreground">
        {data.premiership_count} premiership{data.premiership_count === 1 ? "" : "s"}, grouped by competition &amp; grade.
      </p>
      <div className="mt-2 grid gap-2 sm:grid-cols-2">
        {data.groups.map((g) => {
          const k = keyOf(g);
          return (
            <div key={k} className="rounded-lg border border-border bg-surface p-3">
              <div className="flex items-start gap-3">
                <div className="h-11 w-11 shrink-0 overflow-hidden rounded bg-muted/30">
                  {g.has_image && g.style_asset && urls[g.style_asset.id]
                    ? <img src={urls[g.style_asset.id]} alt="" className="h-full w-full object-cover" />
                    : <div className="flex h-full w-full items-center justify-center">
                        <TrophyGraphic shape="pennant" material="felt" size={40} /></div>}
                </div>
                <div className="min-w-0 flex-1">
                  <span className="text-sm font-medium">
                    {[g.competition_name, g.grade_name].filter(Boolean).join(" · ") || "Premierships"}
                  </span>
                  <p className="text-xs text-muted-foreground">{g.count} premiership{g.count === 1 ? "" : "s"}</p>
                </div>
                {canDesign && (
                  <div className="flex shrink-0 flex-col items-end gap-1">
                    <input ref={(el) => { fileRefs.current[k] = el; }} type="file" accept="image/*" className="hidden"
                      onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) upload(g, f); }} />
                    <Button variant="ghost" disabled={busy === k} onClick={() => fileRefs.current[k]?.click()}>
                      {g.has_image ? "Replace" : "Image"}
                    </Button>
                    {g.has_image && <Button variant="ghost" disabled={busy === k} onClick={() => clear(g)}>Remove</Button>}
                  </div>
                )}
              </div>
              <div className="mt-2 flex flex-wrap gap-1">
                {[...g.seasons].sort((a, b) => (a.season_label ?? "").localeCompare(b.season_label ?? "")).map((s) => (
                  <Badge key={s.premiership_id} variant="muted">
                    {s.season_label ?? "?"}{s.shared ? " (shared)" : ""}
                  </Badge>
                ))}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

// --------------------------------------------------------------------------- Service & Leadership

const ROLE_ORDER: Record<string, number> = {
  President: 1, "Vice President": 2, Secretary: 3, Treasurer: 4,
  Captain: 5, "Vice Captain": 6, "Club Captain": 7, Coach: 8, Manager: 9,
};
const _startYear = (s: string | null | undefined): number => {
  const m = s ? s.match(/\d{4}/) : null;
  return m ? Number(m[0]) : 0;
};

/** Collapse a set of season labels into tidy ranges: consecutive seasons merge (2010-11 – 2016-17). */
function collapseSeasons(labels: (string | null)[]): string {
  const seen = new Set<string>();
  const items = labels
    .filter((s): s is string => !!s && !seen.has(s) && !!seen.add(s))
    .map((label) => ({ label, y: _startYear(label) }))
    .filter((x) => x.y > 0)
    .sort((a, b) => a.y - b.y);
  if (items.length === 0) return "";
  const ranges: string[] = [];
  let runStart = items[0];
  let prev = items[0];
  const flush = () => ranges.push(runStart.label === prev.label ? runStart.label : `${runStart.label} – ${prev.label}`);
  for (let i = 1; i < items.length; i++) {
    if (items[i].y === prev.y + 1) { prev = items[i]; continue; }
    flush();
    runStart = items[i];
    prev = items[i];
  }
  flush();
  return ranges.join(", ");
}

function ServiceLeadershipSection({ w, organisationId }: { w: string; organisationId: string }) {
  const [rows, setRows] = useState<ServiceLeadershipRow[]>([]);
  useEffect(() => {
    api.awardsServiceLeadership(w, { organisation_id: organisationId }).then(setRows).catch(() => setRows([]));
  }, [w, organisationId]);

  const byRole = useMemo(() => {
    const roles = new Map<string, Map<string, (string | null)[]>>();
    for (const r of rows) {
      if (!roles.has(r.role)) roles.set(r.role, new Map());
      const people = roles.get(r.role)!;
      if (!people.has(r.person)) people.set(r.person, []);
      people.get(r.person)!.push(r.season_label);
    }
    return [...roles.entries()]
      .sort((a, b) => (ROLE_ORDER[a[0]] ?? 50) - (ROLE_ORDER[b[0]] ?? 50) || a[0].localeCompare(b[0]))
      .map(([role, people]) => ({
        role,
        holders: [...people.entries()]
          .map(([person, seasons]) => ({
            person,
            seasons: collapseSeasons(seasons),
            latest: Math.max(...seasons.map(_startYear)),
          }))
          .sort((a, b) => b.latest - a.latest || a.person.localeCompare(b.person)),
      }));
  }, [rows]);

  if (rows.length === 0) return null;
  return (
    <div className="border-t border-border pt-3">
      <h3 className="text-sm font-semibold">Office Bearers &amp; Service</h3>
      <p className="text-xs text-muted-foreground">Appointed roles — recognised separately; never counted as award wins.</p>
      <div className="mt-3 grid gap-3 sm:grid-cols-2">
        {byRole.map(({ role, holders }) => (
          <div key={role} className="rounded-lg border border-border p-3">
            <p className="text-xs font-semibold uppercase tracking-wide text-brand">{role}</p>
            <ul className="mt-1.5 space-y-1">
              {holders.map((h) => (
                <li key={h.person} className="flex flex-wrap items-baseline justify-between gap-x-2 text-sm">
                  <span className="font-medium">{h.person}</span>
                  {h.seasons && <span className="text-xs tabular-nums text-muted-foreground">{h.seasons}</span>}
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
    </div>
  );
}
