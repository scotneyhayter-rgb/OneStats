/**
 * Typed client for the OneStats backend (the desktop-to-backend interface).
 * Base URL from VITE_ONESTATS_API_URL (default localhost:8000). The session token is held
 * in localStorage and sent as a Bearer header. No secrets beyond the session token.
 */

// The backend base URL is runtime-configurable (Phase 17): a saved override (standalone-local, or a
// shared server a client connects to) takes precedence over the build-time default. This lets one build
// serve the standalone, server and additional-client install paths without rebuilding.
const DEFAULT_BASE: string =
  import.meta.env.VITE_ONESTATS_API_URL ?? "http://localhost:8000";
const API_URL_KEY = "onestats.apiUrl";

export function getApiBase(): string {
  try {
    return (localStorage.getItem(API_URL_KEY) || "").trim() || DEFAULT_BASE;
  } catch {
    return DEFAULT_BASE;
  }
}
export function setApiBase(url: string | null): void {
  try {
    if (url && url.trim()) localStorage.setItem(API_URL_KEY, url.trim().replace(/\/+$/, ""));
    else localStorage.removeItem(API_URL_KEY);
  } catch {
    /* storage may be unavailable */
  }
}

const TOKEN_KEY = "onestats.session";

export function getToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}
export function setToken(token: string | null) {
  try {
    if (token) localStorage.setItem(TOKEN_KEY, token);
    else localStorage.removeItem(TOKEN_KEY);
  } catch {
    /* storage may be unavailable */
  }
}

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status?: number,
    readonly code?: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function request<T>(
  path: string,
  opts: { method?: string; body?: unknown; auth?: boolean; form?: FormData } = {},
): Promise<T> {
  const headers: Record<string, string> = {};
  if (opts.auth !== false) {
    const t = getToken();
    if (t) headers["Authorization"] = `Bearer ${t}`;
  }
  let body: BodyInit | undefined;
  if (opts.form) {
    body = opts.form;
  } else if (opts.body !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(opts.body);
  }
  let resp: Response;
  try {
    resp = await fetch(`${getApiBase()}${path}`, { method: opts.method ?? "GET", headers, body });
  } catch {
    throw new ApiError(`Cannot reach the OneStats backend at ${getApiBase()}. Is it running?`);
  }
  if (resp.status === 204) return undefined as T;
  let data: unknown = null;
  const text = await resp.text();
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = text;
    }
  }
  if (!resp.ok) {
    const err = (data as { error?: { code?: string; message?: string } })?.error;
    throw new ApiError(err?.message ?? `Request failed (${resp.status})`, resp.status, err?.code);
  }
  return data as T;
}

function qs(params: Record<string, string | number | boolean | undefined | null>): string {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== "") p.set(k, String(v));
  }
  const s = p.toString();
  return s ? `?${s}` : "";
}

// --- types ---
export interface User {
  id: string;
  username: string;
  display_name: string | null;
  is_super_admin: boolean;
  must_change_password?: boolean;
}
export interface ManagedUser {
  id: string;
  username: string;
  display_name: string | null;
  status: string;
  is_super_admin: boolean;
  must_change_password: boolean;
  last_login_at: string | null;
  created_at: string | null;
}
export interface WorkspaceMember {
  user_id: string;
  username: string;
  display_name: string | null;
  roles: string[];
}
export interface UserInvitation {
  id: string;
  user_id: string;
  username: string;
  status: string;
  expires_at: string | null;
}
export interface BattingSplit {
  label: string; matches: number; innings: number; runs: number; not_outs: number;
  average: number | null; high_score: string | null; fifties: number; hundreds: number;
}
export interface BowlingSplit {
  label: string; matches: number; overs: string; maidens: number; runs: number; wickets: number;
  average: number | null; economy: number | null; best: string | null;
}
export interface PlayerAnalysis {
  splits: Record<"opposition" | "ground" | "grade" | "format", { batting: BattingSplit[]; bowling: BowlingSplit[] }>;
  best_batting: { score: string; runs: number; opposition: string | null; ground: string | null; date: string | null; position: number | null }[];
  best_bowling: { figures: string; wickets: number; runs: number | null; opposition: string | null; ground: string | null; date: string | null }[];
  partnerships: { runs: number; unbroken: boolean; wicket: number | null; partner: string; opposition: string | null; ground: string | null; date: string | null }[];
  partnership_totals: { partner: string; runs: number; stands: number; matches: number; best: number; average: number | null }[];
  dismissals: { how_out: { type: string; count: number }[]; dismissed_by: { player: string; count: number }[] };
  scores: { innings: { date: string | null; runs: number; not_out: boolean }[]; frequency: { range: string; count: number }[] };
  spells: { innings: { date: string | null; wickets: number; runs: number | null }[]; frequency: { range: string; count: number }[] };
}
export interface PlayerFullProfile {
  person_id: string;
  detail: { batting_style: string | null; bowling_style: string | null; biography: string | null; is_wicketkeeper: boolean;
    numbers: string[]; leadership: { label: string; seasons: string[] }[]; recognition: { label: string; seasons: string[] }[] };
  span: {
    first: { date: string | null; opposition: string | null } | null;
    last: { date: string | null; opposition: string | null } | null;
  };
  career: {
    matches: number;
    batting: Record<string, number | null> & { highest_not_out?: boolean };
    bowling: Record<string, number | null> & { best_bowling?: { wickets: number; runs: number | null } | null };
    fielding: Record<string, number>;
    captaincy: Record<string, number>;
    derived_role: string | null;
    has_batting: boolean;
    has_bowling: boolean;
    has_captaincy: boolean;
    has_keeping: boolean;
  };
  seasons: Record<string, unknown>[];
  clubs: { team_id: string; team: string; org_id: string; club: string }[];
  records: { title: string; value: number | string | null; tied: boolean; known_minimum: boolean }[];
  season_leaderships: { title: string; season: string; value: number | null }[];
  grand_finals: {
    appearances: number;
    premierships: number;
    batting: Record<string, number | null>;
    bowling: Record<string, number | null>;
    fielding: Record<string, number>;
    captaincy: Record<string, number>;
    matches: Record<string, unknown>[];
    has_batting: boolean;
    has_bowling: boolean;
    has_captaincy: boolean;
  };
  milestones: { metrics: Record<string, { label: string; total: number; known_minimum: boolean;
    milestones: { threshold: number; state: string }[]; next: { threshold: number; to_go: number } | null }> };
  badges: { calculated: { label: string; category: string; source: string; state: string }[];
    awarded: { label: string; source: string; status?: string }[] };
  honours: Record<string, unknown>[];
}
export interface RecordHolder {
  player: string;
  subject_id: string;
  value: number | string;   // usually a count; some records (e.g. Best Bowling in a Match) are a "W-R" figure
  tied: boolean;
  known_minimum: boolean;
  club?: string | null;
}
export interface RecordCategory {
  title: string;
  metric: string;
  genre?: string;   // on-screen grouping: Batting, Partnerships, Bowling, Fielding & Wicketkeeping, …
  value: number | string | null;
  holder: RecordHolder | null;
  ties: { player: string; subject_id: string; club?: string | null }[];
  ranking: { rank: number; player: string; value: number | string; club?: string | null }[];
}
export interface StatColumn {
  key: string;
  label: string;
  align: "left" | "right" | "center";
  decimals: number | null;
}
export interface StatReport {
  report: string;
  title: string;
  columns: StatColumn[];
  rows: Record<string, unknown>[];
}
export interface DataQualityCheck {
  key: string;
  title: string;
  description: string;
  severity: "warning" | "info";
  count: number;
  sample: { match_id: string; match_date: string | null; detail: string }[];
}
export interface DataQualityScan {
  checks: DataQualityCheck[];
  total_issues: number;
  ok: boolean;
  note: string;
}
export interface ComparePlayer {
  person_id: string;
  name: string;
  batting: Record<string, number | null>;
  bowling: Record<string, number | null>;
  fielding: Record<string, number | null>;
  captaincy: Record<string, number | null>;
}
export interface PlayerComparison { players: ComparePlayer[] }
export interface H2HRecord {
  organisation_id: string; name: string;
  played: number; wins: number; losses: number; draws: number; ties: number; win_pct: number | null;
}
export interface HeadToHead {
  a: H2HRecord; b: H2HRecord;
  matches: { match_id: string; match_date: string | null; result_type: string | null; winner: "a" | "b" | null }[];
}
export interface CatalogueReport {
  id: string;
  name: string;
  category: string;
  description: string;
  filters: string[];
  qualification: string | null;
  limitations: string | null;
  split_default: string | null;
  csv: boolean;
  pdf: boolean;
}
export interface ReportCatalogue {
  categories: { category: string; reports: CatalogueReport[] }[];
  count: number;
}
export interface Publication {
  id: string;
  kind: string;
  report_id: string | null;
  person_id: string | null;
  title: string;
  filters?: Record<string, unknown>;
  slug: string;
  status: string;
  stale?: boolean;
  checksum?: string | null;
  snapshot_at?: string | null;
  public_path?: string;
  public_url?: string | null;
  json_path?: string;
  json_url?: string | null;
}
export interface GithubConnection {
  repo: string | null;
  branch: string;
  token_set: boolean;
}
export interface SkippedPublication {
  id: string;
  title: string;
  reason: string;
}
export interface GithubPublishResult {
  committed: boolean;
  commit: string;
  files: number;
  repo: string;
  branch: string;
  pages_url: string | null;
  refreshed: number;
  skipped: SkippedPublication[];
}
export interface RefreshResult {
  refreshed: number;
  skipped: SkippedPublication[];
}
/** Best-effort GitHub Pages deploy status for Live-✓ polling. `state` 'unknown' = can't tell (degrade
 *  to the time estimate). `built` means DEPLOYED at the origin — a CDN/browser-cache tail can remain. */
export interface PagesStatus {
  state: "building" | "built" | "errored" | "unknown";
  commit?: string | null;
  reason?: string;
}
export interface AskAnswer {
  question: string;
  matched: boolean;
  message?: string;
  confidence?: string;
  report_id?: string;
  report_name?: string;
  category?: string;
  interpretation?: string;
  scope?: string[];
  columns?: StatColumn[];
  rows?: Record<string, unknown>[];
  qualifications?: string[];
  answer_summary?: string | null;
  suggestions?: { id: string; name: string; category: string }[];
}
export interface CaptaincyCompareRow {
  subject_id: string;
  player: string;
  captained: number;
  wins: number;
  losses: number;
  draws: number;
  ties: number;
  no_results: number;
  win_pct: number | null;
  gf_captained: number;
  gf_wins: number;
  consecutive_wins: number;
}
export interface StatLadderRow {
  position: number;
  team_id: string;
  played: number;
  wins: number;
  losses: number;
  draws: number;
  ties: number;
  no_results: number;
  bonus: number;
  points: number;
}
export interface StatLadder {
  competition_id: string;
  scheme: Record<string, number>;
  standings: StatLadderRow[];
  note: string;
}
export interface WorkspaceDashboard {
  totals: {
    matches: number; players: number; approved_scorecards: number; seasons: number;
    competitions: number; organisations: number; media_assets: number;
  };
  attention: {
    scorecards_awaiting_approval: number; possible_duplicate_matches: number;
    research_conflicts: number; failed_autosync_jobs: number;
  };
  research: { projects_active: number; incomplete_scorecards: number; open_research_tasks: number; sources: number };
  recent_activity: { action: string; category: string; entity: string | null; at: string | null; actor: string | null }[];
  is_empty: boolean;
}
export interface PlatformOrgRow {
  workspace_id: string; name: string; short_name: string | null; type: string; status: string;
  matches: number; players: number; approved_scorecards: number; awaiting_approval: number;
  seasons: number; members: number;
}
export interface PlatformDashboard {
  summary: {
    workspaces: number; active_workspaces: number; users_total: number; users_active: number;
    super_admins: number; workspace_match_records: number; workspace_player_records: number;
    workspace_approved_scorecards: number; workspace_awaiting_approval: number;
  };
  totals_are_workspace_records: boolean;
  organisations: PlatformOrgRow[];
  system_health: {
    database_connected: boolean; active_sessions: number; super_admins: number;
    version?: string; env?: string; maintenance_mode?: boolean;
  };
  platform_activity: { action: string; actor: string | null; target_user_id: string | null; at: string | null }[];
  is_empty: boolean;
}
export interface MyTask {
  id: string;
  kind: "approval" | "draft" | "research";
  title: string;
  subtitle: string;
  priority: number;
  permission: string;
  link: string;
  at: string | null;
  self_submitted: boolean;
}
export interface WorkspaceTasks {
  tasks: MyTask[];
  counts: { approval: number; draft: number; research: number };
  total: number;
}
export interface Workspace {
  id: string;
  name: string;
  short_name: string | null;
  type: string;
  status: string;
  score_format?: string;   // Phase 7.7: 'au' (wickets/runs) | 'en' (runs/wickets)
  roles?: string[];
  /** The user's effective permission keys in THIS workspace (server-resolved; Super Admin gets
   * the full catalogue). The UI gates on these; the backend remains the real authority. */
  permissions?: string[];
}
export interface Draft {
  id: string;
  status: string;
  current_step: number;
  state: Record<string, unknown>;
  workspace_id: string | null;
}
export interface ColourResolved {
  background: string;
  foreground: string;
  contrast_ratio: number;
  meets_aa: boolean;
  meets_aa_large: boolean;
}

/** Stored workspace branding row (colours are #RRGGBB hex or null; theme_mode light|dark|system). */
export interface BrandingRecord {
  primary_colour: string | null;
  secondary_colour: string | null;
  third_colour: string | null;
  fourth_colour: string | null;
  accent_colour: string | null;
  theme_mode: string | null;
  logo_ref: string | null;
  tagline: string | null;
}
export interface BrandingResolved {
  theme_mode: string;
  colours: Record<string, ColourResolved>;
  warnings: string[];
}
export type BrandingUpdate = Partial<
  Pick<BrandingRecord, "primary_colour" | "secondary_colour" | "third_colour" | "fourth_colour" | "accent_colour" | "theme_mode" | "tagline">
>;
export interface BrandingResponse {
  branding: BrandingRecord | null;
  resolved: BrandingResolved;
  published: { theme_mode: string; colours: Record<string, ColourResolved>; logo_ref: string | null; tagline: string | null };
}

// --- Update system (version & compatibility) ---
export interface SchemaInfo {
  current_head: string | null;
  current_level: number | null;
  expected_head: string;
  expected_level: number;
  up_to_date: boolean;
  migration_pending: boolean;
}
export interface ServerCapability {
  server_version: string;
  api_version: number;
  channel: string;
  database: SchemaInfo;
  min_desktop_version: string;
  max_desktop_version: string | null;
  min_server_for_desktop: string;
  maintenance: { mode: boolean; message: string | null };
}
export interface CompatibilityResult {
  status: "ok" | "desktop_too_old" | "desktop_too_new" | "maintenance" | "unknown";
  can_operate: boolean;
  required_action: "update_desktop" | "update_server" | "wait" | "none";
  message: string;
  server_version: string;
  api_version: number;
}
export interface UpdateEvent {
  component: string;
  event: string;
  from_version: string | null;
  to_version: string | null;
  channel: string | null;
  outcome: string | null;
  actor: string | null;
  detail: Record<string, unknown> | null;
  at: string;
}
export interface BackupReadiness { destination: string; writable: boolean; free_bytes: number | null }
export interface BackupFile { file: string; size_bytes: number; created_at: string }
export interface PreCheckResult {
  ready: boolean;
  checks: { name: string; ok: boolean; critical: boolean; detail: string }[];
  backup: BackupReadiness;
  database: SchemaInfo;
}
export interface SystemUpdateStatus {
  server_version: string;
  api_version: number;
  channel: string;
  database: SchemaInfo;
  maintenance: { mode: boolean; message: string | null };
  backup: BackupReadiness;
  release_service: { configured: boolean; manifest_url: string | null };
  recent_events: UpdateEvent[];
  last_result: UpdateEvent | null;
}

