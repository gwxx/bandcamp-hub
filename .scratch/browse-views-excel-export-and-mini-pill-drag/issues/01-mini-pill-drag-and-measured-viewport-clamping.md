# 01: Floating Deck Mini Pill Dragging & Measured Viewport Clamping

**What to build:** Enable users to drag and reposition the **Floating Deck** freely when collapsed into `Mini Pill` mode by grabbing any non-button area of the pill, while ensuring transport, expand, and close buttons never misfire as drag gestures. Share persisted coordinates across `Mini Pill`, `Compact Deck`, and `Full Deck` in client storage, and clamp the player within the visible viewport using its actual rendered dimensions whenever dragged, resized, or expanded from `Mini Pill` near screen edges.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] Dragging any non-interactive area of the **Floating Deck** in `Mini Pill` mode smoothly repositions the player window and applies a small movement threshold so plain clicks do not trigger micro-drags.
- [x] Clicking or pressing on interactive controls inside `Mini Pill` (play/pause, restore/expand, close) executes only the button's action and never initiates a drag gesture or alters stored coordinates.
- [x] `Mini Pill`, `Compact Deck`, and `Full Deck` read and write the same persisted coordinate record in client storage so position carries across mode switches and full page reloads.
- [x] Expanding from `Mini Pill` (e.g., parked at the bottom-right corner) into `Compact Deck` or `Full Deck`, unhiding the player, or resizing the browser window clamps `left` and `top` within the visible viewport using the expanded player's actual rendered width and height rather than a fixed fallback height that could leave tall `Full Deck` states partially off-screen.
- [x] End-to-end player harness tests cover `Mini Pill` non-button drag, button click non-drag isolation, shared storage persistence across reloads, and viewport clamping when expanding from screen edges.
