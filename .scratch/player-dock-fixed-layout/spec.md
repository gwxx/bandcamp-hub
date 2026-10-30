# Spec: Player Dock Fixed Layout and Stationary Transport Controls

Status: ready-for-agent

## Problem Statement

Curators and DJs auditioning a Weekly Digest in Bandcamp Hub experience horizontal layout jitter in the bottom-docked player whenever switching between a Track or Release with different metadata lengths:

1. **Dynamic Left Metadata Container Width**: The left metadata section of the bottom-docked player currently applies only a maximum width constraint (`320px`) without locking a fixed width. When a Track or Release has a short title and artist name, the left container shrinks; when a Track or Release has a long title or displays the multi-track counter badge, the left container expands up to its maximum boundary.
2. **Shifting Primary Play and Transport Controls**: Because the bottom-docked player distributes horizontal space across its three sections (left metadata, center transport controls and progress bar, right utility controls), any width variation in the left metadata section shifts the horizontal starting position of the center transport section. Consequently, the Play/Pause button, Previous/Next Track buttons, and 10-second seek buttons jump left and right across the screen as the user auditions different works, breaking muscle memory during rapid mouse or hybrid mouse-keyboard curation.
3. **Hidden Full Metadata on Truncated Titles**: When a long Track title, Release title, or artist name is truncated with an ellipsis inside the left metadata container, hovering over the text currently displays only a static action hint rather than revealing the full, untruncated Track/Release title and artist name.
4. **Micro-Jitter on Right Utility Glyph Swaps**: Utility buttons on the right side of the player dock that swap text/emoji glyphs across states (such as the Starred toggle switching between `⭐` and `☆`, and the Mute toggle switching between `🔊` and `🔇`) lack fixed square bounding dimensions, allowing minor width fluctuations on state changes.

## Solution

Lock the horizontal geometry of the bottom-docked player so that the transport controls—and specifically the primary Play/Pause icon—remain completely stationary regardless of Track or Release title length, artist name length, multi-track badge visibility, or utility button state:

1. **Fixed-Width Left Metadata Column**: Lock the left metadata text container to a fixed width of `320px` (matching its existing `320px` maximum width ceiling) with strict flex-shrink and minimum-width guards (`min-w-0`), ensuring the left section always occupies the exact same horizontal footprint whether displaying a 2-character title or a 100-character title.
2. **Internal Multi-Track Badge Containment**: Constrain the title row flex container so that showing or hiding the multi-track indicator badge (`1/N`) dynamically adjusts only the available truncation width of the Track/Release title inside the fixed `320px` box, never expanding the outer metadata column.
3. **Single-Line Ellipsis with Dynamic Full-Text Hover Tooltips**: Preserve clean single-line ellipsis truncation (`...`) for overflowing Track/Release titles and artist names, and dynamically populate native hover tooltips (`title` attributes) with the complete Track/Release title and artist name alongside the existing action hint whenever a Track is loaded.
4. **Fixed-Dimension Right Utility Toggles**: Enforce fixed square bounding boxes (`32px × 32px` centered flex containers) and consistent typography sizing across stateful utility buttons on the right side of the dock (Starred and Mute toggles), eliminating horizontal micro-jitter when glyphs change.

## User Stories

