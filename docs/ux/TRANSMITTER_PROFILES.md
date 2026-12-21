# Transmitter profiles

Code: `hopdiag-ng/app/ux/transmitter.js` (`PROFILES`, `STICK_MODES`, `locate`, `stickAction`, `switchAction`, `trimAction`, `svg`, `mount`).

## Principles

* Profiles describe the transmitter **the operator is holding**. That is not necessarily the Q X7. In Collections
  capture sessions, the operator usually holds the stock transmitter being studied (for example a SAYZON toy
  transmitter). The Q X7 with the IRX4 Plus is the instrument in the P51 R2 workflow.
* Only facts with a published source are drawn as identified controls. Placement that is not sourced is drawn
  schematically, and the graphic says so ("switch/button placement schematic, identify by label"). Instructions
  always name the control (SA, SB, …) and never rely on its position alone.
* **Stick mode** (1–4) decides which physical stick and axis carries a flight function. **Channel order** (AETR, TAER,
  RETA) is only how outputs are numbered. It is stored for context and never used to pick a stick (unit test
  "channel order never changes the physical stick").
* If the stick mode is not set, or a control has no standard function (e.g. a toy's `steering`), no directional
  graphic is shown. The card says what to set and links to the settings.

## FrSky Taranis Q X7 (`frsky-qx7`)

Sources: the FrSky 2.4GHz ACCST Taranis Q X7 Manual and the Taranis Q X7/X7S ACCESS Manual v1.0 (switch default
settings and layout pages). The George Hawkins "arf-drone" transmitter notes confirm that SA and SB are the upper-left
pair.

| Control | Verified | Drawn |
|---|---|---|
| SA | 3 positions, short lever | upper left |
| SB | 3 positions, long lever | upper left |
| SC | 3 positions, long lever | upper right |
| SD | 3 positions, short lever | upper right |
| SF | 2 positions (short lever ACCST, long lever ACCESS) | upper left, outer |
| SH | 2 positions, momentary, long lever | upper right, outer |
| S1, S2 | pots | top centre-left / centre-right |
| Trims | digital trims, one per stick axis | beside/below each gimbal (**schematic**) |
| MENU, PAGE, EXIT, ENT encoder | present | cluster under the LCD (**schematic**) |
| Power | present | centre (**schematic**) |
| External module bay | rear | labelled box at the top edge, with the module name you set (e.g. "iRangeX IRX4 Plus (MULTI)") |

Not drawn because they are unverified: the left/right order within each switch pair, J1–J4 axis labels, and lever
lengths in the graphic.

## Generic two-stick (`generic-2stick`)

Two gimbals only, for stock toy transmitters. No switches, trims or buttons are drawn. Those steps fall back to text
cards.

## Stick modes

| Mode | Left stick vertical | Left horizontal | Right vertical | Right horizontal |
|---|---|---|---|---|
| 1 | elevator | rudder | throttle | aileron |
| 2 | throttle | rudder | elevator | aileron |
| 3 | elevator | aileron | throttle | rudder |
| 4 | throttle | aileron | elevator | rudder |

## Position semantics (taken from the engine, `engine.py` `_POS_TEXT`, `_UD_TEXT`, `CONTROL_STEPS`)

* Centred horizontal controls: `left`/`right` = full travel; `half_left`/`half_right` = half travel.
* Elevator/pitch: the engine says **FORWARD** (away from you) for `left` and **BACK** for `right`. The graphic follows
  the engine's words.
* Throttle: rest = low. `quarter`, `half` and `full` are drawn from the bottom.
* Other one-way controls: the engine does not say which end is rest, so the graphic is withheld.

A test (`test_guidance_units.js`) parses every stick prompt the engine actually generates (`engine_prompts.json`,
regenerated from `engine.py`) and checks that the drawn direction equals the direction stated in the sentence, in all
four modes.

## Adding a profile

Add an entry to `PROFILES` with `sources`, `verified` and `schematic`. Then add a unit test for its switch list and
position counts, as the Q X7 test does.
