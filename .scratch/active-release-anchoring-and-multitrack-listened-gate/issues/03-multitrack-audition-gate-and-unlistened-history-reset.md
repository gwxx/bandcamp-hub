# 03: Multi-Track Full-Release Audition Gate & Unlistened History Reset

**What to build:**
Prevent multi-track **Releases** from prematurely turning **Listened** after playing only the first **Track** by requiring full playable **Track** coverage in **Audition History** alongside the effective playback threshold. When the currently playing **Track** satisfies the effective playback threshold (30 seconds of cumulative unpaused play or valid short-track completion), promote the **Active Release** to pending **Listened** if and only if every playable **Track** (excluding locked unstreamable **Tracks**) in that **Release** has been recorded in **Audition History**. Playing earlier **Tracks** or jumping directly to the final **Track** without auditing the other playable **Tracks** dims only the sampled **Tracks** in **Audition History** while keeping the **Release** unlistened. Whenever a user manually toggles a **Release** from **Listened** back to unlistened, purge all **Audition History** entries for that **Release** from memory and persistent client storage and immediately restore unplayed track-row brightness so re-listening requires a fresh full-release audit.

**Blocked by:** 02-effective-unpaused-playback-timer-and-short-track-completion

**Status:** resolved

- [x] Playing the first or intermediate **Tracks** of a multi-track **Release** past 30 seconds dims only those sampled **Tracks** in **Audition History** and does not mark the parent **Release** as pending **Listened**
- [x] Jumping directly to the last playable **Track** of a multi-track **Release** without sampling earlier playable **Tracks** leaves the **Release** unlistened even after that **Track** passes 30 seconds or finishes
- [x] Once every playable **Track** of a **Release** (ignoring locked **Tracks** that lack an audio stream) has entered **Audition History**—whether sequentially or via rapid DJ track sampling—and the active **Track** satisfies the effective playback threshold, the **Release** promotes to pending **Listened** and commits upon leaving the **Release** or closing the player
- [x] Manually toggling a **Release** from **Listened** back to unlistened clears all **Audition History** records for that **Release** in runtime state and persistent storage, immediately undimming its **Track** rows and preventing premature first-track **Listened** promotion on re-listen
- [x] End-to-end behavioral tests verify multi-track sequential completion, rapid multi-track sampling completion, direct last-track jump rejection, locked-track exclusion, unlistened **Audition History** reset, and clean pass of the entire test suite
