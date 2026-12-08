# 01: Studio RYB Three-Primary-Color Waveform and Translucent Played Regions

**What to build:** Upgrade the shared 3-band waveform rendering across both the **Floating Deck** main waveform and **Release List View** lazy mini waveforms from low-contrast cool tones to a clear, palette-harmonized Studio RYB three-primary-color palette (warm rose red for Low, amber gold for Mid, electric cyan for High in Dark theme, with high-contrast deeper counterparts in Light theme). Preserve translucent primary colors in played regions instead of flattening them to solid gray, rebalance stacked vertical band weights to `46% / 32% / 22%` so compact mini waveforms stay crisp, and add an explanatory color legend tooltip on the **Floating Deck** waveform container.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] Dark theme 3-band waveforms render unplayed bars using warm rose red (`#f43f5e`) for Low, amber gold (`#fbbf24`) for Mid, and electric cyan (`#22d3ee`) for High across both the **Floating Deck** main waveform and **Release List View** mini waveforms.
- [x] Light frosted-glass theme 3-band waveforms render unplayed bars using high-contrast deeper RYB counterparts (`#e11d48` Low, `#d97706` Mid, `#0891b2` High) so all three bands stay clearly legible on light surfaces.
- [x] Already-played waveform regions retain all three primary colors at reduced opacity (~32%–38% alpha) rather than turning monochrome gray, keeping drum/section structure readable behind the playhead in both themes.
- [x] Bottom-aligned stacked bar heights use balanced `46% / 32% / 22%` (Low / Mid / High) vertical proportions so Mid and High bands remain clearly visible even at `28px` mini-waveform height.
- [x] The **Floating Deck** waveform container exposes a descriptive hover tooltip (`低頻=紅 · 中頻=黃 · 高頻=青`) explaining the color mapping.
- [x] Behavioral tests through the shared Node VM harness verify Canvas 2D fill colors and draw operations for Dark theme, Light theme, played vs unplayed regions, and **Release List View** mini waveforms.