// --- Phase 4 domain types ---
export interface NameHistory {
  id: string;
  name: string;
  valid_from: string | null;
  valid_to: string | null;
  note: string | null;
}
export interface SourceIdentity {
  id: string;
  source_system: string;
  source_ref: string;
  source_display_name: string | null;
}
export interface Organisation {
  id: string;
  name: string;
  short_name: string | null;
  kind: string;
  first_match_year?: number | null;   // span of recorded match history (null = no dated match on record)
  last_match_year?: number | null;
  is_historical: boolean;
  status: string;
  notes: string | null;
  merged_into_id: string | null;
  source_system: string | null;
  source_ref: string | null;
  logo_ref: string | null;
}
export interface OrganisationDetail extends Organisation {
  name_history: NameHistory[];
  source_identities: SourceIdentity[];
}
export interface DuplicateCandidate {
  organisation_id?: string;
  venue_id?: string;
  team_id?: string;
  competition_id?: string;
  name: string;
  evidence: string[];
  confidence: string;
}
export interface Venue {
  id: string;
  name: string;
  short_name: string | null;
  status: string;
  address: string | null;
  locality: string | null;
  region: string | null;
  country: string | null;
  postcode: string | null;
  latitude: number | null;
  longitude: number | null;
  notes: string | null;
  merged_into_id: string | null;
}
export interface Team {
  id: string;
  organisation_id: string;
  name: string;
  short_name: string | null;
  program: string;
  first_match_year?: number | null;   // span of recorded match history (null = no dated match on record)
  last_match_year?: number | null;
  is_historical: boolean;
  status: string;
  merged_into_id: string | null;
}
export interface MatchFormat {
  id: string;
  code: string;
  label: string;
  enabled: boolean;
  is_default: boolean;
  is_custom: boolean;
  sort_order: number;
}
export interface Competition {
  id: string;
  name: string;
  short_name: string | null;
  association_id: string | null;
  status: string;
  notes: string | null;
  season_model?: string;
}
export interface Division {
  id: string;
  name: string;
  status: string;
}
export interface Grade {
  id: string;
  competition_id: string;
  division_id: string | null;
  name: string;
  program: string | null;
  status: string;
}
export interface Season {
  id: string;
  label: string;
  start_date: string | null;
  end_date: string | null;
  status: string;
}
export interface CompetitionDetail extends Competition {
  name_history: NameHistory[];
  divisions: Division[];
  grades: Grade[];
  seasons: Season[];
}
export interface TeamGradeEntry {
  id: string;
  team_id: string;
  grade_id: string;
  season_id: string;
  notes: string | null;
}
export interface MatchClassification {
  id: string;
  key: string | null;
  label: string | null;
  is_final: boolean | null;
  status: string;
  unresolved_source_value: string | null;
}
export interface PlayingCondition {
  id: string;
  scope: string;
  competition_id: string | null;
  season_id: string | null;
  grade_id: string | null;
  match_id: string | null;
  overs_limit: number | null;
  max_players: number | null;
  balls_per_over: number | null;
  innings_per_side: number | null;
  format: string | null;
  points: Record<string, unknown> | null;
  extra: Record<string, unknown> | null;
  notes: string | null;
}
export interface ResolvedConditions {
  conditions: Record<string, unknown>;
  sources: Record<string, string | null>;
}
export interface OrgRelationship {
  id: string;
  from_org_id: string;
  to_org_id: string;
  rel_type: string;
  valid_from: string | null;
  valid_to: string | null;
  notes: string | null;
  evidence: string | null;
  is_void: boolean;
}
export interface TimelineEvent {
  kind: string;
  name?: string;
  rel_type?: string;
  from_org_id?: string;
  to_org_id?: string;
  valid_from: string | null;
  valid_to: string | null;
  note: string | null;
  evidence?: string | null;
  uncertain: boolean;
}
export interface OrgTimeline {
  organisation: Organisation;
  events: TimelineEvent[];
}

// --- Phase 5 (people) types ---
export interface Person {
  id: string;
  display_name: string;
  status: string;
  is_junior: boolean;
  privacy_protected: boolean;
  dob: string | null;
  dob_precision: string;
  notes: string | null;
  merged_into_id: string | null;
  protected_fields_hidden?: boolean;
}
export interface PersonDuplicateCandidate {
  person_id: string;
  display_name: string;
  evidence: string[];
  confidence: string;
}
export interface PersonMerge {
  id: string;
  canonical_person_id: string;
  merged_person_id: string;
  reason: string | null;
  evidence: string | null;
  is_undone: boolean;
}
export interface DuplicatePair {
  person_a_id: string;
  person_b_id: string;
  a_display_name: string | null;
  b_display_name: string | null;
  evidence: string[];
  confidence: "strong" | "medium" | "weak";
}
export interface ImportBatch {
  id: string;
  source_system: string;
  source_filename: string | null;
  status: string;
  counts: Record<string, number> | null;
  created_at?: string;
  promoted_at?: string | null;
}
export interface HowoutUnresolved {
  code: string;
  count: number;
  examples: { match_id?: number; innings_id?: number; batsman_id?: number; score?: number }[];
}
export interface CricketStatzImportResult {
  committed: boolean;
  batch_id?: string;
  staged: Record<string, number>;
  preview: { promotable_now: number; unresolved: number; matches_promotable: number; by_entity: Record<string, Record<string, number>> };
  howout_unresolved: HowoutUnresolved[];
  people: { detected?: { matched: number; possible_existing: number; new: number }; promoted?: { created: Record<string, number>; linked: Record<string, number> } };
  promoted?: { created: Record<string, number>; matched: Record<string, number>; status: string };
}
export interface AutoSyncDashboard {
  sources: number;
  pending_review: number;
  new_matches: number;
  possible_duplicates: number;
  updated_scorecards: number;
  jobs_running: number;
  jobs_failed: number;
  coverage: Record<string, number>;
  last_success_at: string | null;
}
export interface ResearchDashboard {
  projects_active: number;
  projects_total: number;
  sources_total: number;
  sources_recent: { id: string; title: string; source_type: string; created_at: string | null }[];
  matches_under_investigation: number;
  draft_scorecards: number;
  awaiting_verification: number;
  disputed: number;
  verified: number;
  conflicting_evidence: number;
  open_tasks: number;
  notes_total: number;
}
export interface ResearchProject {
  id: string;
  title: string;
  description: string | null;
  status: "active" | "paused" | "completed" | "archived";
  scope: Record<string, unknown> | null;
  owner: string | null;
  created_at: string;
  updated_at: string;
}
export interface ResearchSource {
  id: string;
  title: string;
  source_type: string;
  publication: string | null;
  author: string | null;
  publication_date: string | null;
  publication_date_precision: string;
  edition: string | null;
  page_ref: string | null;
  original_url: string | null;
  copyright_status: string | null;
  usage_restrictions: string | null;
  ocr_status: string;
  created_at: string;
}
export interface ResearchTask {
  id: string;
  title: string;
  description: string | null;
  status: "open" | "in_progress" | "resolved" | "dismissed";
  gap_kind: string | null;
  priority: number;
  assigned_to: string | null;
  project_id: string | null;
}
export interface ResearchMatchRow {
  match_id: string;
  match_date: string | null;
  date_precision: string;
  approval_status: string;
  round: string | null;
  result_type: string | null;
  sources: number;
}
export interface ResearchExtraction {
  id: string;
  source_id: string;
  page: number;
  method: string;
  ocr_text: string | null;
  corrected_text: string | null;
  confidence: number | null;
  status: string;
}
// --- Scorecard-from-clipping: a parsed DRAFT (nothing is created until the researcher confirms) ---
export interface ClippingPlayerCandidate { person_id: string; display_name: string; exact: boolean }
export interface ParsedBatter {
  position: number;
  name: string;
  runs: number | null;
  balls: number | null;
  dismissal_kind: string | null;
  dismissal_text: string | null;
  bowler_name: string | null;
  fielder_name: string | null;
  raw: string;
  candidates: ClippingPlayerCandidate[];
}
export interface ParsedBowler {
  position: number;
  name: string;
  overs_text: string | null;
  maidens: number | null;
  runs_conceded: number | null;
  wickets: number | null;
  raw: string;
  candidates: ClippingPlayerCandidate[];
}
export interface ParsedClipping {
  batters: ParsedBatter[];
  bowlers: ParsedBowler[];
  unparsed_lines: string[];
  disclaimer: string;
}
// --- Internet Research Engine ("Search the Internet") ---
export type ResearchJobStatus =
  | "pending" | "running" | "paused" | "succeeded" | "failed" | "cancelled" | "interrupted";
export interface ResearchJobProgress {
  phase?: string;
  sources_examined?: number;
  findings?: number;
  candidates_remaining?: number;
  queries?: number;
}
export interface ResearchJob {
  id: string;
  query: string;
  depth: "quick" | "standard" | "deep";
  status: ResearchJobStatus;
  context: Record<string, unknown> | null;
  progress: ResearchJobProgress | null;
  last_error: string | null;
  created_by: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  finding_counts: Record<string, number>;
}
export interface ResearchFinding {
  id: string;
  job_id: string;
  url: string;
  source_host: string | null;
  title: string | null;
  kind: string;
  classification: string;
  status: "pending_review" | "accepted" | "rejected" | "linked" | "superseded";
  confidence: number | null; // null = unknown (never zero)
  summary: string | null;
  extracted: Record<string, unknown> | null;
  raw_excerpt: string | null;
  retrieved_at: string | null;
  created_at: string;
}
export interface TimelineSeason {
  season_id: string;
  label: string;
  total_matches: number;
  verified_matches: number;
  disputed_matches: number;
  matches_without_result: number;
  coverage_class: string;
  computed_class: string;
  assessment_basis: string | null;
}
export interface ResearchTimeline {
  seasons: TimelineSeason[];
  methodology: { note: string };
}
export interface SeasonCompletenessRow {
  season_id: string;
  label: string;
  competition_id: string | null;
  start_date: string | null;
  end_date: string | null;
  known_matches: number;
  with_scorecard: number;
  missing_scorecards: number;
  verified_matches: number;
  missing_results: number;
  draft_matches: number;
  disputed_matches: number;
  scorecard_completeness_pct: number | null;
  verification_pct: number | null;
  fixture_coverage: "established" | "unknown";
  assessed_class: string | null;
  research_recorded: boolean;
  status: "verified" | "needs_attention" | "incomplete" | "not_researched" | "coverage_unknown" | "conflicting_evidence";
  issues: string[];
}
export interface SeasonCompleteness {
  seasons: SeasonCompletenessRow[];
  methodology: { note: string };
  statuses: string[];
}
export interface NewspaperArticle {
  id: string;
  heading: string;
  newspaper: string | null;
  date: string | null;
  page: string | null;
  snippet: string | null;
  url: string | null;
}
export interface NewspaperSearchResult {
  query: string;
  total: number;
  results: NewspaperArticle[];
  source: string;
}
export interface GapCategory {
  count: number;
  sample?: { match_id: string; match_date: string | null; round: string | null }[];
}
export type ResearchGaps = Record<string, GapCategory>;
export interface MediaProviderInfo {
  name: string;
  available: boolean;
  default: boolean;
  note: string | null;
}
export interface MediaAsset {
  id: string;
  storage_provider: "internal" | "onevault" | "external";
  storage_locator: string | null;
  original_filename: string | null;
  content_type: string | null;
  file_bytes: number | null;
  sha256: string | null;
  kind: string;
  title: string | null;
  description: string | null;
  copyright_status: string | null;
  licence: string | null;
  attribution: string | null;
  visibility: "private" | "workspace" | "publishable";
  publication_eligible: boolean;
  sensitive: boolean;
  junior_protected: boolean;
  thumbnail_ref: string | null;
  created_at: string;
}
export interface MediaVerifyReport {
  total: number;
  verified_ok: number;
  missing: string[];
  mismatch: string[];
  unverifiable: string[];
  ok: boolean;
}
export interface HeritageCollection {
  id: string;
  name: string;
  description: string | null;
  items: number;
}
export interface HeritageItem {
  id: string;
  media_asset_id: string | null;
  title: string | null;
  significance: string | null;
  description: string | null;
  display_order: number;
  publication_eligible: boolean;
}
export interface ResearchAlias {
  id: string;
  entity_type: string;
  entity_id: string | null;
  alias: string;
  alias_kind: string | null;
  language: string | null;
}
export interface ProvenanceClaim {
  id: string;
  match_id: string;
  field_path: string;
  source_id: string | null;
  claimed_value: string | null;
  normalised_value: string | null;
  status: "claimed" | "accepted" | "rejected" | "superseded";
  confidence: number | null;
  decision_note: string | null;
}
export interface AutoSyncConnector {
  connector_id: string;
  provider: string;
  status: string;
  access_method: string | null;
  countries: string[];
  formats: string[];
  coverage: string | null;
  auth_required: boolean;
  version: string;
  notes: string | null;
}
export interface SyncSource {
  id: string;
  connector_id: string;
  name: string;
  provider: string | null;
  access_method: string | null;
  reliability: string;
  enabled: boolean;
  last_success_at: string | null;
  auth_required: boolean;
}
export interface IntegrationField {
  key: string;
  label: string;
  default?: string | null;
  required: boolean;
}
export interface IntegrationProvider {
  id: string;
  name: string;
  testable: boolean;
  custom_url: boolean;
  notes: string | null;
  secret_fields: IntegrationField[];
  config_fields: IntegrationField[];
}
export interface IntegrationCredential {
  id: string;
  provider: string;
  label: string;
  enabled: boolean;
  status: string;
  config: Record<string, unknown>;
  has_secret: boolean;
  last_test_ok: boolean | null;
  last_test_at: string | null;
  last_test_message: string | null;
  last_success_at: string | null;
  created_at: string | null;
  // present only on a Test response
  test_ok?: boolean;
  test_message?: string;
}
export interface IntegrationAuditEntry {
  action: string;
  actor: string | null;
  provider: string | null;
  at: string | null;
}
export interface MemberPortalItem {
  title: string;
  kind: string;
  slug: string;
  status: string;
  public: boolean;
  stale: boolean;
  path: string | null;
  snapshot_at: string | null;
}
export interface MemberPortal {
  club: string;
  primary: string;
  items: MemberPortalItem[];
  public_count: number;
  member_only_count: number;
  workspace_id: string;
  ask: { enabled: boolean; endpoint: string | null };
}
export interface UploadSession {
  id: string;
  status: string;
  scope: Record<string, unknown>;
  upload_count: number;
  expires_at: string | null;
  created_at: string | null;
  last_used_at: string | null;
  active: boolean;
  // present only on create (returned once)
  token?: string;
  upload_path?: string;
}
export interface SyncJob {
  id: string;
  source_system: string;
  kind: string;
  status: string;
  attempts: number;
  last_error: string | null;
  created_at: string;
}
export interface DiscoveryItem {
  id: string;
  source_system: string;
  source_ref: string;
  kind: string;
  classification: string;
  status: string;
  confidence: number | null;
  match_id: string | null;
  candidate: Record<string, unknown> | null;
  proposed_changes: Record<string, unknown> | null;
}
export interface DiscoveryCoverage {
  id: string;
  scope_key: string;
  status: string;
  matches_found: number;
  searched_at: string | null;
}
export interface MatchSource {
  id: string;
  source_system: string;
  source_ref: string;
  edition: string | null;
  source_filename: string | null;
  source_sha256: string | null;
  recorded_fields: Record<string, unknown> | null;
  created_at: string;
}
export interface MatchSourceConflict {
  field: string;
  values: { source_system: string; source_ref: string; edition: string | null; value: unknown }[];
}
export interface GenericImportResult {
  format_id: string;
  display_name: string;
  batch_id: string;
  counts: Record<string, number>;
  source_system: string;
  committed: boolean;
  created?: Record<string, number>;
  matched?: Record<string, number>;
  status?: string;
}
export interface ImportRecord {
  id: string;
  entity_type: string;
  source_ref: string;
  raw: Record<string, unknown>;
  normalised: Record<string, unknown>;
  status: string;
  resolution: string | null;
  matched_canonical_id: string | null;
  issues: unknown;
}

// --- Phase 6 (matches & scorecards) types ---
export interface MatchTeam {
  id: string;
  team_id: string;
  is_home: boolean;
  captain_person_id: string | null;
  acting_captain_person_id: string | null;
  wicketkeeper_person_id: string | null;
  wicketkeeper2_person_id: string | null;
  bonus_points: number | null;
}
export interface MatchOfficial {
  id: string;
  match_id: string;
  person_id: string | null;
  person: string | null;
  role: string;
  sort_order: number | null;
  notes: string | null;
}
export interface Match {
  id: string;
  competition_id: string | null;
  grade_id: string | null;
  season_id: string | null;
  venue_id: string | null;
  match_date: string | null;
  date_precision: string;
  round: string | null;
  matchtype: string | null;
  format: string | null;
  status: string;
  classification: string;
  finals_stage: string | null;
  classification_verified: boolean;
  result_type: string | null;
  result_raw: string | null;
  result_source?: string | null;
  result_override_reason?: string | null;
  approval_status?: string;            // Phase 7.1: draft | awaiting_approval | approved | rejected
  approval_reason?: string | null;
  approved_at?: string | null;
  revised_since_approval?: boolean;
  won_by_team_id: string | null;
  margin_runs: number | null;
  margin_wickets: number | null;
  toss_winner_team_id: string | null;
  toss_decision: string | null;
  include_in_statistics: boolean;
  notes: string | null;
  source_system: string | null;
  source_ref: string | null;
  // present on list responses (from the match_team relationship); nullable until a side is set
  home_team_id?: string | null;
  away_team_id?: string | null;
}
export interface ComputedResult {
  status: string;  // sufficient | insufficient | requires_review
  result_type?: string | null;
  won_by_team_id?: string | null;
  margin_runs?: number | null;
  margin_wickets?: number | null;
  basis?: string;
  reason?: string;
}
export interface ValidationItem { scope: string; area: string; code: string }
export interface MatchDetail extends Match {
  teams: MatchTeam[];
  computed_result?: ComputedResult;   // Phase 7.3: result derived from the scorecard
  result_warnings?: string[];
  season_warnings?: string[];         // Phase 7.4
  validation?: ValidationItem[];      // Phase 7.1: aggregated advisory warnings
}
export interface Innings {
  id: string;
  match_id: string;
  inns_number: number;
  batting_team_id: string | null;
  bowling_team_id: string | null;
  status: string;
  byes: number | null;
  legbyes: number | null;
  wides: number | null;
  noballs: number | null;
  penalty: number | null;
  unassigned_wickets: number | null;
  official_total: number | null;
  official_wickets: number | null;
  override_reason: string | null;
  iresult_raw: string | null;
  iresult_status: string;
  notes: string | null;
}
export interface InningsTotals {
  innings_id: string;
  extras_total: number | null;
  batting_runs: number | null;
  bowling_conceded: number | null;
  derived_total: number | null;
  derived_wickets: number | null;
  official_total: number | null;
  official_wickets: number | null;
  overs_bowled: string | null;
  legal_balls: number | null;
  balls_per_over: number | null;
  run_rate: number | null;
}
export interface DismissalFielder {
  id: string;
  person_id: string;
  role: string;
}
export interface BattingEntry {
  id: string;
  innings_id: string;
  person_id: string | null;
  batting_position: number | null;
  runs: number | null;
  balls_faced: number | null;
  fours: number | null;
  sixes: number | null;
  minutes: number | null;
  dismissal_type: string | null;
  dismissal_source_code: string | null;
  bowler_person_id: string | null;
  fielder_person_id: string | null;
  notes: string | null;
  evidence: string | null;
}
export interface BowlingEntry {
  id: string;
  innings_id: string;
  person_id: string | null;
  bowling_order: number | null;
  overs_text: string | null;
  legal_balls: number | null;
  maidens: number | null;
  runs_conceded: number | null;
  wickets: number | null;
  wides: number | null;
  noballs: number | null;
  hat_tricks: number | null;
  bowling_type_raw: string | null;
  notes: string | null;
  evidence: string | null;
}
export interface FallOfWicket {
  id: string;
  innings_id: string;
  wicket_number: number | null;
  team_score: number | null;
  dismissed_person_id: string | null;
  not_out_person_id: string | null;
  batting_entry_id: string | null;
  overs_text: string | null;
  legal_balls: number | null;
  notes: string | null;
  evidence: string | null;
}
export interface Partnership {
  id: string;
  innings_id: string;
  wicket_number: number | null;
  runs: number | null;
  balls: number | null;
  player1_person_id: string | null;
  player2_person_id: string | null;
  unbroken: boolean | null;
  end_reason: string | null;
  origin: string; // calculated | manual | verified | unknown
  notes: string | null;
  evidence: string | null;
}
export interface Warnings {
  warnings: string[];
}

