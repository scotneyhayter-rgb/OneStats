// @vitest-environment jsdom
/**
 * Interaction tests for the universal Create Person wizard (Stage 7): launching it from a person
 * selector's "Create New Person" action, the context title, returning the new person to the
 * originating field, reusing an existing identity (no duplicate), and cancelling without creating.
 */
import { useState } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

const H = vi.hoisted(() => ({
  listPeople: vi.fn(), createPerson: vi.fn(), addPersonRole: vi.fn(), identityCandidates: vi.fn(),
  listOrganisations: vi.fn(), createAffiliation: vi.fn(),
}));
vi.mock("../../lib/api", () => ({ ApiError: class ApiError extends Error {}, api: { ...H } }));

// the wizard reads the current workspace to decide club-vs-country affiliation labelling
const WS = vi.hoisted(() => ({ current: { id: "w", name: "RMCC", type: "club" } as { id: string; name: string; type: string } }));
vi.mock("../../lib/workspace-context", () => ({ useWorkspace: () => ({ current: WS.current }) }));

import { PlayerSelect } from "./PlayerSelect";

const NAMES: Record<string, string> = { new1: "Tony Cacciola", ex1: "Tony Caccia" };
function Harness({ onChange, roleLabel }: { onChange: (id: string | null) => void; roleLabel?: string }) {
  const [value, setValue] = useState<string | null>(null);
  return (
    <PlayerSelect workspaceId="w" value={value} nameOf={(id) => (id ? NAMES[id] ?? null : null)}
      onChange={(id) => { setValue(id); onChange(id); }} onPersonLoaded={() => {}}
      aria-label="Batter 1" roleLabel={roleLabel} />
  );
}

async function openCreate(user: ReturnType<typeof userEvent.setup>, typed: string) {
  await user.click(screen.getByRole("button", { name: "Batter 1" }));
  await user.type(await screen.findByPlaceholderText(/Search player/i), typed);
  await user.click(await screen.findByRole("option", { name: /Create New Person/i }));
  return screen.findByRole("dialog");
}

const CLUBS = [
  { id: "c1", name: "Northside CC", short_name: null, kind: "club", is_historical: false, status: "active", notes: null, merged_into_id: null, source_system: null, source_ref: null },
  { id: "c2", name: "Riverside CC", short_name: null, kind: "club", is_historical: false, status: "active", notes: null, merged_into_id: null, source_system: null, source_ref: null },
  { id: "a1", name: "District Association", short_name: null, kind: "association", is_historical: false, status: "active", notes: null, merged_into_id: null, source_system: null, source_ref: null },
];
const COUNTRIES = [
  { id: "n1", name: "Australia", short_name: "AUS", kind: "intl_team", is_historical: false, status: "active", notes: null, merged_into_id: null, source_system: null, source_ref: null },
  { id: "n2", name: "England", short_name: "ENG", kind: "intl_team", is_historical: false, status: "active", notes: null, merged_into_id: null, source_system: null, source_ref: null },
];
beforeEach(() => {
  Object.values(H).forEach((fn) => fn.mockReset());
  WS.current = { id: "w", name: "RMCC", type: "club" };
  H.listOrganisations.mockResolvedValue(CLUBS);   // club picker source
  H.createAffiliation.mockResolvedValue({});
});
afterEach(cleanup);

