# 02: Fixed-Dimension Right Utility Toggles and State-Transition Stability

**What to build:** Enforce fixed square bounding dimensions (`32px × 32px` centered flex containers) and consistent typography sizing on the stateful utility buttons in the right section of the bottom-docked player—specifically the Starred toggle (`⭐` / `☆`) and the Mute toggle (`🔊` / `🔇`)—across both initial render and dynamic state transitions. This guarantees that toggling Starred or Mute states never introduces 1–2px horizontal micro-jitter into the player dock layout. Verify the dimensional stability contracts in the automated UI refinements test suite.

**Blocked by:** 01: Fixed-Width Left Metadata Column and Dynamic Full-Text Hover Tooltips

**Status:** resolved

- [x] Mute toggle button in the bottom-docked player enforces a fixed square bounding box (`w-8 h-8 flex items-center justify-center flex-shrink-0`) so switching between unmuted (`🔊`) and muted (`🔇`) glyphs never alters button width
- [x] Starred toggle button in the bottom-docked player enforces a fixed square bounding box (`w-8 h-8 flex items-center justify-center flex-shrink-0`) in its initial markup
- [x] Dynamic state updates to the Starred toggle button (both when loading a Track and when toggling Starred status) preserve the fixed square bounding box (`w-8 h-8 flex items-center justify-center flex-shrink-0`) and identical font sizing across Starred (`⭐`) and unstarred (`☆`) states
- [x] Automated tests in the UI refinements test suite verify that both initial markup and runtime class assignments for the Starred and Mute toggles maintain fixed square geometry
