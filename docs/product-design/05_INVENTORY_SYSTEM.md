# 05 · Hardware inventory

Screens:
- `*-desktop-inventory.png` (list);
- `*-inventory-grid.png`;
- `*-inventory-rel.png` (relationships);
- `*-device_AC-0001.png` (detail).

Prototype route: `#/inventory`, `#/device/<id>`.

## 1. What is an inventory item

One record per **physical unit**, with a unique asset ID. Two units of one model are two records that share a model, so firmware, maintenance and captures attach to the unit that was actually on the bench. AC-0001 and AC-0002 are two F-35 units (AC-0002 is a SIMULATED instance added to show this).

| Kind | Prefix | Examples in the prototype |
|---|---|---|
| Aircraft / RC vehicle | `AC-` | SAYZON/Park10 F-35, SAYZON P-51 |
| Transmitter | `TX-` | FrSky Taranis Q X7 (EdgeTX) |
| RF module | `RF-` | iRangeX IRX4 Plus (MULTI, R2 image) |
| Instrument (receivers, analyzers, dongles) | `INS-` | two IRX4 Plus running hdng-rx; Sonoff dongle |
| Dev board, sensor | `DEV-`, `SEN-` | (none recorded) |
| Accessory | `ACC-` | powered USB hub (SIMULATED) |
| Firmware image | `FW-` | lives in the Firmware library and is linked from devices |

IDs are assigned once and never reused. Import maps external IDs into an `aliases` field rather than renumbering.

## 2. Record fields

| Field | Notes |
|---|---|
| id, kind, model, instance label, revision | `rev` may be `unknown`, which is shown as unknown and never guessed |
| status, location, tags | status: in use, available, spare, retired, under repair |
| specs[] | **each spec carries its own provenance** (see §3) and a source path |
| photos[] | optional; until one exists, the card shows a neutral illustration labelled "ILLUSTRATION · no photo on file" |
| firmware (current) + firmware history[] | links to `FW-` records by hash; history is append-only |
| protocol / capabilities | only what a cited source states (profile JSON, capability file, capture) |
| connections | e.g. RF-0001 *in* TX-0001 bay; INS-0001 *on* hub port 1 |
| maintenance and calibration[] | dated entries with provenance |
| used in projects / experiments / captures | computed from project and capture records, never typed by hand |
| notes | free text, provenance OPERATOR |

## 3. Verified vs operator-entered vs inferred

Every value is tagged with `.pv` and a tooltip:

| Tag | Meaning | Example |
|---|---|---|
| VERIFIED | Taken from a repository file (path shown). The app did not re-measure it. | F-35 bind channel 28, from `hopdiag-ng/profiles/f35_v13.json` |
| OPERATOR | Typed by a person | Device location, status |
| INFERRED | Derived by analysis; may be wrong | F-35 A0 period 15,919 µs, from the A048 grid fit |
| SIMULATED | Invented for the prototype | Accessory ACC-0001; example maintenance entries |

**No capability is invented.** A device's capability list holds only values with a VERIFIED or INFERRED source. Fields that are not established display "not recorded"; for example, firmware history for AC-0001 shows "No firmware recorded for this device."

RF-capable items carry the `⚡ capable` status everywhere they appear, including in project equipment lists and the inspector's "RF-capable devices on bench".

In this prototype, OPERATOR entries stand in for operator entry. Locations and statuses were written for the prototype, and the real values come from the user.

## 4. Views

- **List (default).** Dense table: ID, kind, model, instance, firmware, status, location, record provenance. Sortable, with sticky headers.
- **Grid.** Cards with photo or illustration, ID, model, instance and status. Useful on tablet and for physical identification.
- **Relationships.** SVG map; an edge links devices used together in a project. In production, edges also come from connections (bay, port) and captures.
- **Detail.**
  - Specs with provenance.
  - Firmware history.
  - Maintenance and calibration.
  - Used in.
  - **Other instances of this model.**
  - Notes.
  - Actions: Edit, Add maintenance.
  - Flashing is deliberately absent.

## 5. Search, filter, tags, import and export

- Search matches ID, model, instance and tag. The palette also finds devices.
- Kind filter (segmented control). Production adds status, location and tag facets.
- **Export JSON** writes the inventory with provenance.
- **Import JSON:**
  - never overwrites an existing ID;
  - shows a diff and asks for confirmation;
  - imported values arrive as OPERATOR unless they cite a source.
- Storage remains local JSON under the data folder. It needs no database server, and hosted mode uses the same files per account.