1. As a DJ rapidly auditioning Releases in a Weekly Digest, I want the Play/Pause button in the bottom-docked player to remain in the exact same horizontal screen position across every Track, so that I can click it repeatedly without chasing a moving target.
2. As a music curator clicking through Tracks with varying title lengths, I want the Rewind 10s, Previous Track, Next Track, and Fast-Forward 10s buttons to stay stationary, so that my cursor can remain anchored over the transport cluster during high-speed triage.
3. As a curator switching between a single-track Release and a multi-track Release, I want the appearance or disappearance of the multi-track counter badge (`1/N`) to be absorbed within the fixed left metadata width, so that the center transport controls never shift horizontally.
4. As a listener playing a Release with a very short title and artist name (e.g., 2–3 characters), I want the left metadata area to maintain its full reserved `320px` width, so that the center transport bar does not pull toward the left edge of the viewport.
5. As a listener playing a Release with an exceptionally long Track title and Release title, I want the title text to truncate cleanly on a single line with an ellipsis (`...`) at the `320px` boundary, so that it never wraps to a second line or pushes adjacent player controls.
6. As a listener playing a Release with a long artist or label name, I want the artist line in the player dock to truncate cleanly on a single line with an ellipsis (`...`), so that the vertical height and horizontal width of the player dock remain constant.
7. As a curator inspecting a truncated Track and Release title in the bottom-docked player, I want to hover my cursor over the title to see a tooltip containing the full, untruncated Track/Release title along with the drawer/scroll action hint, so that I can read the complete title without opening the drawer or leaving my current scroll position.
8. As a curator inspecting a truncated artist name in the bottom-docked player, I want to hover my cursor over the artist link to see a tooltip containing the full artist name along with the external link hint, so that I can identify all credited artists at a glance.
9. As a curator toggling a Release between Starred (`⭐`) and unstarred (`☆`) in the bottom-docked player, I want the Starred button to maintain a fixed width and height across both states, so that toggling Starred status never causes a 1–2px horizontal shift in the dock layout.
10. As a listener toggling audio between Muted (`🔇`) and unmuted (`🔊`), I want the Mute button to occupy a fixed width and height in both states, so that the volume slider and adjacent controls remain rock-solid.
11. As a DJ using the linear progress bar and fractional cue buttons (`1/3`, `1/2`, `2/3`) alongside the BPM popover trigger, I want the entire center control column to maintain a stable left and right boundary across Track transitions, so that scrubbing and tempo inspection feel predictable and anchored.

## Implementation Decisions

### 1. Fixed Left Metadata Geometry
- Retain the existing three-column flexbox architecture of the bottom-docked player (left vinyl + metadata, center transport + progress bar, right utility controls).
- Upgrade the left metadata text wrapper from a variable-width container with only an upper bound (`min-w-0 max-w-xs`) to a strictly fixed-width container (`w-80 max-w-xs min-w-0`, corresponding to `320px`).
- Add `min-w-0` to the inner flex row wrapping the title trigger button and the multi-track counter badge (`1/N`), and ensure the title button itself enforces `min-w-0 truncate` so flexbox shrinks the text node rather than expanding the parent container when the `flex-shrink-0` multi-track badge is displayed.

### 2. Dynamic Hover Tooltip Synchronization
- Whenever a Track is loaded into the player dock, compute the display title string (`"{Track Title} ({Release Title})"` for multi-track Releases, or `"{Release Title}"` for single-track Releases).
- Dynamically set the `title` attribute of the dock title button to include the full display title followed by the interaction hint (`"{Full Display Title} — 點擊展開全曲目清單並捲動至卡片"`).
- Dynamically set the `title` attribute of the dock artist link to include the full artist name followed by the navigation hint (`"{Artist Name} — 前往藝人頁面"`).

### 3. Right Utility Button Dimensional Stability
- Assign fixed square geometry (`w-8 h-8 flex items-center justify-center flex-shrink-0`) to the Mute button and the Starred toggle button in both initial markup and dynamic JavaScript class updates.
- Ensure that runtime state updates to the Starred button preserve identical font sizing and bounding dimensions between the Starred (`⭐`) and unstarred (`☆`) states so the right utility cluster width remains invariant.

## Testing Decisions

- **What Makes a Good Test**: Tests should verify observable structural and behavioral contracts—specifically that the left metadata container enforces a fixed `320px` width alongside truncation guards, that dynamic tooltip strings include full Track/Release and artist metadata on playback, and that stateful utility buttons preserve fixed dimensions—without coupling to unrelated styling details.
- **Single Testing Seam**: All automated verifications will be added to the existing UI and client behavior contract test suite (`TestUIRefinements`), which serves as the project's single high-level seam for frontend template and client logic invariants.
- **Prior Art**: Follows the established regression guardrail pattern in `TestUIRefinements` (such as `test_player_dock_full_width_docked_at_bottom`, `test_bpm_panel_has_standardized_w80_width`, and `test_transport_seek_buttons_enlarged_two_steps`).

## Out of Scope

- Changing the overall three-section visual arrangement of the bottom-docked player (such as moving the transport buttons above the progress bar).
- Auto-scrolling marquee animations or multi-line text wrapping for long Track or Release titles in the bottom-docked player.
- Modifying the card grid layout or the expandable multi-track drawer geometry.

## Further Notes

- Keeping `max-w-xs` alongside `w-80` (`320px`) preserves full backward compatibility with existing layout regression assertions while enforcing a rigid lower and upper width bound of `320px`.