// --- International Men's Cricket: match-index register + scheduler (Update Management) ---
export type MatchIndexState = "expected" | "indexed" | "imported" | "complete" | "verified";
export type IntlFormat = "test" | "odi" | "t20i";
export interface MatchIndexFormatSummary {
  states: Record<MatchIndexState, number>;
  candidates: number;
  disputed: number;
  expected: number | null;   // null = unknown (never fabricated as zero)
  coverage_state: "unknown" | "searching" | "partial" | "reconciled" | "failed";
}
export type MatchIndexSummary = Record<IntlFormat, MatchIndexFormatSummary>;
export interface MatchIndexCoverage {
  format: string;
  period: string;
  coverage_state: string;
  expected_count: number | null;
  indexed_count: number;
  imported_count: number;
  verified_count: number;
}
export interface SchedulerTask {
  id: string;
  name: string;
  task_kind: string;
  enabled: boolean;
  paused: boolean;
  schedule_kind: "weekly" | "daily";
  timezone: string;
  day_of_week: number | null;   // 0=Mon..6=Sun (weekly only; null for daily)
  hour: number;
  minute: number;
  catch_up: boolean;
  next_run_at: string | null;
  last_run_at: string | null;
  last_status: string | null;
  last_error: string | null;
}
export interface SchedulerTaskRun {
  id: string;
  task_id: string;
  scheduled_for: string | null;   // the due instant — kept distinct from when it actually ran
  ran_at: string;
  was_catch_up: boolean;          // true = fired late after being missed (never claims it ran on time)
  status: "succeeded" | "failed" | "skipped" | "no_pipeline";
  detail: string | null;
  error: string | null;
  enqueued_job_id: string | null;
}
export interface SchedulerRunResult {
  task_id: string;
  status: string;
  was_catch_up: boolean;
  scheduled_for: string | null;
}
// Per-format international statistics (/intl-stats). Rows come from the shared stats engine, so the
// honesty flags (unknown-vs-zero) ride along: e.g. runs_known_minimum / balls_incomplete / economy_incomplete.
export interface IntlStatsMeta { formats: IntlFormat[]; disciplines: string[] }
export interface IntlBattingStat {
  subject_id: string; matches: number; innings: number; runs: number; not_outs: number;
  dismissed: number; balls: number; fours: number; sixes: number; boundaries: number;
  fifties: number; hundreds: number; ducks: number; highest_score: number; most_runs_in_match: number;
  average: number | null; strike_rate: number | null;
  balls_incomplete: boolean; runs_known_minimum: boolean; qualified?: boolean;
}
export interface IntlBowlingStat {
  subject_id: string; matches: number; innings: number; balls: number; overs: number; maidens: number;
  runs: number; wickets: number; five_wkt_innings: number; ten_wkt_match: number; best_match_wickets: number;
  average: number | null; economy: number | null; strike_rate: number | null;
  balls_incomplete: boolean; economy_incomplete: boolean; wickets_known_minimum: boolean; qualified?: boolean;
}
export interface IntlFieldingStat {
  subject_id: string; matches: number; catches: number; field_catches: number; keeper_catches: number;
  stumpings: number; run_outs: number; run_out_assists: number; run_out_involvements: number;
  keeper_dismissals: number;
}
export interface IntlCareer {
  person_id: string;
  formats: Record<IntlFormat, { batting: IntlBattingStat; bowling: IntlBowlingStat; fielding: IntlFieldingStat;
    participation: Record<string, number>; captaincy: Record<string, number> }>;
  all: { batting: IntlBattingStat; bowling: IntlBowlingStat; fielding: IntlFieldingStat;
    participation: Record<string, number>; captaincy: Record<string, number> };
}
/** A leaderboard row — shape depends on the discipline; the screen renders the columns it knows. */
export type IntlLeaderRow = Record<string, number | string | boolean | null>;

// --- Cricsheet import management ---
export type BackfillStatus = "pending" | "running" | "paused" | "completed" | "cancelled" | "failed";
export interface CricsheetBackfill {
  id: string;
  format: IntlFormat;
  status: BackfillStatus;
  total_seen: number;
  processed: number;
  imported: number;
  skipped: number;
  failed: number;
  last_ref: string | null;
  last_error: string | null;
  started_at: string | null;
  finished_at: string | null;
}
export interface CricsheetImportRow {
  source_ref: string;
  format: string | null;
  status: "awaiting_verification" | "skipped" | "failed";
  detail: string | null;
  match_id: string | null;
  content_sha256: string | null;
  source_url: string | null;
  updated_at: string;
}
export interface CricsheetSummary {
  imports: { awaiting_verification: number; skipped: number; failed: number; total: number };
  backfills: CricsheetBackfill[];
}
/** Pre-2005 reconstruction backfill state (Wikipedia season/series crawl -> unapproved drafts). */
export interface ReconstructionBackfill {
  id: string;
  format: IntlFormat;
  status: BackfillStatus;
  start_year: number;
  end_year: number;
  cursor_year: number;
  pages_crawled: number;
  boxes_seen: number;
  drafts_created: number;
  drafts_updated: number;
  reconciled: number;
  failed: number;
  last_page: string | null;
  last_error: string | null;
  started_at: string | null;
  finished_at: string | null;
}
/** Per-format coverage/gap counts. expected is null when unknown (never fabricated as zero). */
export interface IntlGapFormat {
  indexed: number;
  imported: number;
  missing: number;
  expected: number | null;
  coverage_state: string;
}
export interface IntlGapsResponse {
  gaps: Record<string, IntlGapFormat>;
  backfills: ReconstructionBackfill[];
}
export interface IdentityReviewRow {
  id: string;
  person_a_id: string;
  person_b_id: string;
  status: string;
  confidence: string | null;
  evidence: string | null;
  notes: string | null;
  created_at: string | null;
}

// --- Awards Centre & Trophy Cabinet (Phase 2) ---
export interface AwardVersion {
  id: string;
  award_definition_id: string;
  official_name: string;
  short_name: string | null;
  sponsor: string | null;
  determination_method: string | null;
  qualification_criteria: string | null;
  applicable_grade_scope: string | null;
  effective_from_season: string | null;
  effective_from_date: string | null;
  effective_to_season: string | null;
  effective_to_date: string | null;
  precision: string;
  status: string;
  sort_order: number | null;
  saved_report_id: string | null;
}
export interface SavedReportLite {
  id: string;
  name: string;
  report: string;
  shared: boolean;
}
export interface AwardDefinition {
  id: string;
  organisation_id: string;
  code: string;
  award_kind: string;
  statistical_classification: string | null;
  status: string;
  commenced_season: string | null;
  commenced_date: string | null;
  retired_season: string | null;
  notes: string | null;
  current_name: string | null;
  photo_media_asset_id?: string | null;
  versions: AwardVersion[];
}
export interface AwardRecipient {
  id?: string;
  person_id?: string | null;
  team_id?: string | null;
  organisation_id?: string | null;
  recipient_type: string;
  role: string;
  sort_order?: number | null;
  name?: string | null;
}
export interface AwardPresentation {
  id: string;
  organisation_id: string;
  award_definition_id: string;
  award_version_id: string | null;
  version_name?: string | null;
  season_label: string | null;
  presentation_year: number | null;
  presentation_date: string | null;
  date_precision: string;
  determination_method: string;
  reason: string | null;
  citation: string | null;
  statistical_achievement: string | null;
  presentation_status: string;
  verification_status: string;
  public_visible: boolean;
  notes: string | null;
  recipients: AwardRecipient[];
  trophy?: TrophyBadge;
}
export interface TrophyGraphicAsset {
  id?: string;
  award_category?: string;
  asset_kind: string;
  shape?: string | null;
  material?: string | null;
  svg_key?: string | null;
  label?: string;
  is_artwork_outstanding?: boolean;
  media_asset_id?: string | null;
}
export interface ResolvedDesign {
  asset: TrophyGraphicAsset | null;
  level: string;
  authenticity: string | null;
  svg_key?: string;
}
export interface CabinetTrophy {
  id: string;
  code: string;
  organisation_id: string;
  organisation_name?: string | null;
  is_predecessor?: boolean;
  design?: ResolvedDesign;
  has_photo?: boolean;
  award_kind: string;
  statistical_classification: string | null;
  status: string;
  current_name: string | null;
  historical_names: string[];
  renamed: boolean;
  version_count: number;
  presentation_count: number;
  latest: {
    presentation_year: number | null;
    season_label: string | null;
    version_name: string | null;
    presentation_status: string;
    recipients: (string | null)[];
  } | null;
}
export interface TrophyBadge {
  has_image: boolean;
  asset_id: string | null;
  photo_definition_id?: string | null;
  shape: string | null;
  material: string | null;
  outstanding: boolean;
}
export interface PersonCabinetEntry {
  presentation_id: string;
  award_definition_id: string;
  award_name: string | null;
  current_name: string | null;
  award_kind: string;
  organisation_id: string;
  organisation_name: string | null;
  presentation_year: number | null;
  season_label: string | null;
  presentation_status: string;
  verification_status: string;
  determination_method: string;
  citation: string | null;
  role: string;
  joint_with: (string | null)[];
  trophy?: TrophyBadge;
}
export interface PersonCabinet {
  total: number;
  by_kind: Record<string, number>;
  presentations: PersonCabinetEntry[];
}
export interface DesignPeriod {
  id: string;
  organisation_id: string;
  name: string;
  start_year: number | null;
  end_year: number | null;
  sort_order: number;
  source: string;
}
export interface PeriodDesign {
  period: DesignPeriod;
  asset: { id: string; asset_kind: string; label: string | null } | null;
  has_image: boolean;
}
export interface PremiershipGroup {
  competition_id: string | null;
  grade_id: string | null;
  competition_name: string | null;
  grade_name: string | null;
  count: number;
  seasons: { premiership_id: string; season_label: string | null; winning_teams: string[]; shared: boolean }[];
  style_asset: { id: string; asset_kind: string } | null;
  has_image: boolean;
}
export interface ApplicableVersion {
  version: AwardVersion | null;
  certain: boolean;
  candidates: AwardVersion[];
}
export interface LinkableRecognition {
  id: string;
  person_id: string | null;
  person: string | null;
  organisation_id: string | null;
  recognition_type: string | null;
  title: string | null;
  awarded_on: string | null;
  season_label: string | null;
  source: string;
  suggested_recipient_type: string;
}
export interface ServiceLeadershipRow {
  id: string;
  person_id: string;
  person: string;
  organisation_id: string | null;
  role: string;
  season_label: string | null;
  valid_from: string | null;
  valid_to: string | null;
  note: string | null;
}

