# Awards Centre — Trophy Graphic Asset Manifest

**Status: representative placeholders only — professional artwork OUTSTANDING.** This is the honest
coverage statement required by Master Spec §6.8 and Part 25. OneStats does **not** present any seeded
graphic as finished professional trophy artwork or as an authentic photograph.

## What is shipped (Phase 3)

A shared, deterministic **SVG placeholder library** (`designs.seed_placeholder_library`): for every
award category it seeds **four genuinely distinct** placeholder designs (different shape/material), each
stored in `trophy_graphic_asset` with:

- `asset_kind = 'placeholder_svg'`
- `is_artwork_outstanding = true`
- authenticity label *"Representative placeholder (artwork outstanding)"*

The placeholders are drawn inline by the `TrophyGraphic` renderer from `shape` + `material` (cup, shield,
figurine, medal, plaque, crystal, pennant, flag, banner) with a period tint. Award/player names, years
and logos are rendered **deterministically** as text/markup over the shape — never baked into a
generated image (Master §6: no generative model for exact wording/logos).

## Coverage requirement (Master Part 5)

Minimum **four** genuinely distinct, historically appropriate designs **per award category per design
period** (six+ preferred), across every category incl. premiership cups/shields/pennants/flags/banners/
medals. The live, honest status is produced by `GET /awards/design-coverage` (`designs.coverage_matrix`),
which reports, per category: designs available, real (non-placeholder) artwork count, placeholders, and
whether the minimum is met — and overall `professional_artwork_outstanding`.

Categories covered by the seed: major, batting, bowling, fielding, wicketkeeping, development,
club_champion, best_and_fairest, membership, life_membership, service, admin, volunteer, milestone,
memorial, perpetual, premiership_cup, premiership_shield, premiership_pennant, premiership_flag,
premiership_banner, premiership_medal, custom.

## Outstanding (requires separate production / upload)

1. **Period-specific professional artwork** — the seeded placeholders are period-agnostic; genuinely
   period-appropriate designs per Part 5's nine periods (Early Heritage → Modern Premium) are outstanding.
2. **Actual trophy photographs & verified historical designs** — uploaded via the Design Studio against
   `media_asset` (`asset_kind` `photograph` / `verified_historical` / `verified_reproduction`). These
   take precedence over placeholders in `designs.list_assets` ordering and the §5 assignment priority.

### Image-generation spec (for whoever produces real art)
Transparent-background PNG/WebP (and SVG where clean), consistent perspective and lighting, realistic
materials, readable nameplate zone, report-optimised and web-optimised variants, with provenance and
licensing recorded on the asset. Until supplied, the coverage report must continue to show
`professional_artwork_outstanding: true` and the UI must keep the placeholder authenticity badge.