describe("universal Create Person wizard", () => {
  it("launches from the selector with the context title and prefilled name, and returns the new person", async () => {
    H.listPeople.mockResolvedValue([]);           // no existing matches
    H.createPerson.mockResolvedValue({ id: "new1" });
    H.identityCandidates.mockResolvedValue([]);
    const onChange = vi.fn();
    const user = userEvent.setup();
    render(<Harness onChange={onChange} roleLabel="Player" />);

    const dialog = await openCreate(user, "Tony Cacciola");
    expect(within(dialog).getByText("Create Player")).toBeTruthy();            // context title
    expect((within(dialog).getByLabelText(/Name/i) as HTMLInputElement).value).toBe("Tony Cacciola"); // prefilled

    await user.click(within(dialog).getByRole("button", { name: /Create Person/i }));
    await waitFor(() => expect(H.createPerson).toHaveBeenCalled());
    expect((H.createPerson.mock.calls[0][1] as { display_name: string }).display_name).toBe("Tony Cacciola");
    await waitFor(() => expect(onChange).toHaveBeenCalledWith("new1"));        // returned to the field
    await waitFor(() => expect(screen.getByRole("button", { name: "Batter 1" }).textContent).toContain("Tony Cacciola"));
  });

  it("offers an existing identity for reuse instead of creating a duplicate", async () => {
    // a person with a similar name already exists — the wizard must surface it for reuse
    H.listPeople.mockResolvedValue([
      { id: "ex1", display_name: "Tony Caccia", status: "active", is_junior: false, privacy_protected: false, dob: null, dob_precision: "unknown", notes: null, merged_into_id: null },
    ]);
    H.addPersonRole.mockResolvedValue({});
    H.identityCandidates.mockResolvedValue([]);
    const onChange = vi.fn();
    const user = userEvent.setup();
    render(<Harness onChange={onChange} />);
    const dialog = await openCreate(user, "Tony Cacc");
    await within(dialog).findByText(/Possible existing people/i);
    await user.click(within(dialog).getByRole("button", { name: /Use existing: Tony Caccia/i }));
    await waitFor(() => expect(onChange).toHaveBeenCalledWith("ex1"));
    expect(H.createPerson).not.toHaveBeenCalled();  // reused, not duplicated
  });

  it("records a club affiliation for the chosen club when creating a person", async () => {
    H.listPeople.mockResolvedValue([]);
    H.createPerson.mockResolvedValue({ id: "new1" });
    H.identityCandidates.mockResolvedValue([]);
    const user = userEvent.setup();
    render(<Harness onChange={() => {}} roleLabel="Player" />);
    const dialog = await openCreate(user, "Tony Cacciola");

    await user.click(await within(dialog).findByRole("button", { name: /Northside CC/i }));  // pick a club
    await user.click(within(dialog).getByRole("button", { name: /Create Person/i }));

    await waitFor(() => expect(H.createAffiliation).toHaveBeenCalled());
    const body = H.createAffiliation.mock.calls[0][1] as { person_id: string; organisation_id: string; role: string };
    expect(body).toMatchObject({ person_id: "new1", organisation_id: "c1", role: "player" });
  });

  it("lists association organisations alongside clubs in the affiliation picker", async () => {
    H.listPeople.mockResolvedValue([]);
    H.identityCandidates.mockResolvedValue([]);
    const user = userEvent.setup();
    render(<Harness onChange={() => {}} roleLabel="Player" />);
    const dialog = await openCreate(user, "Tony Cacciola");
    // the association appears as a selectable affiliation, tagged so it is distinguishable from a club
    const assoc = await within(dialog).findByRole("button", { name: /District Association/i });
    expect(assoc).toBeTruthy();
    expect(within(dialog).getByText(/^association$/i)).toBeTruthy();
    // and it still filters by the same substring box
    await user.type(within(dialog).getByLabelText(/Filter clubs/i), "district");
    await waitFor(() => expect(within(dialog).queryByRole("button", { name: /Northside CC/i })).toBeNull());
    expect(within(dialog).queryByRole("button", { name: /District Association/i })).toBeTruthy();
  });

  it("affiliates to a country (intl_team) instead of a club in an international workspace", async () => {
    WS.current = { id: "w", name: "International Men's Cricket", type: "international" };
    H.listOrganisations.mockResolvedValue(COUNTRIES);
    H.listPeople.mockResolvedValue([]);
    H.createPerson.mockResolvedValue({ id: "new1" });
    H.identityCandidates.mockResolvedValue([]);
    const user = userEvent.setup();
    render(<Harness onChange={() => {}} roleLabel="Player" />);
    const dialog = await openCreate(user, "Don Bradman");

    // the field is labelled for countries, filters countries, and lists the national sides
    expect(within(dialog).getByText(/Country \/ National team/i)).toBeTruthy();
    expect(within(dialog).getByLabelText(/Filter countries/i)).toBeTruthy();
    await user.click(await within(dialog).findByRole("button", { name: /Australia/i }));  // pick a country
    await user.click(within(dialog).getByRole("button", { name: /Create Person/i }));

    await waitFor(() => expect(H.createAffiliation).toHaveBeenCalled());
    const body = H.createAffiliation.mock.calls[0][1] as { person_id: string; organisation_id: string };
    expect(body).toMatchObject({ person_id: "new1", organisation_id: "n1" });
  });

  it("cancelling creates nothing", async () => {
    H.listPeople.mockResolvedValue([]);
    const user = userEvent.setup();
    render(<Harness onChange={() => {}} />);
    const dialog = await openCreate(user, "Nobody");
    await user.click(within(dialog).getByRole("button", { name: /Cancel/i }));
    expect(H.createPerson).not.toHaveBeenCalled();
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  });
});