export const api = {
  baseUrl: getApiBase(),
  health: () => request<{ status: string; version: string; env: string }>("/api/v1/health", { auth: false }),

  // auth / setup
  setupStatus: () => request<{ setup_required: boolean }>("/api/v1/setup/status", { auth: false }),
  createSuperAdmin: (username: string, password: string, setup_token: string) =>
    request<{ created: boolean }>("/api/v1/setup/super-admin", {
      method: "POST", auth: false, body: { username, password, setup_token },
    }),
  login: (username: string, password: string) =>
    request<{ token: string; expires_at: string; user: User }>("/api/v1/auth/login", {
      method: "POST", auth: false, body: { username, password },
    }),
  logout: () => request<void>("/api/v1/auth/logout", { method: "POST" }),
  me: () => request<User>("/api/v1/auth/me"),
  changePassword: (current_password: string, new_password: string) =>
    request<void>("/api/v1/auth/change-password", { method: "POST", body: { current_password, new_password } }),
  acceptInvitation: (token: string, new_password: string) =>
    request<{ user_id: string; username: string }>("/api/v1/invitations/accept", { method: "POST", auth: false, body: { token, new_password } }),
  // --- System Administration: user management (Super Admin) ---
  usersList: () => request<ManagedUser[]>("/api/v1/users"),
  userCreate: (body: { username: string; display_name?: string; is_super_admin?: boolean }) =>
    request<{ user_id: string; username: string; temp_password: string; temp_password_expires_at: string }>("/api/v1/users", { method: "POST", body }),
  userUpdate: (id: string, body: { display_name?: string; status?: string; is_super_admin?: boolean }) =>
    request<{ updated: boolean }>(`/api/v1/users/${id}`, { method: "PATCH", body }),
  userResetPassword: (id: string) =>
    request<{ user_id: string; temp_password: string; temp_password_expires_at: string }>(`/api/v1/users/${id}/reset-password`, { method: "POST" }),
  userAudit: (id: string) =>
    request<{ logins: { success: boolean; ip: string | null; at: string | null }[]; admin_events: { action: string; actor: string | null; at: string | null }[] }>(`/api/v1/users/${id}/audit`),
  userAssignWorkspaceRole: (id: string, workspace_id: string, role: string) =>
    request<{ granted: boolean }>(`/api/v1/users/${id}/workspace-roles`, { method: "POST", body: { workspace_id, role } }),
  userRevokeWorkspaceRole: (id: string, workspace_id: string, role: string) =>
    request<{ revoked: boolean }>(`/api/v1/users/${id}/workspace-roles`, { method: "DELETE", body: { workspace_id, role } }),
  workspaceMembers: (w: string) => request<WorkspaceMember[]>(`/api/v1/workspaces/${w}/members`),
  workspaceAddMember: (w: string, body: { user_id?: string; username?: string; role: string }) =>
    request<{ granted: boolean; user_id: string; role: string }>(`/api/v1/workspaces/${w}/members`, { method: "POST", body }),
  workspaceRevokeMember: (w: string, user_id: string, role: string) =>
    request<{ revoked: boolean }>(`/api/v1/workspaces/${w}/members`, { method: "DELETE", body: { user_id, role } }),
  invitationsList: () => request<UserInvitation[]>("/api/v1/invitations"),
  invitationCreate: (body: { username: string; display_name?: string; is_super_admin?: boolean }) =>
    request<{ invitation_id: string; user_id: string; username: string; token: string; expires_at: string }>("/api/v1/invitations", { method: "POST", body }),
  invitationRevoke: (id: string) =>
    request<{ revoked: boolean }>(`/api/v1/invitations/${id}/revoke`, { method: "POST" }),

  // platform ("All Workspaces") — Super Admin only
  platformDashboard: () => request<PlatformDashboard>("/api/v1/platform/dashboard"),

  // unified My Tasks (verification queue + Research Centre tasks), role-filtered server-side
  workspaceTasks: (w: string) => request<WorkspaceTasks>(`/api/v1/workspaces/${w}/tasks`),

  // per-user preferences (dashboard customisation, etc.) — scoped to the authenticated user
  getPreferences: (namespace: string, workspaceId?: string) =>
    request<{ namespace: string; workspace_id: string | null; prefs: Record<string, unknown> }>(
      `/api/v1/me/preferences/${namespace}${workspaceId ? `?workspace_id=${workspaceId}` : ""}`,
    ),
  putPreferences: (namespace: string, prefs: Record<string, unknown>, workspaceId?: string) =>
    request<{ namespace: string; workspace_id: string | null; prefs: Record<string, unknown> }>(
      `/api/v1/me/preferences/${namespace}`,
      { method: "PUT", body: { workspace_id: workspaceId ?? null, prefs } },
    ),

  // workspaces
  myWorkspaces: () => request<Workspace[]>("/api/v1/workspaces"),
  createWorkspace: (name: string, short_name: string, type: string) =>
    request<Workspace>("/api/v1/workspaces", { method: "POST", body: { name, short_name, type } }),
  updateWorkspace: (w: string, body: Record<string, unknown>) =>
    request<Workspace>(`/api/v1/workspaces/${w}`, { method: "PATCH", body }),
  // Super Admin only — permanently delete a workspace; requires the exact short name as confirmation
  deleteWorkspace: (w: string, confirm_short_name: string) =>
    request<{ deleted: boolean; name: string; short_name: string }>(
      `/api/v1/workspaces/${w}`, { method: "DELETE", body: { confirm_short_name } }),
  // --- Phase 7.8: official-statistics recalculation ---
  recalcStats: (w: string) =>
    request<{ matches: number; contributions: number }>(`/api/v1/workspaces/${w}/stats/recalc`, { method: "POST" }),
  officialPersonStats: (w: string, personId: string) =>
    request<Record<string, unknown>>(`/api/v1/workspaces/${w}/stats/people/${personId}`),
  // --- Phase 7.5: workspace-configurable match formats ---
  listMatchFormats: (w: string, opts: { enabled_only?: boolean } = {}) =>
    request<MatchFormat[]>(`/api/v1/workspaces/${w}/match-formats${qs(opts)}`),
  createMatchFormat: (w: string, label: string) =>
    request<MatchFormat>(`/api/v1/workspaces/${w}/match-formats`, { method: "POST", body: { label } }),
  updateMatchFormat: (w: string, id: string, body: { enabled?: boolean; is_default?: boolean }) =>
    request<MatchFormat>(`/api/v1/workspaces/${w}/match-formats/${id}`, { method: "PATCH", body }),

  // onboarding
  startDraft: (template?: string) =>
    request<Draft>("/api/v1/onboarding", { method: "POST", body: { template } }),
  getDraft: (id: string) => request<Draft>(`/api/v1/onboarding/${id}`),
  saveDraft: (id: string, state: Record<string, unknown>, current_step?: number) =>
    request<Draft>(`/api/v1/onboarding/${id}`, { method: "PATCH", body: { state, current_step } }),
  activateDraft: (id: string) =>
    request<{ activated: boolean; workspace_id: string }>(`/api/v1/onboarding/${id}/activate`, {
      method: "POST",
    }),

  // branding
  previewColours: (workspaceId: string, colours: Record<string, string>) =>
    request<{ colours: Record<string, ColourResolved>; warnings: string[] }>(
      `/api/v1/workspaces/${workspaceId}/branding/preview`, { method: "POST", body: { colours } },
    ),
  getBranding: (workspaceId: string) =>
    request<BrandingResponse>(`/api/v1/workspaces/${workspaceId}/branding`),
  setBranding: (workspaceId: string, body: BrandingUpdate) =>
    request<{ branding: BrandingRecord | null; resolved: BrandingResolved }>(
      `/api/v1/workspaces/${workspaceId}/branding`, { method: "PUT", body },
    ),
  resetBranding: (workspaceId: string) =>
    request<{ reset: boolean }>(`/api/v1/workspaces/${workspaceId}/branding/reset`, { method: "POST" }),
  uploadBrandingLogo: (workspaceId: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<{ logo_ref: string }>(`/api/v1/workspaces/${workspaceId}/branding/logo`, { method: "POST", form });
  },
  deleteBrandingLogo: (workspaceId: string) =>
    request<{ removed: boolean }>(`/api/v1/workspaces/${workspaceId}/branding/logo`, { method: "DELETE" }),
  brandingLogoObjectUrl: async (workspaceId: string): Promise<string | null> => {
    const headers: Record<string, string> = {};
    const t = getToken();
    if (t) headers["Authorization"] = `Bearer ${t}`;
    const resp = await fetch(`${getApiBase()}/api/v1/workspaces/${workspaceId}/branding/logo`, { headers });
    if (!resp.ok) return null;
    return URL.createObjectURL(await resp.blob());
  },

  // --- Update system (version & compatibility) ---
  capability: () => request<ServerCapability>("/api/v1/capability"),
  updatesCompatibility: (desktopVersion: string) =>
    request<CompatibilityResult>(`/api/v1/updates/compatibility?desktop_version=${encodeURIComponent(desktopVersion)}`),
  systemUpdateStatus: () => request<SystemUpdateStatus>("/api/v1/system/updates/status"),
  updatesHistory: (limit = 100) => request<{ events: UpdateEvent[] }>(`/api/v1/updates/history?limit=${limit}`),
  systemUpdatePreCheck: () => request<PreCheckResult>("/api/v1/system/updates/pre-check", { method: "POST" }),
  systemUpdateMaintenance: (on: boolean, message?: string) =>
    request<{ maintenance: { mode: boolean; message: string | null } }>(
      "/api/v1/system/updates/maintenance", { method: "POST", body: { on, message } }),
  systemUpdateCheck: () =>
    request<{ configured: boolean; manifest_url: string | null; channel: string; server_version: string; note: string | null }>(
      "/api/v1/system/updates/check", { method: "POST" }),
  systemListBackups: () => request<{ backups: BackupFile[] }>("/api/v1/system/updates/backups"),
  systemCreateBackup: () =>
    request<{ file: string; path: string; size_bytes: number; created_at: string; verified: boolean }>(
      "/api/v1/system/updates/backup", { method: "POST" }),

  // --- Workspace dashboard (home command centre) ---
  workspaceDashboard: (w: string) => request<WorkspaceDashboard>(`/api/v1/workspaces/${w}/dashboard`),

  // --- Phase 4: organisations ---
  listOrganisations: (w: string, opts: { include_merged?: boolean; kind?: string } = {}) =>
    request<Organisation[]>(`/api/v1/workspaces/${w}/organisations${qs(opts)}`),
  getOrganisation: (w: string, id: string) =>
    request<OrganisationDetail>(`/api/v1/workspaces/${w}/organisations/${id}`),
  createOrganisation: (w: string, body: Record<string, unknown>) =>
    request<Organisation>(`/api/v1/workspaces/${w}/organisations`, { method: "POST", body }),
  updateOrganisation: (w: string, id: string, body: Record<string, unknown>) =>
    request<Organisation>(`/api/v1/workspaces/${w}/organisations/${id}`, { method: "PATCH", body }),
  orgDuplicateCandidates: (w: string, id: string) =>
    request<DuplicateCandidate[]>(`/api/v1/workspaces/${w}/organisations/${id}/duplicate-candidates`),
  uploadOrgLogo: (w: string, id: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<{ logo_ref: string }>(`/api/v1/workspaces/${w}/organisations/${id}/logo`, { method: "POST", form });
  },
  deleteOrgLogo: (w: string, id: string) =>
    request<{ removed: boolean }>(`/api/v1/workspaces/${w}/organisations/${id}/logo`, { method: "DELETE" }),
  orgLogoObjectUrl: async (w: string, id: string): Promise<string | null> => {
    const headers: Record<string, string> = {};
    const t = getToken();
    if (t) headers["Authorization"] = `Bearer ${t}`;
    const resp = await fetch(`${getApiBase()}/api/v1/workspaces/${w}/organisations/${id}/logo`, { headers });
    if (!resp.ok) return null;
    return URL.createObjectURL(await resp.blob());
  },
  orgAssertDistinct: (w: string, body: { organisation_a_id: string; organisation_b_id: string; reason?: string }) =>
    request<{ assertion_id: string }>(`/api/v1/workspaces/${w}/organisations/assert-distinct`, { method: "POST", body }),
  orgMerge: (w: string, body: { canonical_organisation_id: string; merged_organisation_id: string; reason?: string }) =>
    request<Record<string, string>>(`/api/v1/workspaces/${w}/organisations/merge`, { method: "POST", body }),
  orgUndoMerge: (w: string, mergeId: string) =>
    request<Record<string, unknown>>(`/api/v1/workspaces/${w}/organisations/merges/${mergeId}/undo`, { method: "POST" }),
  addOrgName: (w: string, id: string, body: Record<string, unknown>) =>
    request<{ name_history_id: string }>(`/api/v1/workspaces/${w}/organisations/${id}/names`, { method: "POST", body }),
  addOrgSource: (w: string, id: string, body: Record<string, unknown>) =>
    request<Record<string, unknown>>(`/api/v1/workspaces/${w}/organisations/${id}/sources`, { method: "POST", body }),

  // --- Phase 4: venues ---
  listVenues: (w: string, opts: { include_merged?: boolean; search?: string } = {}) =>
    request<Venue[]>(`/api/v1/workspaces/${w}/venues${qs(opts)}`),
  getVenue: (w: string, id: string) =>
    request<Venue & { name_history: NameHistory[]; source_identities: SourceIdentity[] }>(
      `/api/v1/workspaces/${w}/venues/${id}`,
    ),
  createVenue: (w: string, body: Record<string, unknown>) =>
    request<Venue>(`/api/v1/workspaces/${w}/venues`, { method: "POST", body }),
  updateVenue: (w: string, id: string, body: Record<string, unknown>) =>
    request<Venue>(`/api/v1/workspaces/${w}/venues/${id}`, { method: "PATCH", body }),
  venueDuplicateCandidates: (w: string, id: string) =>
    request<DuplicateCandidate[]>(`/api/v1/workspaces/${w}/venues/${id}/duplicate-candidates`),
  venueMerge: (w: string, body: { canonical_venue_id: string; merged_venue_id: string; reason?: string }) =>
    request<Record<string, string>>(`/api/v1/workspaces/${w}/venues/merge`, { method: "POST", body }),
  venueAssertDistinct: (w: string, body: { venue_a_id: string; venue_b_id: string; reason?: string }) =>
    request<{ assertion_id: string }>(`/api/v1/workspaces/${w}/venues/assert-distinct`, { method: "POST", body }),

  // --- Phase 4: teams ---
  listTeams: (w: string, opts: { organisation_id?: string; program?: string; include_merged?: boolean; search?: string } = {}) =>
    request<Team[]>(`/api/v1/workspaces/${w}/teams${qs(opts)}`),
  getTeam: (w: string, id: string) =>
    request<Team & { name_history: NameHistory[]; source_identities: SourceIdentity[] }>(
      `/api/v1/workspaces/${w}/teams/${id}`,
    ),
  createTeam: (w: string, body: Record<string, unknown>) =>
    request<Team>(`/api/v1/workspaces/${w}/teams`, { method: "POST", body }),
  updateTeam: (w: string, id: string, body: Record<string, unknown>) =>
    request<Team>(`/api/v1/workspaces/${w}/teams/${id}`, { method: "PATCH", body }),
  teamDuplicateCandidates: (w: string, id: string) =>
    request<DuplicateCandidate[]>(`/api/v1/workspaces/${w}/teams/${id}/duplicate-candidates`),
  teamMerge: (w: string, body: { canonical_team_id: string; merged_team_id: string; reason?: string }) =>
    request<Record<string, string>>(`/api/v1/workspaces/${w}/teams/merge`, { method: "POST", body }),

  // --- Phase 4: competitions / divisions / grades / seasons / entries ---
  listCompetitions: (w: string, opts: { association_id?: string; search?: string } = {}) =>
    request<Competition[]>(`/api/v1/workspaces/${w}/competitions${qs(opts)}`),
  getCompetition: (w: string, id: string) =>
    request<CompetitionDetail>(`/api/v1/workspaces/${w}/competitions/${id}`),
  createCompetition: (w: string, body: Record<string, unknown>) =>
    request<Competition>(`/api/v1/workspaces/${w}/competitions`, { method: "POST", body }),
  updateCompetition: (w: string, id: string, body: Record<string, unknown>) =>
    request<Competition & { seasons_reassigned?: { matches: number; assigned: number } }>(
      `/api/v1/workspaces/${w}/competitions/${id}`, { method: "PATCH", body }),
  deleteCompetition: (w: string, id: string) =>
    request<{ deleted: boolean }>(`/api/v1/workspaces/${w}/competitions/${id}`, { method: "DELETE" }),
  createDivision: (w: string, cid: string, body: Record<string, unknown>) =>
    request<{ division_id: string }>(`/api/v1/workspaces/${w}/competitions/${cid}/divisions`, { method: "POST", body }),
  createGrade: (w: string, cid: string, body: Record<string, unknown>) =>
    request<{ grade_id: string }>(`/api/v1/workspaces/${w}/competitions/${cid}/grades`, { method: "POST", body }),
  renameGrade: (w: string, gid: string, body: { name: string; name_change_note?: string }) =>
    request<Record<string, unknown>>(`/api/v1/workspaces/${w}/competitions/grades/${gid}`, { method: "PATCH", body }),
  createSeason: (w: string, cid: string, body: Record<string, unknown>) =>
    request<{ season_id: string }>(`/api/v1/workspaces/${w}/competitions/${cid}/seasons`, { method: "POST", body }),
  enterTeam: (w: string, body: { team_id: string; grade_id: string; season_id: string; notes?: string }) =>
    request<Record<string, unknown>>(`/api/v1/workspaces/${w}/competitions/entries`, { method: "POST", body }),
  listEntries: (w: string, opts: { team_id?: string; grade_id?: string; season_id?: string } = {}) =>
    request<TeamGradeEntry[]>(`/api/v1/workspaces/${w}/competitions/entries${qs(opts)}`),
  listClassifications: (w: string, status?: string) =>
    request<MatchClassification[]>(`/api/v1/workspaces/${w}/competitions/classifications${qs({ status_: status })}`),
  seedDefaultClassifications: (w: string) =>
    request<MatchClassification[]>(`/api/v1/workspaces/${w}/competitions/classifications/defaults`, { method: "POST" }),
  recordUnresolvedClassification: (w: string, body: Record<string, unknown>) =>
    request<Record<string, unknown>>(`/api/v1/workspaces/${w}/competitions/classifications/unresolved`, { method: "POST", body }),

  // --- Phase 4: playing conditions ---
  setConditions: (w: string, body: Record<string, unknown>) =>
    request<PlayingCondition>(`/api/v1/workspaces/${w}/playing-conditions`, { method: "PUT", body }),
  resolveConditions: (w: string, opts: { competition_id?: string; season_id?: string; grade_id?: string; match_id?: string }) =>
    request<ResolvedConditions>(`/api/v1/workspaces/${w}/playing-conditions/resolve${qs(opts)}`),
  getConditions: (w: string, scope: string, targetId: string) =>
    request<PlayingCondition>(`/api/v1/workspaces/${w}/playing-conditions/${scope}/${targetId}`),
  clearConditions: (w: string, scope: string, targetId: string) =>
    request<{ removed: boolean }>(`/api/v1/workspaces/${w}/playing-conditions/${scope}/${targetId}`, { method: "DELETE" }),

  // --- Phase 4: organisation relationships + timeline ---
  createRelationship: (w: string, body: Record<string, unknown>) =>
    request<OrgRelationship>(`/api/v1/workspaces/${w}/organisation-relationships`, { method: "POST", body }),
  listRelationships: (w: string, organisation_id: string, opts: { include_void?: boolean; direction?: string } = {}) =>
    request<OrgRelationship[]>(`/api/v1/workspaces/${w}/organisation-relationships${qs({ organisation_id, ...opts })}`),
  orgTimeline: (w: string, organisation_id: string) =>
    request<OrgTimeline>(`/api/v1/workspaces/${w}/organisation-relationships/timeline${qs({ organisation_id })}`),
  resolveAffiliation: (w: string, organisation_id: string, on_date: string) =>
    request<{ affiliation: Record<string, unknown> | null; known: boolean }>(
      `/api/v1/workspaces/${w}/organisation-relationships/affiliation${qs({ organisation_id, on_date })}`,
    ),
  correctRelationship: (w: string, id: string, body: Record<string, unknown>) =>
    request<OrgRelationship>(`/api/v1/workspaces/${w}/organisation-relationships/${id}`, { method: "PATCH", body }),
  voidRelationship: (w: string, id: string) =>
    request<OrgRelationship>(`/api/v1/workspaces/${w}/organisation-relationships/${id}/void`, { method: "POST" }),
  restoreRelationship: (w: string, id: string) =>
    request<OrgRelationship>(`/api/v1/workspaces/${w}/organisation-relationships/${id}/restore`, { method: "POST" }),

  // --- Phase 5: people ---
  listPeople: (w: string, opts: { search?: string; role?: string; include_merged?: boolean; include_protected?: boolean; organisation_id?: string; active_only?: boolean } = {}) =>
    request<Person[]>(`/api/v1/workspaces/${w}/people${qs(opts)}`),
  getPerson: (w: string, id: string, include_protected = false) =>
    request<Person & { names: unknown[]; source_identities: unknown[]; roles: string[] }>(
      `/api/v1/workspaces/${w}/people/${id}${qs({ include_protected })}`),
  createPerson: (w: string, body: Record<string, unknown>) =>
    request<Record<string, unknown>>(`/api/v1/workspaces/${w}/people`, { method: "POST", body }),
  updatePerson: (w: string, id: string, body: Record<string, unknown>) =>
    request<Record<string, unknown>>(`/api/v1/workspaces/${w}/people/${id}`, { method: "PATCH", body }),
  addPersonName: (w: string, id: string, body: Record<string, unknown>) =>
    request<Record<string, unknown>>(`/api/v1/workspaces/${w}/people/${id}/names`, { method: "POST", body }),
  addPersonRole: (w: string, id: string, role: string) =>
    request<Record<string, unknown>>(`/api/v1/workspaces/${w}/people/${id}/roles`, { method: "POST", body: { role } }),

  // profiles (career view)
  getProfile: (w: string, id: string) =>
    request<Record<string, unknown>>(`/api/v1/workspaces/${w}/people/${id}/profile`),
  // Phase 13 player profile (stats composed from the one engine)
  profileFull: (w: string, id: string, organisation_id?: string) =>
    request<PlayerFullProfile>(`/api/v1/workspaces/${w}/people/${id}/full-profile${organisation_id ? `?organisation_id=${organisation_id}` : ""}`),
  profileSeasons: (w: string, id: string, organisation_id?: string) =>
    request<Record<string, unknown>[]>(`/api/v1/workspaces/${w}/people/${id}/seasons${organisation_id ? `?organisation_id=${organisation_id}` : ""}`),
  profileMatches: (w: string, id: string, organisation_id?: string) =>
    request<Record<string, unknown>[]>(`/api/v1/workspaces/${w}/people/${id}/matches${organisation_id ? `?organisation_id=${organisation_id}` : ""}`),
  profileAnalysis: (w: string, id: string, organisation_id?: string) =>
    request<PlayerAnalysis>(`/api/v1/workspaces/${w}/people/${id}/analysis${organisation_id ? `?organisation_id=${organisation_id}` : ""}`),
  profilePdfUrl: async (w: string, id: string, organisation_id?: string): Promise<string> => {
    const headers: Record<string, string> = {};
    const t = getToken();
    if (t) headers["Authorization"] = `Bearer ${t}`;
    const q = organisation_id ? `?organisation_id=${organisation_id}` : "";
    const resp = await fetch(`${getApiBase()}/api/v1/workspaces/${w}/people/${id}/profile.pdf${q}`, { headers });
    if (!resp.ok) throw new ApiError(`Profile PDF failed (${resp.status})`, resp.status);
    return URL.createObjectURL(await resp.blob());
  },
  // Read-only, printable scorecard page for a match (text/html) → a blob URL to open/print.
  scorecardHtmlUrl: async (w: string, matchId: string): Promise<string> => {
    const headers: Record<string, string> = {};
    const t = getToken();
    if (t) headers["Authorization"] = `Bearer ${t}`;
    const resp = await fetch(`${getApiBase()}/api/v1/workspaces/${w}/matches/${matchId}/scorecard.html`, { headers });
    if (!resp.ok) throw new ApiError(`Scorecard failed (${resp.status})`, resp.status);
    return URL.createObjectURL(await resp.blob());
  },
  upsertProfile: (w: string, id: string, body: Record<string, unknown>) =>
    request<Record<string, unknown>>(`/api/v1/workspaces/${w}/people/${id}/profile`, { method: "PUT", body }),
  personPhotos: (w: string, id: string) =>
    request<{ id: string; caption: string | null; public_visible: boolean }[]>(`/api/v1/workspaces/${w}/people/${id}/photos`),
  personPhotoUrl: async (w: string, photoId: string): Promise<string> => {
    const headers: Record<string, string> = {};
    const t = getToken();
    if (t) headers["Authorization"] = `Bearer ${t}`;
    const resp = await fetch(`${getApiBase()}/api/v1/workspaces/${w}/people/photos/${photoId}/file`, { headers });
    if (!resp.ok) throw new ApiError(`photo ${resp.status}`, resp.status);
    return URL.createObjectURL(await resp.blob());
  },
  uploadPersonPhoto: (w: string, id: string, file: File, opts: { isPrimary?: boolean } = {}) => {
    const form = new FormData();
    form.append("file", file);
    return request<{ photo_id: string }>(`/api/v1/workspaces/${w}/people/${id}/photos?is_primary=${opts.isPrimary ? "true" : "false"}`,
      { method: "POST", form });
  },
  deletePersonPhoto: (w: string, photoId: string) =>
    request<void>(`/api/v1/workspaces/${w}/people/photos/${photoId}`, { method: "DELETE" }),
  setPhotoPublic: (w: string, photoId: string, publicVisible: boolean) =>
    request<{ id: string; public_visible: boolean }>(`/api/v1/workspaces/${w}/people/photos/${photoId}`,
      { method: "PATCH", body: { public_visible: publicVisible } }),
  addPersonNumber: (w: string, id: string, body: Record<string, unknown>) =>
    request<Record<string, unknown>>(`/api/v1/workspaces/${w}/people/${id}/numbers`, { method: "POST", body }),
  addPersonLeadership: (w: string, id: string, body: Record<string, unknown>) =>
    request<Record<string, unknown>>(`/api/v1/workspaces/${w}/people/${id}/leadership`, { method: "POST", body }),
  addPersonRecognition: (w: string, id: string, body: Record<string, unknown>) =>
    request<Record<string, unknown>>(`/api/v1/workspaces/${w}/people/${id}/recognition`, { method: "POST", body }),
  deletePersonNumber: (w: string, id: string, attrId: string) =>
    request<void>(`/api/v1/workspaces/${w}/people/${id}/numbers/${attrId}`, { method: "DELETE" }),
  deletePersonLeadership: (w: string, id: string, attrId: string) =>
    request<void>(`/api/v1/workspaces/${w}/people/${id}/leadership/${attrId}`, { method: "DELETE" }),
  deletePersonRecognition: (w: string, id: string, attrId: string) =>
    request<void>(`/api/v1/workspaces/${w}/people/${id}/recognition/${attrId}`, { method: "DELETE" }),

  // affiliations
  listAffiliations: (w: string, opts: { person_id?: string; organisation_id?: string } = {}) =>
    request<Record<string, unknown>[]>(`/api/v1/workspaces/${w}/affiliations${qs(opts)}`),
  createAffiliation: (w: string, body: Record<string, unknown>) =>
    request<Record<string, unknown>>(`/api/v1/workspaces/${w}/affiliations`, { method: "POST", body }),
  deleteAffiliation: (w: string, id: string) =>
    request<void>(`/api/v1/workspaces/${w}/affiliations/${id}`, { method: "DELETE" }),

  // identity resolution
  identityCandidates: (w: string, person_id: string) =>
    request<PersonDuplicateCandidate[]>(`/api/v1/workspaces/${w}/identity/candidates${qs({ person_id })}`),
  identityScan: (w: string) =>
    request<DuplicatePair[]>(`/api/v1/workspaces/${w}/identity/candidates/scan`),
  identityCompare: (w: string, a: string, b: string) =>
    request<Record<string, unknown>>(`/api/v1/workspaces/${w}/identity/compare${qs({ a, b })}`),
  identityMerge: (w: string, body: { canonical_person_id: string; merged_person_id: string; reason?: string; evidence?: string }) =>
    request<Record<string, string>>(`/api/v1/workspaces/${w}/identity/merge`, { method: "POST", body }),
  identityUndoMerge: (w: string, mergeId: string) =>
    request<Record<string, unknown>>(`/api/v1/workspaces/${w}/identity/merges/${mergeId}/undo`, { method: "POST" }),
  identityAssertDistinct: (w: string, body: { person_a_id: string; person_b_id: string; reason?: string }) =>
    request<Record<string, unknown>>(`/api/v1/workspaces/${w}/identity/assert-distinct`, { method: "POST", body }),
  listPersonMerges: (w: string, person_id?: string) =>
    request<PersonMerge[]>(`/api/v1/workspaces/${w}/identity/merges${qs({ person_id })}`),

  // Cricket Statz people import
  listPeopleImports: (w: string) =>
    request<ImportBatch[]>(`/api/v1/workspaces/${w}/people-imports`),
  stagePeopleImport: (w: string, data: Record<string, unknown>, filename?: string) =>
    request<Record<string, unknown>>(`/api/v1/workspaces/${w}/people-imports`, { method: "POST", body: { data, filename } }),
  detectPeopleImport: (w: string, batchId: string) =>
    request<Record<string, unknown>>(`/api/v1/workspaces/${w}/people-imports/${batchId}/detect`, { method: "POST" }),
  listPeopleImportRecords: (w: string, batchId: string, opts: { entity_type?: string; status_?: string } = {}) =>
    request<ImportRecord[]>(`/api/v1/workspaces/${w}/people-imports/${batchId}/records${qs(opts)}`),
  decidePeopleImportRecord: (w: string, batchId: string, recordId: string, body: { decision: string; existing_person_id?: string }) =>
    request<Record<string, unknown>>(`/api/v1/workspaces/${w}/people-imports/${batchId}/records/${recordId}/decide`, { method: "POST", body }),
  promotePeopleImport: (w: string, batchId: string) =>
    request<Record<string, unknown>>(`/api/v1/workspaces/${w}/people-imports/${batchId}/promote`, { method: "POST" }),
  rollbackPeopleImport: (w: string, batchId: string) =>
    request<Record<string, unknown>>(`/api/v1/workspaces/${w}/people-imports/${batchId}/rollback`, { method: "POST" }),
  reconcilePeopleImport: (w: string, batchId: string) =>
    request<Record<string, unknown>>(`/api/v1/workspaces/${w}/people-imports/${batchId}/reconcile`),

  // --- Phase 6 Stage 8: CricketStatz import wizard ---
  cricketStatzImport: (
    w: string,
    body: { data: unknown; people?: unknown; commit: boolean; filename?: string;
            competition_id?: string | null; competition_name?: string | null;
            assign_by_season_date?: boolean; suggest_classifications?: boolean },
  ) => request<CricketStatzImportResult>(`/api/v1/workspaces/${w}/imports/cricketstatz`, { method: "POST", body }),
  fixImportedData: (w: string) =>
    request<{ refiled: { moved: number; unmatched: number }; dismissals: { updated: number };
              match_details: { sides_updated: number; roles_filled: number; toss_set: number };
              fielders: { fielders_filled: number; matches_recomputed: number } }>(`/api/v1/workspaces/${w}/imports/fix-imported-data`, { method: "POST" }),
  listImports: (w: string) => request<ImportBatch[]>(`/api/v1/workspaces/${w}/imports`),

  // --- Phase 8: universal import (any format) ---
  importDetect: (w: string, body: { content?: string; content_base64?: string; filename?: string }) =>
    request<{ candidates: { format_id: string; display_name: string; confidence: number }[] }>(
      `/api/v1/workspaces/${w}/imports/detect`, { method: "POST", body }),
  importGeneric: (
    w: string,
    body: { content?: string; content_base64?: string; filename?: string; format_id?: string; commit: boolean },
  ) => request<GenericImportResult>(`/api/v1/workspaces/${w}/imports/generic`, { method: "POST", body }),

  // --- Phase 9: AutoSync ---
  autosyncDashboard: (w: string) => request<AutoSyncDashboard>(`/api/v1/workspaces/${w}/autosync/dashboard`),
  autosyncConnectors: (w: string) => request<AutoSyncConnector[]>(`/api/v1/workspaces/${w}/autosync/connectors`),
  autosyncSources: (w: string) => request<SyncSource[]>(`/api/v1/workspaces/${w}/autosync/sources`),
  autosyncAddSource: (w: string, body: Record<string, unknown>) =>
    request<SyncSource>(`/api/v1/workspaces/${w}/autosync/sources`, { method: "POST", body }),
  autosyncSetSourceEnabled: (w: string, id: string, enabled: boolean) =>
    request<SyncSource>(`/api/v1/workspaces/${w}/autosync/sources/${id}?enabled=${enabled}`, { method: "PATCH" }),
  autosyncSyncNow: (w: string, body: { source_system: string; kind?: string }) =>
    request<{ ran: boolean; job: SyncJob }>(`/api/v1/workspaces/${w}/autosync/sync-now`, { method: "POST", body }),
  autosyncDiscoverHistory: (w: string, body: { source_system: string; scopes: { key: string }[] }) =>
    request<{ job_id: string }>(`/api/v1/workspaces/${w}/autosync/discover-history`, { method: "POST", body }),
  autosyncReview: (w: string) => request<DiscoveryItem[]>(`/api/v1/workspaces/${w}/autosync/review`),
  autosyncAccept: (w: string, id: string) =>
    request<DiscoveryItem>(`/api/v1/workspaces/${w}/autosync/review/${id}/accept`, { method: "POST" }),
  autosyncReject: (w: string, id: string) =>
    request<DiscoveryItem>(`/api/v1/workspaces/${w}/autosync/review/${id}/reject`, { method: "POST" }),
  autosyncBulk: (w: string, body: { item_ids: string[]; action: "accept" | "reject" }) =>
    request<{ action: string; count: number }>(`/api/v1/workspaces/${w}/autosync/review/bulk`, { method: "POST", body }),
  autosyncCoverage: (w: string) => request<DiscoveryCoverage[]>(`/api/v1/workspaces/${w}/autosync/coverage`),

  // --- API & Integrations management (workspace-scoped; admin-gated) ---
  integrationProviders: (w: string) =>
    request<IntegrationProvider[]>(`/api/v1/workspaces/${w}/integrations/providers`),
  integrationCredentials: (w: string) =>
    request<IntegrationCredential[]>(`/api/v1/workspaces/${w}/integrations/credentials`),
  integrationCreate: (w: string, body: { provider: string; label?: string; secrets: Record<string, string>; config: Record<string, unknown> }) =>
    request<IntegrationCredential>(`/api/v1/workspaces/${w}/integrations/credentials`, { method: "POST", body }),
  integrationRotate: (w: string, id: string, secrets: Record<string, string>) =>
    request<IntegrationCredential>(`/api/v1/workspaces/${w}/integrations/credentials/${id}/rotate`, { method: "POST", body: { secrets } }),
  integrationSetEnabled: (w: string, id: string, enabled: boolean) =>
    request<IntegrationCredential>(`/api/v1/workspaces/${w}/integrations/credentials/${id}`, { method: "PATCH", body: { enabled } }),
  integrationRevoke: (w: string, id: string) =>
    request<IntegrationCredential>(`/api/v1/workspaces/${w}/integrations/credentials/${id}/revoke`, { method: "POST" }),
  integrationTest: (w: string, id: string) =>
    request<IntegrationCredential>(`/api/v1/workspaces/${w}/integrations/credentials/${id}/test`, { method: "POST" }),
  integrationAudit: (w: string) =>
    request<IntegrationAuditEntry[]>(`/api/v1/workspaces/${w}/integrations/audit`),

  // --- Authenticated member portal (read-only) ---
  memberPortal: (w: string) => request<MemberPortal>(`/api/v1/workspaces/${w}/portal`),

  // --- Mobile upload pairing (deliverable 20a) ---
  mobileUploadSessions: (w: string) =>
    request<UploadSession[]>(`/api/v1/workspaces/${w}/mobile-upload/sessions`),
  mobileUploadCreate: (w: string, body: { ttl_minutes?: number; scope?: Record<string, unknown> }) =>
    request<UploadSession>(`/api/v1/workspaces/${w}/mobile-upload/sessions`, { method: "POST", body }),
  mobileUploadRevoke: (w: string, id: string) =>
    request<UploadSession>(`/api/v1/workspaces/${w}/mobile-upload/sessions/${id}/revoke`, { method: "POST" }),

  // --- Phase 10: Research Centre ---
  researchDashboard: (w: string) => request<ResearchDashboard>(`/api/v1/workspaces/${w}/research/dashboard`),
  researchProjects: (w: string, statusFilter?: string) =>
    request<ResearchProject[]>(`/api/v1/workspaces/${w}/research/projects${statusFilter ? `?status_filter=${statusFilter}` : ""}`),
  researchCreateProject: (w: string, body: Record<string, unknown>) =>
    request<ResearchProject>(`/api/v1/workspaces/${w}/research/projects`, { method: "POST", body }),
  researchUpdateProject: (w: string, id: string, body: Record<string, unknown>) =>
    request<ResearchProject>(`/api/v1/workspaces/${w}/research/projects/${id}`, { method: "PATCH", body }),
  researchSources: (w: string, sourceType?: string) =>
    request<ResearchSource[]>(`/api/v1/workspaces/${w}/research/sources${sourceType ? `?source_type=${sourceType}` : ""}`),
  researchCreateSource: (w: string, body: Record<string, unknown>) =>
    request<ResearchSource>(`/api/v1/workspaces/${w}/research/sources`, { method: "POST", body }),
  researchUploadSourceFile: (w: string, id: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<ResearchSource & { duplicate_of: string | null }>(
      `/api/v1/workspaces/${w}/research/sources/${id}/file`, { method: "POST", form });
  },
  researchEditions: (w: string, publication: string) =>
    request<ResearchSource[]>(`/api/v1/workspaces/${w}/research/publications/${encodeURIComponent(publication)}/editions`),
  researchLinkSource: (w: string, id: string, body: { match_id: string; role?: string }) =>
    request<unknown>(`/api/v1/workspaces/${w}/research/sources/${id}/link`, { method: "POST", body }),
  researchExtractions: (w: string, id: string) =>
    request<ResearchExtraction[]>(`/api/v1/workspaces/${w}/research/sources/${id}/extractions`),
  researchExtract: (w: string, id: string) =>
    request<ResearchExtraction>(`/api/v1/workspaces/${w}/research/sources/${id}/extract`, { method: "POST", body: {} }),
  researchCorrect: (w: string, extractionId: string, corrected_text: string) =>
    request<ResearchExtraction>(`/api/v1/workspaces/${w}/research/extractions/${extractionId}/correct`,
      { method: "POST", body: { corrected_text } }),
  researchParseClipping: (w: string, text: string) =>
    request<ParsedClipping>(`/api/v1/workspaces/${w}/research/parse-clipping`, { method: "POST", body: { text } }),
  researchTimeline: (w: string) => request<ResearchTimeline>(`/api/v1/workspaces/${w}/research/timeline`),
  researchSeasonCompleteness: (w: string, competition_id?: string) =>
    request<SeasonCompleteness>(`/api/v1/workspaces/${w}/research/season-completeness${competition_id ? `?competition_id=${competition_id}` : ""}`),
  researchGaps: (w: string) => request<ResearchGaps>(`/api/v1/workspaces/${w}/research/gaps`),
  researchNewspaperSearch: (w: string, params: { q: string; year_from?: number; year_to?: number; newspaper_title?: string; n?: number }) =>
    request<NewspaperSearchResult>(`/api/v1/workspaces/${w}/research/newspaper-search${qs(params as Record<string, string | number | undefined>)}`),
  researchSetAssessment: (w: string, body: {
    season_id: string; assessed_class: "comprehensive" | "partial" | "significant_gaps" | "unassessed" | "inactive";
    competition_id?: string | null; grade_id?: string | null; basis?: string | null;
  }) => request<unknown>(`/api/v1/workspaces/${w}/research/timeline/assessment`, { method: "POST", body }),
  researchTasks: (w: string, statusFilter?: string) =>
    request<ResearchTask[]>(`/api/v1/workspaces/${w}/research/tasks${statusFilter ? `?status_filter=${statusFilter}` : ""}`),
  researchCreateTask: (w: string, body: Record<string, unknown>) =>
    request<ResearchTask>(`/api/v1/workspaces/${w}/research/tasks`, { method: "POST", body }),
  researchUpdateTask: (w: string, id: string, body: Record<string, unknown>) =>
    request<ResearchTask>(`/api/v1/workspaces/${w}/research/tasks/${id}`, { method: "PATCH", body }),
  researchMatches: (w: string, approvalStatus?: string) =>
    request<ResearchMatchRow[]>(`/api/v1/workspaces/${w}/research/matches${approvalStatus ? `?approval_status=${approvalStatus}` : ""}`),
  researchStartReconstruction: (w: string, body: Record<string, unknown>) =>
    request<{ id: string }>(`/api/v1/workspaces/${w}/research/reconstructions`, { method: "POST", body }),
  researchVerify: (w: string, matchId: string, decision: string, reason?: string) =>
    request<unknown>(`/api/v1/workspaces/${w}/research/matches/${matchId}/verify`,
      { method: "POST", body: { decision, reason: reason ?? null } }),
  researchSubmitForReview: (w: string, matchId: string) =>
    request<unknown>(`/api/v1/workspaces/${w}/research/matches/${matchId}/submit-for-review`, { method: "POST", body: {} }),
  researchAttachSource: (w: string, matchId: string, body: { source_id: string; role?: string }) =>
    request<unknown>(`/api/v1/workspaces/${w}/research/matches/${matchId}/attach-source`, { method: "POST", body }),
  researchMatchSources: (w: string, matchId: string) =>
    request<ResearchSource[]>(`/api/v1/workspaces/${w}/research/matches/${matchId}/sources`),
  researchMatchProvenance: (w: string, matchId: string) =>
    request<ProvenanceClaim[]>(`/api/v1/workspaces/${w}/research/matches/${matchId}/provenance`),
  researchRecordClaim: (w: string, matchId: string, body: Record<string, unknown>) =>
    request<ProvenanceClaim>(`/api/v1/workspaces/${w}/research/matches/${matchId}/provenance`, { method: "POST", body }),
  researchConflicts: (w: string, matchId: string) =>
    request<{ field_path: string; claims: ProvenanceClaim[] }[]>(`/api/v1/workspaces/${w}/research/matches/${matchId}/conflicts`),
  researchAcceptClaim: (w: string, claimId: string, note?: string) =>
    request<ProvenanceClaim>(`/api/v1/workspaces/${w}/research/provenance/${claimId}/accept`, { method: "POST", body: { note: note ?? null } }),
  researchRejectClaim: (w: string, claimId: string, note?: string) =>
    request<ProvenanceClaim>(`/api/v1/workspaces/${w}/research/provenance/${claimId}/reject`, { method: "POST", body: { note: note ?? null } }),
  researchAliases: (w: string) => request<ResearchAlias[]>(`/api/v1/workspaces/${w}/research/aliases`),
  researchCreateAlias: (w: string, body: Record<string, unknown>) =>
    request<ResearchAlias>(`/api/v1/workspaces/${w}/research/aliases`, { method: "POST", body }),
  researchExpandAliases: (w: string, term: string) =>
    request<{ term: string; expanded: string[] }>(`/api/v1/workspaces/${w}/research/aliases/expand?term=${encodeURIComponent(term)}`),
  researchSourceFileObjectUrl: async (w: string, id: string): Promise<string> => {
    const headers: Record<string, string> = {};
    const t = getToken();
    if (t) headers["Authorization"] = `Bearer ${t}`;
    const resp = await fetch(`${getApiBase()}/api/v1/workspaces/${w}/research/sources/${id}/file`, { headers });
    if (!resp.ok) throw new ApiError(`Could not load document (${resp.status})`, resp.status);
    return URL.createObjectURL(await resp.blob());
  },

  // --- Internet Research Engine ("Search the Internet") ---
  researchStartInternetSearch: (w: string, body: { query: string; depth?: string; context?: Record<string, unknown> | null }) =>
    request<ResearchJob>(`/api/v1/workspaces/${w}/research/internet-search`, { method: "POST", body }),
  researchJobs: (w: string, statusFilter?: string) =>
    request<ResearchJob[]>(`/api/v1/workspaces/${w}/research/jobs${statusFilter ? `?status_filter=${statusFilter}` : ""}`),
  researchJob: (w: string, jobId: string) =>
    request<ResearchJob>(`/api/v1/workspaces/${w}/research/jobs/${jobId}`),
  researchPauseJob: (w: string, jobId: string) =>
    request<ResearchJob>(`/api/v1/workspaces/${w}/research/jobs/${jobId}/pause`, { method: "POST" }),
  researchResumeJob: (w: string, jobId: string) =>
    request<ResearchJob>(`/api/v1/workspaces/${w}/research/jobs/${jobId}/resume`, { method: "POST" }),
  researchCancelJob: (w: string, jobId: string) =>
    request<ResearchJob>(`/api/v1/workspaces/${w}/research/jobs/${jobId}/cancel`, { method: "POST" }),
  researchDeleteJob: (w: string, jobId: string) =>
    request<{ deleted: boolean; id: string }>(`/api/v1/workspaces/${w}/research/jobs/${jobId}`, { method: "DELETE" }),
  researchJobFindings: (w: string, jobId: string, statusFilter?: string) =>
    request<ResearchFinding[]>(`/api/v1/workspaces/${w}/research/jobs/${jobId}/findings${statusFilter ? `?status_filter=${statusFilter}` : ""}`),
  researchFindings: (w: string, statusFilter?: string) =>
    request<ResearchFinding[]>(`/api/v1/workspaces/${w}/research/findings${statusFilter ? `?status_filter=${statusFilter}` : ""}`),
  researchReviewFinding: (w: string, findingId: string, body: { status: string; notes?: string | null }) =>
    request<ResearchFinding>(`/api/v1/workspaces/${w}/research/findings/${findingId}/review`, { method: "POST", body }),

  // --- Phase 11: Media Archive ---
  mediaProviders: (w: string) => request<MediaProviderInfo[]>(`/api/v1/workspaces/${w}/media/providers`),
  mediaAssets: (w: string, kind?: string) =>
    request<MediaAsset[]>(`/api/v1/workspaces/${w}/media/assets${kind ? `?kind=${kind}` : ""}`),
  mediaPublishable: (w: string) => request<MediaAsset[]>(`/api/v1/workspaces/${w}/media/assets/publishable`),
  mediaUpload: (w: string, file: File, kind: string, title?: string) => {
    const form = new FormData();
    form.append("file", file);
    const q = `?kind=${encodeURIComponent(kind)}${title ? `&title=${encodeURIComponent(title)}` : ""}`;
    return request<MediaAsset & { duplicate_of: string | null }>(`/api/v1/workspaces/${w}/media/assets${q}`,
      { method: "POST", form });
  },
  mediaAddExternal: (w: string, body: Record<string, unknown>) =>
    request<MediaAsset>(`/api/v1/workspaces/${w}/media/assets/external`, { method: "POST", body }),
  mediaUpdateAsset: (w: string, id: string, body: Record<string, unknown>) =>
    request<MediaAsset>(`/api/v1/workspaces/${w}/media/assets/${id}`, { method: "PATCH", body }),
  mediaVerify: (w: string) => request<MediaVerifyReport>(`/api/v1/workspaces/${w}/media/backup/verify`),
  mediaHeritageCollections: (w: string) =>
    request<HeritageCollection[]>(`/api/v1/workspaces/${w}/media/heritage/collections`),
  mediaCreateCollection: (w: string, body: Record<string, unknown>) =>
    request<HeritageCollection>(`/api/v1/workspaces/${w}/media/heritage/collections`, { method: "POST", body }),
  mediaCollectionItems: (w: string, id: string) =>
    request<HeritageItem[]>(`/api/v1/workspaces/${w}/media/heritage/collections/${id}/items`),
  mediaAddHeritageItem: (w: string, id: string, body: Record<string, unknown>) =>
    request<HeritageItem>(`/api/v1/workspaces/${w}/media/heritage/collections/${id}/items`, { method: "POST", body }),
  mediaThumbnailObjectUrl: async (w: string, id: string): Promise<string> => {
    const headers: Record<string, string> = {};
    const t = getToken();
    if (t) headers["Authorization"] = `Bearer ${t}`;
    const resp = await fetch(`${getApiBase()}/api/v1/workspaces/${w}/media/assets/${id}/thumbnail`, { headers });
    if (!resp.ok) throw new ApiError(`thumbnail ${resp.status}`, resp.status);
    return URL.createObjectURL(await resp.blob());
  },

  // --- Phase 12: statistics reports ---
  statsReportCatalogue: (w: string) =>
    request<{ report: string; title: string }[]>(`/api/v1/workspaces/${w}/stats/reports`),
  statsDataQuality: (w: string) =>
    request<DataQualityScan>(`/api/v1/workspaces/${w}/stats/data-quality`),
  statsMatchDataQuality: (w: string, matchId: string) =>
    request<DataQualityScan>(`/api/v1/workspaces/${w}/stats/matches/${matchId}/data-quality`),
  statsHeadToHead: (w: string, orgA: string, orgB: string, q: Record<string, string | undefined> = {}) => {
    const all = { organisation_a: orgA, organisation_b: orgB, ...q };
    const qs2 = Object.entries(all).filter(([, v]) => v !== undefined && v !== "")
      .map(([k, v]) => `${k}=${encodeURIComponent(String(v))}`).join("&");
    return request<HeadToHead>(`/api/v1/workspaces/${w}/stats/head-to-head?${qs2}`);
  },
  statsCompare: (w: string, playerIds: string[], q: Record<string, string | number | undefined> = {}) => {
    const all = { player_ids: playerIds.join(","), ...q };
    const qs2 = Object.entries(all).filter(([, v]) => v !== undefined && v !== "")
      .map(([k, v]) => `${k}=${encodeURIComponent(String(v))}`).join("&");
    return request<PlayerComparison>(`/api/v1/workspaces/${w}/stats/compare?${qs2}`);
  },
  statsCompareSeasons: (w: string, personId: string, seasonIds: string[], q: Record<string, string | number | undefined> = {}) => {
    const all = { person_id: personId, season_ids: seasonIds.join(","), ...q };
    const qs2 = Object.entries(all).filter(([, v]) => v !== undefined && v !== "")
      .map(([k, v]) => `${k}=${encodeURIComponent(String(v))}`).join("&");
    return request<PlayerComparison>(`/api/v1/workspaces/${w}/stats/compare-seasons?${qs2}`);
  },
  statsReport: (w: string, report: string, q: Record<string, string | number | undefined> = {}) => {
    const qs2 = Object.entries(q).filter(([, v]) => v !== undefined && v !== "")
      .map(([k, v]) => `${k}=${encodeURIComponent(String(v))}`).join("&");
    return request<StatReport>(`/api/v1/workspaces/${w}/stats/reports/${report}${qs2 ? `?${qs2}` : ""}`);
  },
  statsUsedFormats: (w: string) =>
    request<string[]>(`/api/v1/workspaces/${w}/stats/formats`),
  statsPrimaryClub: (w: string) =>
    request<{ organisation_id?: string; name?: string }>(`/api/v1/workspaces/${w}/stats/primary-club`),
  statsSavedList: (w: string) =>
    request<{ id: string; name: string; report: string; config: Record<string, unknown> | null; shared: boolean; created_by: string | null }[]>(`/api/v1/workspaces/${w}/stats/saved-reports`),
  statsSaveReport: (w: string, body: { name: string; report: string; config?: Record<string, unknown>; shared?: boolean }) =>
    request<{ id: string }>(`/api/v1/workspaces/${w}/stats/saved-reports`, { method: "POST", body }),
  statsUpdateSaved: (w: string, id: string, body: Record<string, unknown>) =>
    request<unknown>(`/api/v1/workspaces/${w}/stats/saved-reports/${id}`, { method: "PATCH", body }),
  statsDeleteSaved: (w: string, id: string) =>
    request<{ deleted: boolean }>(`/api/v1/workspaces/${w}/stats/saved-reports/${id}`, { method: "DELETE" }),
  statsLadder: (w: string, competitionId: string, season_id?: string) =>
    request<StatLadder>(`/api/v1/workspaces/${w}/stats/ladder?competition_id=${competitionId}${season_id ? `&season_id=${season_id}` : ""}`),
  statsReportPdfUrl: async (w: string, report: string, q: Record<string, string | number | undefined> = {}): Promise<string> => {
    const qs2 = Object.entries(q).filter(([, v]) => v !== undefined && v !== "")
      .map(([k, v]) => `${k}=${encodeURIComponent(String(v))}`).join("&");
    const headers: Record<string, string> = {};
    const t = getToken();
    if (t) headers["Authorization"] = `Bearer ${t}`;
    const resp = await fetch(`${getApiBase()}/api/v1/workspaces/${w}/stats/reports/${report}/pdf${qs2 ? `?${qs2}` : ""}`, { headers });
    if (!resp.ok) throw new ApiError(`PDF export failed (${resp.status})`, resp.status);
    return URL.createObjectURL(await resp.blob());
  },
  // --- Report Catalogue (the full categorised library over the one engine) ---
  statsCatalogue: (w: string) =>
    request<ReportCatalogue>(`/api/v1/workspaces/${w}/stats/catalogue`),
  statsReportCsvUrl: async (w: string, report: string, q: Record<string, string | number | undefined> = {}): Promise<string> => {
    const qs2 = Object.entries(q).filter(([, v]) => v !== undefined && v !== "")
      .map(([k, v]) => `${k}=${encodeURIComponent(String(v))}`).join("&");
    const headers: Record<string, string> = {};
    const t = getToken();
    if (t) headers["Authorization"] = `Bearer ${t}`;
    const resp = await fetch(`${getApiBase()}/api/v1/workspaces/${w}/stats/reports/${report}/csv${qs2 ? `?${qs2}` : ""}`, { headers });
    if (!resp.ok) throw new ApiError(`CSV export failed (${resp.status})`, resp.status);
    return URL.createObjectURL(await resp.blob());
  },
  askOneStats: (w: string, question: string, top = 10) =>
    request<AskAnswer>(`/api/v1/workspaces/${w}/ask`, { method: "POST", body: { question, top } }),
  // --- Phase 15: website publishing ---
  publicationsList: (w: string) =>
    request<Publication[]>(`/api/v1/workspaces/${w}/publications`),
  publicationCreate: (w: string, body: { kind: string; title: string; report_id?: string; person_id?: string; filters?: Record<string, unknown> }) =>
    request<Publication>(`/api/v1/workspaces/${w}/publications`, { method: "POST", body }),
  publicationSetStatus: (w: string, id: string, status: string) =>
    request<{ id: string; status: string }>(`/api/v1/workspaces/${w}/publications/${id}/status`, { method: "POST", body: { status } }),
  publicationRefresh: (w: string, id: string) =>
    request<{ id: string; status: string }>(`/api/v1/workspaces/${w}/publications/${id}/refresh`, { method: "POST" }),
  publicationRefreshAll: (w: string) =>
    request<RefreshResult>(`/api/v1/workspaces/${w}/publications/refresh`, { method: "POST" }),
  publicationExport: (w: string, id: string) =>
    request<{ files: Record<string, string> }>(`/api/v1/workspaces/${w}/publications/${id}/export`),
  publicationDelete: (w: string, id: string) =>
    request<void>(`/api/v1/workspaces/${w}/publications/${id}`, { method: "DELETE" }),
  publicationSettingsGet: (w: string) =>
    request<{ public_base_url: string | null }>(`/api/v1/workspaces/${w}/publications/settings`),
  publicationSettingsSet: (w: string, publicBaseUrl: string | null) =>
    request<{ public_base_url: string | null }>(`/api/v1/workspaces/${w}/publications/settings`, { method: "PUT", body: { public_base_url: publicBaseUrl } }),
  publicationSiteZipUrl: async (w: string): Promise<string> => {
    const headers: Record<string, string> = {};
    const t = getToken();
    if (t) headers["Authorization"] = `Bearer ${t}`;
    const resp = await fetch(`${getApiBase()}/api/v1/workspaces/${w}/publications/site.zip`, { headers });
    if (!resp.ok) throw new ApiError(`Site export failed (${resp.status})`, resp.status);
    return URL.createObjectURL(await resp.blob());
  },
  publicationGithubGet: (w: string) =>
    request<GithubConnection>(`/api/v1/workspaces/${w}/publications/github`),
  publicationGithubSet: (w: string, body: { repo?: string | null; branch?: string | null; token?: string }) =>
    request<GithubConnection>(`/api/v1/workspaces/${w}/publications/github`, { method: "PUT", body }),
  publicationGithubPublish: (w: string) =>
    request<GithubPublishResult>(`/api/v1/workspaces/${w}/publications/github/publish`, { method: "POST" }),
  publicationGithubPagesStatus: (w: string) =>
    request<PagesStatus>(`/api/v1/workspaces/${w}/publications/github/pages-status`),
  publicPreviewUrl: (path: string) => `${getApiBase()}${path}`,
  statsCaptaincyCompare: (w: string, personIds: string[]) =>
    request<{ captains: CaptaincyCompareRow[] }>(`/api/v1/workspaces/${w}/stats/captaincy/compare?person_ids=${personIds.join(",")}`),
  statsCatalogueIndexUrl: async (w: string): Promise<string> => {
    const headers: Record<string, string> = {};
    const t = getToken();
    if (t) headers["Authorization"] = `Bearer ${t}`;
    const resp = await fetch(`${getApiBase()}/api/v1/workspaces/${w}/stats/catalogue/index.pdf`, { headers });
    if (!resp.ok) throw new ApiError(`Catalogue index failed (${resp.status})`, resp.status);
    return URL.createObjectURL(await resp.blob());
  },

  // --- Phase 13: records & achievements ---
  recordsAllTime: (w: string, q: Record<string, string | undefined> = {}) => {
    const qs2 = Object.entries(q).filter(([, v]) => v).map(([k, v]) => `${k}=${encodeURIComponent(String(v))}`).join("&");
    return request<Record<string, RecordCategory>>(`/api/v1/workspaces/${w}/records${qs2 ? `?${qs2}` : ""}`);
  },
  recordsSeasonal: (w: string) =>
    request<{ season_id: string; label: string; leading_run_scorer: { player: string; value: number } | null;
              leading_wicket_taker: { player: string; value: number } | null }[]>(`/api/v1/workspaces/${w}/records/seasonal`),
  // window omitted → per-metric server defaults (runs 50, wickets 10, matches 10)
  recordsUpcoming: (w: string, window?: number, organisationId?: string) =>
    request<{ person_id: string; player: string; metric: string; threshold: number; current: number; to_go: number }[]>(
      `/api/v1/workspaces/${w}/records/upcoming${qs({ window, organisation_id: organisationId })}`),
  recordsPartnershipsByWicket: (w: string, organisationId?: string) =>
    request<{ wicket: number; runs: number; unbroken: boolean; player1_name: string; player2_name: string;
              match_date: string | null }[]>(
      `/api/v1/workspaces/${w}/records/partnerships/by-wicket${qs({ organisation_id: organisationId })}`),
  recordsHonours: (w: string) => request<Record<string, unknown>[]>(`/api/v1/workspaces/${w}/records/honours`),
  recordsHonoraryMembers: (w: string) => request<Record<string, unknown>[]>(`/api/v1/workspaces/${w}/records/honorary-members`),
  statsUsedSeasons: (w: string) => request<string[]>(`/api/v1/workspaces/${w}/stats/seasons`),
  recordsBadges: (w: string, personId: string) =>
    request<{ calculated: { label: string; source: string; state: string }[];
              awarded: { label: string; source: string }[] }>(`/api/v1/workspaces/${w}/records/badges/${personId}`),
  recordBookPdfUrl: async (w: string): Promise<string> => {
    const headers: Record<string, string> = {};
    const t = getToken();
    if (t) headers["Authorization"] = `Bearer ${t}`;
    const resp = await fetch(`${getApiBase()}/api/v1/workspaces/${w}/records/book/pdf`, { headers });
    if (!resp.ok) throw new ApiError(`Record book export failed (${resp.status})`, resp.status);
    return URL.createObjectURL(await resp.blob());
  },

  // --- Awards Centre & Trophy Cabinet (Phase 2) ---
  awardsCabinet: (w: string, organisationId: string, opts: { includeRetired?: boolean; includePredecessors?: boolean } = {}) =>
    request<CabinetTrophy[]>(`/api/v1/workspaces/${w}/awards/cabinet${qs({ organisation_id: organisationId, include_retired: opts.includeRetired ?? true, include_predecessors: opts.includePredecessors ?? false })}`),
  awardsDefinitions: (w: string, organisationId?: string, includeRetired = true) =>
    request<AwardDefinition[]>(`/api/v1/workspaces/${w}/awards/definitions${qs({ organisation_id: organisationId, include_retired: includeRetired })}`),
  awardsDefinition: (w: string, definitionId: string) =>
    request<AwardDefinition & { presentations: AwardPresentation[]; physical_trophies: Record<string, unknown>[];
            heritage: { brief_story: string | null; extended_story: string | null; commemorated_person: string | null;
            relationship_type: string | null; verification_status: string } | null }>(
      `/api/v1/workspaces/${w}/awards/definitions/${definitionId}`),
  awardsApplicableVersion: (w: string, definitionId: string, opts: { year?: number; season?: string } = {}) =>
    request<ApplicableVersion>(`/api/v1/workspaces/${w}/awards/definitions/${definitionId}/applicable-version${qs(opts)}`),
  awardsPresentations: (w: string, opts: { definition_id?: string; person_id?: string }) =>
    request<AwardPresentation[]>(`/api/v1/workspaces/${w}/awards/presentations${qs(opts)}`),
  awardsPublicExport: (w: string, organisationId: string) =>
    request<{ auto_published: boolean; trophy_count: number; premiership_count: number; note: string;
              trophies: { current_name: string | null; honour_board: { presentation_year: number | null; recipients: string[] }[] }[] }>(
      `/api/v1/workspaces/${w}/awards/public-export${qs({ organisation_id: organisationId })}`),
  awardsPremiershipCabinet: (w: string, organisationId: string) =>
    request<{ premiership_count: number; premierships: { id: string; season_label: string | null;
              grade_name: string | null; competition_name: string | null; outcome: string; shared: boolean;
              winning_teams: string[]; recognition_items: { id: string; item_type: string; label: string | null;
              is_primary: boolean; shape?: string | null; material?: string | null }[] }[] }>(
      `/api/v1/workspaces/${w}/awards/premiership-cabinet${qs({ organisation_id: organisationId })}`),
  awardsPremiershipGroups: (w: string, organisationId: string) =>
    request<{ premiership_count: number; groups: PremiershipGroup[] }>(
      `/api/v1/workspaces/${w}/awards/premiership-groups${qs({ organisation_id: organisationId })}`),
  awardsUploadPremiershipStyle: async (w: string, organisationId: string,
    scope: { competition_id?: string | null; grade_id?: string | null }, file: File) => {
    const form = new FormData();
    form.append("file", file);
    const headers: Record<string, string> = {};
    const t = getToken();
    if (t) headers["Authorization"] = `Bearer ${t}`;
    const resp = await fetch(
      `${getApiBase()}/api/v1/workspaces/${w}/awards/premiership-style${qs({ organisation_id: organisationId, competition_id: scope.competition_id ?? undefined, grade_id: scope.grade_id ?? undefined })}`,
      { method: "POST", headers, body: form });
    if (!resp.ok) throw new ApiError(`Upload failed (${resp.status})`, resp.status);
    return resp.json() as Promise<{ ok: boolean; trophy_graphic_asset_id: string }>;
  },
  awardsClearPremiershipStyle: (w: string, organisationId: string,
    scope: { competition_id?: string | null; grade_id?: string | null }) =>
    request<{ ok: boolean }>(
      `/api/v1/workspaces/${w}/awards/premiership-style${qs({ organisation_id: organisationId, competition_id: scope.competition_id ?? undefined, grade_id: scope.grade_id ?? undefined })}`,
      { method: "DELETE" }),
  awardsOrgDefaultTrophy: (w: string, organisationId: string) =>
    request<{ has_image: boolean; asset_id: string | null }>(
      `/api/v1/workspaces/${w}/awards/organisations/${organisationId}/default-trophy`),
  awardsUploadOrgDefaultTrophy: async (w: string, organisationId: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    const headers: Record<string, string> = {};
    const t = getToken();
    if (t) headers["Authorization"] = `Bearer ${t}`;
    const resp = await fetch(
      `${getApiBase()}/api/v1/workspaces/${w}/awards/organisations/${organisationId}/default-trophy`,
      { method: "POST", headers, body: form });
    if (!resp.ok) throw new ApiError(`Upload failed (${resp.status})`, resp.status);
    return resp.json() as Promise<{ ok: boolean; has_image: boolean; asset_id: string }>;
  },
  awardsClearOrgDefaultTrophy: (w: string, organisationId: string) =>
    request<{ ok: boolean; has_image: boolean }>(
      `/api/v1/workspaces/${w}/awards/organisations/${organisationId}/default-trophy`, { method: "DELETE" }),
  awardsPersonCabinet: (w: string, personId: string) =>
    request<PersonCabinet>(`/api/v1/workspaces/${w}/awards/person/${personId}/cabinet`),
  awardsNamedFor: (w: string, personId: string) =>
    request<{ award_definition_id: string; current_name: string | null; relationship_type: string | null; brief_story: string | null }[]>(
      `/api/v1/workspaces/${w}/awards/person/${personId}/awards-named-for`),
  awardsView: (w: string, organisationId: string, mode: string, includePredecessors = false) =>
    request<{ mode: string; rows?: { person_id: string; name: string; awards: number }[];
              seasons?: { season: string; winners: { award_name: string | null; recipients: string[] }[] }[];
              events?: { presentation_year: number | null; season_label: string | null; award_name: string | null; recipients: string[] }[] }>(
      `/api/v1/workspaces/${w}/awards/view${qs({ organisation_id: organisationId, mode, include_predecessors: includePredecessors })}`),
  awardsGetStory: (w: string, definitionId: string) =>
    request<Record<string, unknown> | null>(`/api/v1/workspaces/${w}/awards/definitions/${definitionId}/story`),
  awardsPutStory: (w: string, definitionId: string, body: Record<string, unknown>) =>
    request<Record<string, unknown>>(`/api/v1/workspaces/${w}/awards/definitions/${definitionId}/story`, { method: "PUT", body }),
  awardsDesignPeriods: (w: string, organisationId: string) =>
    request<DesignPeriod[]>(`/api/v1/workspaces/${w}/awards/design-periods${qs({ organisation_id: organisationId })}`),
  awardsPeriodDesigns: (w: string, definitionId: string, organisationId: string) =>
    request<PeriodDesign[]>(`/api/v1/workspaces/${w}/awards/definitions/${definitionId}/period-designs${qs({ organisation_id: organisationId })}`),
  awardsCreatePeriod: (w: string, body: { organisation_id: string; name: string; start_year?: number | null; end_year?: number | null }) =>
    request<DesignPeriod>(`/api/v1/workspaces/${w}/awards/design-periods`, { method: "POST", body }),
  awardsSeedPeriods: (w: string, organisationId: string) =>
    request<DesignPeriod[]>(`/api/v1/workspaces/${w}/awards/design-periods/seed`, { method: "POST", body: { organisation_id: organisationId } }),
  awardsUploadPeriodImage: async (w: string, definitionId: string, periodId: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    const headers: Record<string, string> = {};
    const t = getToken();
    if (t) headers["Authorization"] = `Bearer ${t}`;
    const resp = await fetch(
      `${getApiBase()}/api/v1/workspaces/${w}/awards/definitions/${definitionId}/period-image${qs({ design_period_id: periodId })}`,
      { method: "POST", headers, body: form });
    if (!resp.ok) throw new ApiError(`Upload failed (${resp.status})`, resp.status);
    return resp.json() as Promise<{ ok: boolean; trophy_graphic_asset_id: string }>;
  },
  awardsClearPeriodImage: (w: string, definitionId: string, periodId: string) =>
    request<{ ok: boolean }>(
      `/api/v1/workspaces/${w}/awards/definitions/${definitionId}/period-image${qs({ design_period_id: periodId })}`,
      { method: "DELETE" }),
  awardsDesignAssetImageUrl: async (w: string, assetId: string): Promise<string | null> => {
    const headers: Record<string, string> = {};
    const t = getToken();
    if (t) headers["Authorization"] = `Bearer ${t}`;
    const resp = await fetch(`${getApiBase()}/api/v1/workspaces/${w}/awards/design-assets/${assetId}/image`, { headers });
    if (!resp.ok) return null;
    return URL.createObjectURL(await resp.blob());
  },
  listSavedReports: (w: string) =>
    request<SavedReportLite[]>(`/api/v1/workspaces/${w}/stats/saved-reports`),
  awardsCreateDefinition: (w: string, body: Record<string, unknown>) =>
    request<AwardDefinition>(`/api/v1/workspaces/${w}/awards/definitions`, { method: "POST", body }),
  awardsUpdateDefinition: (w: string, definitionId: string, body: Record<string, unknown>) =>
    request<AwardDefinition>(`/api/v1/workspaces/${w}/awards/definitions/${definitionId}`, { method: "PATCH", body }),
  awardsAddVersion: (w: string, definitionId: string, body: Record<string, unknown>) =>
    request<AwardVersion>(`/api/v1/workspaces/${w}/awards/definitions/${definitionId}/versions`, { method: "POST", body }),
  awardsCorrectVersion: (w: string, versionId: string, body: Record<string, unknown>) =>
    request<AwardVersion>(`/api/v1/workspaces/${w}/awards/versions/${versionId}`, { method: "PATCH", body }),
  awardsRetireDefinition: (w: string, definitionId: string, body: Record<string, unknown> = {}) =>
    request<AwardDefinition>(`/api/v1/workspaces/${w}/awards/definitions/${definitionId}/retire`, { method: "POST", body }),
  awardsTrophyPhotoUrl: async (w: string, definitionId: string): Promise<string | null> => {
    const headers: Record<string, string> = {};
    const t = getToken();
    if (t) headers["Authorization"] = `Bearer ${t}`;
    const resp = await fetch(`${getApiBase()}/api/v1/workspaces/${w}/awards/definitions/${definitionId}/photo`, { headers });
    if (!resp.ok) return null;
    return URL.createObjectURL(await resp.blob());
  },
  awardsUploadTrophyPhoto: async (w: string, definitionId: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    const headers: Record<string, string> = {};
    const t = getToken();
    if (t) headers["Authorization"] = `Bearer ${t}`;
    const resp = await fetch(`${getApiBase()}/api/v1/workspaces/${w}/awards/definitions/${definitionId}/photo`,
      { method: "POST", headers, body: form });
    if (!resp.ok) throw new ApiError(`Upload failed (${resp.status})`, resp.status);
    return resp.json() as Promise<{ ok: boolean; has_photo: boolean; media_asset_id: string }>;
  },
  awardsClearTrophyPhoto: (w: string, definitionId: string) =>
    request<{ ok: boolean; has_photo: boolean }>(
      `/api/v1/workspaces/${w}/awards/definitions/${definitionId}/photo`, { method: "DELETE" }),
  awardsSeasons: (w: string, definitionId: string) =>
    request<{ seasons: string[] }>(`/api/v1/workspaces/${w}/awards/definitions/${definitionId}/seasons`),
  awardsCalculateCandidates: (w: string, definitionId: string, body: Record<string, unknown>) =>
    request<{ report: string | null; report_title?: string; metric: string | null; official: boolean;
              season_scoped?: boolean; season_label?: string | null;
              candidates: { rank: number; person_id: string | null; name: string | null; value: unknown; qualified: boolean }[];
              message?: string; note?: string }>(
      `/api/v1/workspaces/${w}/awards/definitions/${definitionId}/calculate-candidates`, { method: "POST", body }),
  awardsConfirmCandidate: (w: string, definitionId: string, body: Record<string, unknown>) =>
    request<AwardPresentation>(`/api/v1/workspaces/${w}/awards/definitions/${definitionId}/confirm-candidate`, { method: "POST", body }),
  awardsCalculateAllSeasons: (w: string, definitionId: string, body: Record<string, unknown>) =>
    request<{ report: string | null; official: boolean; metric?: string | null; season_scoped?: boolean;
              message?: string; note?: string;
              seasons: { season_label: string; already_recorded: boolean; recorded_winners: string[];
                top: { rank: number; person_id: string | null; name: string | null; value: unknown; qualified: boolean } | null;
                candidates: { rank: number; person_id: string | null; name: string | null; value: unknown; qualified: boolean }[] }[] }>(
      `/api/v1/workspaces/${w}/awards/definitions/${definitionId}/calculate-all-seasons`, { method: "POST", body }),
  awardsConfirmCandidatesBatch: (w: string, definitionId: string,
    body: { selections: { season_label: string; person_id: string; presentation_year?: number; award_version_id?: string; citation?: string }[]; saved_report_id?: string; skip_recorded?: boolean }) =>
    request<{ created: { season_label: string; presentation_id: string }[]; created_count: number;
              skipped: { season_label: string; reason: string }[]; skipped_count: number }>(
      `/api/v1/workspaces/${w}/awards/definitions/${definitionId}/confirm-candidates-batch`, { method: "POST", body }),
  awardsSeedDesignLibrary: (w: string, force = false) =>
    request<{ created: number }>(`/api/v1/workspaces/${w}/awards/design-library/seed`, { method: "POST", body: { force } }),
  awardsDesignCoverage: (w: string, organisationId: string) =>
    request<{ categories: { category: string; available: number; real_artwork: number; placeholders: number; meets_minimum: boolean }[]; all_categories_meet_minimum: boolean; professional_artwork_outstanding: boolean; note: string }>(
      `/api/v1/workspaces/${w}/awards/design-coverage${qs({ organisation_id: organisationId })}`),
  awardsDesignAssets: (w: string, opts: { category?: string; organisation_id?: string } = {}) =>
    request<TrophyGraphicAsset[]>(`/api/v1/workspaces/${w}/awards/design-assets${qs(opts)}`),
  awardsAssignDesign: (w: string, body: Record<string, unknown>) =>
    request<Record<string, unknown>>(`/api/v1/workspaces/${w}/awards/design-assignments`, { method: "POST", body }),
  awardsHistoricalPreview: (w: string, rows: Record<string, unknown>[]) =>
    request<{ index: number; status: string; message: string; input: Record<string, unknown> }[]>(
      `/api/v1/workspaces/${w}/awards/historical/preview`, { method: "POST", body: { rows } }),
  awardsHistoricalCommit: (w: string, organisationId: string, rows: Record<string, unknown>[]) =>
    request<{ created: string[]; created_count: number; skipped: { index: number; status: string; message: string }[] }>(
      `/api/v1/workspaces/${w}/awards/historical/commit`, { method: "POST", body: { organisation_id: organisationId, rows } }),
  awardsBulkVerify: (w: string, presentationIds: string[], verificationStatus: string) =>
    request<{ updated: string[]; count: number }>(
      `/api/v1/workspaces/${w}/awards/presentations/bulk-verify`,
      { method: "POST", body: { presentation_ids: presentationIds, verification_status: verificationStatus } }),
  awardsLinkableRecognition: (w: string, organisationId?: string) =>
    request<LinkableRecognition[]>(`/api/v1/workspaces/${w}/awards/recognition/linkable${qs({ organisation_id: organisationId })}`),
  awardsServiceLeadership: (w: string, opts: { organisation_id?: string; person_id?: string } = {}) =>
    request<ServiceLeadershipRow[]>(`/api/v1/workspaces/${w}/awards/service-leadership${qs(opts)}`),
  awardsLinkRecognition: (w: string, recognitionId: string, body: Record<string, unknown>) =>
    request<AwardPresentation>(`/api/v1/workspaces/${w}/awards/recognition/${recognitionId}/link`, { method: "POST", body }),
  awardsLinkHonour: (w: string, honourId: string, body: Record<string, unknown>) =>
    request<AwardPresentation>(`/api/v1/workspaces/${w}/awards/honours/${honourId}/link`, { method: "POST", body }),
  awardsSeedDesignPeriods: (w: string, body: { organisation_id: string; force?: boolean }) =>
    request<DesignPeriod[]>(`/api/v1/workspaces/${w}/awards/design-periods/seed`, { method: "POST", body }),
  awardsCreatePresentation: (w: string, body: Record<string, unknown>) =>
    request<AwardPresentation>(`/api/v1/workspaces/${w}/awards/presentations`, { method: "POST", body }),
  awardsUpdatePresentation: (w: string, presentationId: string, body: Record<string, unknown>) =>
    request<AwardPresentation>(`/api/v1/workspaces/${w}/awards/presentations/${presentationId}`, { method: "PATCH", body }),
  awardsWithdrawPresentation: (w: string, presentationId: string, reason?: string) =>
    request<void>(`/api/v1/workspaces/${w}/awards/presentations/${presentationId}${qs({ reason })}`, { method: "DELETE" }),

  // --- Phase 6: matches ---
  listMatches: (
    w: string,
    opts: { competition_id?: string; grade_id?: string; season_id?: string; venue_id?: string; classification?: string; status_?: string } = {},
  ) => request<Match[]>(`/api/v1/workspaces/${w}/matches${qs(opts)}`),
  getMatch: (w: string, id: string) => request<MatchDetail>(`/api/v1/workspaces/${w}/matches/${id}`),
  matchSources: (w: string, id: string) =>
    request<{ sources: MatchSource[]; conflicts: MatchSourceConflict[] }>(`/api/v1/workspaces/${w}/matches/${id}/sources`),
  createMatch: (w: string, body: Record<string, unknown>) =>
    request<MatchDetail>(`/api/v1/workspaces/${w}/matches`, { method: "POST", body }),
  updateMatch: (w: string, id: string, body: Record<string, unknown>) =>
    request<Match>(`/api/v1/workspaces/${w}/matches/${id}`, { method: "PATCH", body }),
  setMatchClassification: (w: string, id: string, body: Record<string, unknown>) =>
    request<Match>(`/api/v1/workspaces/${w}/matches/${id}/classification`, { method: "POST", body }),
  setMatchResult: (w: string, id: string, body: Record<string, unknown>) =>
    request<Match>(`/api/v1/workspaces/${w}/matches/${id}/result`, { method: "POST", body }),
  // --- Phase 7.1: scorecard approval workflow (separate from match status) ---
  matchApproval: (w: string, id: string, action: "submit" | "approve" | "reject" | "reopen", reason?: string) =>
    request<Match>(`/api/v1/workspaces/${w}/matches/${id}/${action}`, { method: "POST", body: { reason: reason ?? null } }),
  bulkApproveMatches: (w: string, body: { match_ids: string[]; status: string; reason?: string }) =>
    request<{ updated: number; skipped: { match_id: string; reason: string }[] }>(`/api/v1/workspaces/${w}/matches/bulk-approve`, { method: "POST", body }),
  bulkStatusMatches: (w: string, body: { match_ids: string[]; status: string }) =>
    request<{ updated: number; skipped: { match_id: string; reason: string }[] }>(`/api/v1/workspaces/${w}/matches/bulk-status`, { method: "POST", body }),
  bulkClassifyMatches: (w: string, body: { match_ids: string[]; classification?: string; finals_stage?: string; verify_existing?: boolean }) =>
    request<{ updated: number; skipped: { match_id: string; reason: string }[] }>(`/api/v1/workspaces/${w}/matches/bulk-classify`, { method: "POST", body }),
  deleteMatch: (w: string, id: string) =>
    request<{ deleted: boolean; match_id: string }>(`/api/v1/workspaces/${w}/matches/${id}`, { method: "DELETE" }),
  bulkDeleteMatches: (w: string, body: { match_ids: string[] }) =>
    request<{ updated: number; skipped: { match_id: string; reason: string }[] }>(`/api/v1/workspaces/${w}/matches/bulk-delete`, { method: "POST", body }),
  setMatchTeam: (w: string, id: string, body: Record<string, unknown>) =>
    request<MatchTeam>(`/api/v1/workspaces/${w}/matches/${id}/teams`, { method: "POST", body }),
  setMatchToss: (w: string, id: string, body: Record<string, unknown>) =>
    request<Match>(`/api/v1/workspaces/${w}/matches/${id}/toss`, { method: "POST", body }),
  matchOfficials: (w: string, id: string) =>
    request<MatchOfficial[]>(`/api/v1/workspaces/${w}/matches/${id}/officials`),
  addMatchOfficial: (w: string, id: string, body: { person_id: string; role: string; sort_order?: number; notes?: string }) =>
    request<{ official_id: string }>(`/api/v1/workspaces/${w}/matches/${id}/officials`, { method: "POST", body }),
  removeMatchOfficial: (w: string, id: string, officialId: string) =>
    request<{ removed: string }>(`/api/v1/workspaces/${w}/matches/${id}/officials/${officialId}`, { method: "DELETE" }),
  getMatchConditions: (w: string, id: string) =>
    request<ResolvedConditions>(`/api/v1/workspaces/${w}/matches/${id}/conditions`),

  // --- Phase 6: innings ---
  listInnings: (w: string, matchId: string) =>
    request<Innings[]>(`/api/v1/workspaces/${w}/matches/${matchId}/innings`),
  createInnings: (w: string, matchId: string, body: Record<string, unknown>) =>
    request<Innings>(`/api/v1/workspaces/${w}/matches/${matchId}/innings`, { method: "POST", body }),
  updateInnings: (w: string, matchId: string, id: string, body: Record<string, unknown>) =>
    request<Innings>(`/api/v1/workspaces/${w}/matches/${matchId}/innings/${id}`, { method: "PATCH", body }),
  setInningsOfficialTotal: (w: string, matchId: string, id: string, body: Record<string, unknown>) =>
    request<Innings>(`/api/v1/workspaces/${w}/matches/${matchId}/innings/${id}/official-total`, { method: "POST", body }),
  getInningsTotals: (w: string, matchId: string, id: string) =>
    request<InningsTotals>(`/api/v1/workspaces/${w}/matches/${matchId}/innings/${id}/totals`),
  validateInnings: (w: string, matchId: string, id: string) =>
    request<Warnings>(`/api/v1/workspaces/${w}/matches/${matchId}/innings/${id}/validate`),

  // --- Phase 6: batting ---
  listBatting: (w: string, iid: string) =>
    request<BattingEntry[]>(`/api/v1/workspaces/${w}/innings/${iid}/batting`),
  createBatting: (w: string, iid: string, body: Record<string, unknown>) =>
    request<BattingEntry>(`/api/v1/workspaces/${w}/innings/${iid}/batting`, { method: "POST", body }),
  updateBatting: (w: string, iid: string, id: string, body: Record<string, unknown>) =>
    request<BattingEntry>(`/api/v1/workspaces/${w}/innings/${iid}/batting/${id}`, { method: "PATCH", body }),
  deleteBatting: (w: string, iid: string, id: string) =>
    request<void>(`/api/v1/workspaces/${w}/innings/${iid}/batting/${id}`, { method: "DELETE" }),
  reorderBatting: (w: string, iid: string, ordered_ids: string[]) =>
    request<BattingEntry[]>(`/api/v1/workspaces/${w}/innings/${iid}/batting/reorder`, { method: "POST", body: { ordered_ids } }),
  battingCard: (w: string, iid: string) =>
    request<Record<string, unknown>>(`/api/v1/workspaces/${w}/innings/${iid}/batting/card`),
  validateBatting: (w: string, iid: string) =>
    request<Warnings>(`/api/v1/workspaces/${w}/innings/${iid}/batting/validate`),
  // multi-fielder run-outs (R-3): additional involved fielders beyond the primary
  getRunOutFielders: (w: string, iid: string, id: string) =>
    request<DismissalFielder[]>(`/api/v1/workspaces/${w}/innings/${iid}/batting/${id}/run-out-fielders`),
  setRunOutFielders: (w: string, iid: string, id: string, fielders: { person_id: string; role?: string }[]) =>
    request<DismissalFielder[]>(`/api/v1/workspaces/${w}/innings/${iid}/batting/${id}/run-out-fielders`,
      { method: "PUT", body: { fielders } }),

  // --- Phase 6: bowling ---
  listBowling: (w: string, iid: string) =>
    request<BowlingEntry[]>(`/api/v1/workspaces/${w}/innings/${iid}/bowling`),
  createBowling: (w: string, iid: string, body: Record<string, unknown>) =>
    request<BowlingEntry>(`/api/v1/workspaces/${w}/innings/${iid}/bowling`, { method: "POST", body }),
  updateBowling: (w: string, iid: string, id: string, body: Record<string, unknown>) =>
    request<BowlingEntry>(`/api/v1/workspaces/${w}/innings/${iid}/bowling/${id}`, { method: "PATCH", body }),
  deleteBowling: (w: string, iid: string, id: string) =>
    request<void>(`/api/v1/workspaces/${w}/innings/${iid}/bowling/${id}`, { method: "DELETE" }),
  bowlingCard: (w: string, iid: string) =>
    request<Record<string, unknown>>(`/api/v1/workspaces/${w}/innings/${iid}/bowling/card`),
  validateBowling: (w: string, iid: string) =>
    request<Warnings>(`/api/v1/workspaces/${w}/innings/${iid}/bowling/validate`),

  // --- Phase 6: fall of wicket & partnerships ---
  listFow: (w: string, iid: string) =>
    request<FallOfWicket[]>(`/api/v1/workspaces/${w}/innings/${iid}/fall-of-wicket`),
  createFow: (w: string, iid: string, body: Record<string, unknown>) =>
    request<FallOfWicket>(`/api/v1/workspaces/${w}/innings/${iid}/fall-of-wicket`, { method: "POST", body }),
  updateFow: (w: string, iid: string, id: string, body: Record<string, unknown>) =>
    request<FallOfWicket>(`/api/v1/workspaces/${w}/innings/${iid}/fall-of-wicket/${id}`, { method: "PATCH", body }),
  deleteFow: (w: string, iid: string, id: string) =>
    request<void>(`/api/v1/workspaces/${w}/innings/${iid}/fall-of-wicket/${id}`, { method: "DELETE" }),
  listPartnerships: (w: string, iid: string) =>
    request<Partnership[]>(`/api/v1/workspaces/${w}/innings/${iid}/partnerships`),
  createPartnership: (w: string, iid: string, body: Record<string, unknown>) =>
    request<Partnership>(`/api/v1/workspaces/${w}/innings/${iid}/partnerships`, { method: "POST", body }),
  updatePartnership: (w: string, iid: string, id: string, body: Record<string, unknown>) =>
    request<Partnership>(`/api/v1/workspaces/${w}/innings/${iid}/partnerships/${id}`, { method: "PATCH", body }),
  deletePartnership: (w: string, iid: string, id: string) =>
    request<void>(`/api/v1/workspaces/${w}/innings/${iid}/partnerships/${id}`, { method: "DELETE" }),
  validatePartnerships: (w: string, iid: string) =>
    request<Warnings>(`/api/v1/workspaces/${w}/innings/${iid}/partnerships-validate`),
  derivePartnerships: (w: string, iid: string) =>
    request<Partnership[]>(`/api/v1/workspaces/${w}/innings/${iid}/partnerships/derive`, { method: "POST" }),

  // --- International Men's Cricket: match index + Update Management ---
  matchIndexSummary: (w: string) =>
    request<MatchIndexSummary>(`/api/v1/workspaces/${w}/match-index/summary`),
  matchIndexCoverage: (w: string, format: string, period = "all") =>
    request<MatchIndexCoverage>(`/api/v1/workspaces/${w}/match-index/coverage${qs({ format, period })}`),
  schedulerTasks: (w: string) =>
    request<SchedulerTask[]>(`/api/v1/workspaces/${w}/scheduler/tasks`),
  schedulerRuns: (w: string, taskId: string, limit = 50) =>
    request<SchedulerTaskRun[]>(`/api/v1/workspaces/${w}/scheduler/tasks/${taskId}/runs${qs({ limit })}`),
  schedulerRunNow: (w: string, taskId: string) =>
    request<SchedulerRunResult>(`/api/v1/workspaces/${w}/scheduler/tasks/${taskId}/run-now`, { method: "POST" }),
  schedulerPause: (w: string, taskId: string, value: boolean) =>
    request<SchedulerTask>(`/api/v1/workspaces/${w}/scheduler/tasks/${taskId}/pause`, { method: "POST", body: { value } }),
  schedulerEnable: (w: string, taskId: string, value: boolean) =>
    request<SchedulerTask>(`/api/v1/workspaces/${w}/scheduler/tasks/${taskId}/enable`, { method: "POST", body: { value } }),
  intlStatsMeta: (w: string) =>
    request<IntlStatsMeta>(`/api/v1/workspaces/${w}/intl-stats/formats`),
  intlCareer: (w: string, personId: string) =>
    request<IntlCareer>(`/api/v1/workspaces/${w}/intl-stats/career/${personId}`),
  intlLeaders: (w: string, fmt: string, discipline: string,
                opts: { limit?: number; order_by?: string } = {}) =>
    request<IntlLeaderRow[]>(`/api/v1/workspaces/${w}/intl-stats/leaders/${fmt}/${discipline}${qs(opts)}`),
  cricsheetSummary: (w: string) =>
    request<CricsheetSummary>(`/api/v1/workspaces/${w}/cricsheet/summary`),
  cricsheetImports: (w: string, statusFilter?: string, limit = 200) =>
    request<CricsheetImportRow[]>(`/api/v1/workspaces/${w}/cricsheet/imports${qs({ status_filter: statusFilter, limit })}`),
  cricsheetControl: (w: string, fmt: string, action: "start" | "pause" | "resume" | "cancel") =>
    request<CricsheetBackfill>(`/api/v1/workspaces/${w}/cricsheet/backfills/${fmt}/${action}`, { method: "POST" }),
  cricsheetIdentityReviews: (w: string, statusFilter = "pending") =>
    request<IdentityReviewRow[]>(`/api/v1/workspaces/${w}/cricsheet/identity-reviews${qs({ status_filter: statusFilter })}`),
  intlGaps: (w: string) =>
    request<IntlGapsResponse>(`/api/v1/workspaces/${w}/intl-reconstruction/gaps`),
  intlReconstructionControl: (w: string, fmt: string, action: "start" | "pause" | "resume" | "cancel") =>
    request<ReconstructionBackfill>(`/api/v1/workspaces/${w}/intl-reconstruction/backfills/${fmt}/${action}`, { method: "POST" }),
};
