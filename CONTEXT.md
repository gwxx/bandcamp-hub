# Bandcamp Hub

A local-first music curation and discovery hub that aggregates Bandcamp new release notifications from Gmail, extracts streaming audio and metadata, and organizes music into a weekly workflow for DJs and music enthusiasts.

## Core Concepts

**Release**:
A published musical work (album, EP, or single) on Bandcamp, serving as the primary aggregate root and curation unit.
_Avoid_: Album, Item, Product, Post

**Track**:
A playable individual audio piece contained within a Release, with its own title, position, duration, and stream URL.
_Avoid_: Song, Audio, MP3, File

**ISO Week**:
A calendar week identifier (`YYYY-Www`) representing the timeframe when a release notification was received in Gmail, serving as the primary timeline partition.
_Avoid_: Release Week, Batch, Cohort, Date Group

**Sync Watermark**:
The high-water Unix timestamp of the most recent successfully processed Gmail notification, used as a query boundary to fetch only incremental new notifications.
_Avoid_: Checkpoint, Sync Offset, Last Synced Date

## User States & Actions

**Listened**:
A binary status indicating whether the user has audited/reviewed a **Release**; promoted manually, implicitly via **Starred**, or automatically once every playable **Track** in the **Release** has entered **Audition History** and met the audition threshold.
_Avoid_: Played, Read, Seen, Completed

**Starred**:
A favorite marker indicating the user selected the release for purchase, DJ sets, or future reference; marking a release as Starred automatically promotes it to Listened, but unstarring retains the Listened state.
_Avoid_: Favorited, Bookmarked, Liked, Saved

**Weekly Digest**:
The collection of releases grouped under a specific ISO Week waiting for or having completed user curation.
_Avoid_: Feed, Inbox, Issue, Newsletter

**Degraded Release**:
A persisted release record whose preview audio streams could not be extracted (e.g. Bandcamp restrictions or vinyl-only), surfaced in the timeline with direct external web links.
_Avoid_: Broken Release, Error Item, Invalid Release

**Evergreen Vault**:
The local SQLite persistence model retaining all historical releases indefinitely while bounding UI rendering via paginated ISO Week windows.
_Avoid_: Database Cache, Ephemeral Store, Rolling Log

## DJ & Audition Concepts

**Base BPM**:
The canonical, inherent tempo (in beats per minute, stored within 40.0 to 300.0) of an individual **Track**, surfaced and calibrated strictly at the **Track** level (with legacy **Release**-level fields retained only for backward compatibility and **Degraded Release** export fallback).
_Avoid_: Song Speed, Song BPM, Master Tempo

**Effective BPM**:
The real-time playback tempo after applying the pitch multiplier (`0.80x ~ 1.20x` standard, `0.92x ~ 1.08x` fine mode), calculated dynamically as `Base BPM * Pitch`.
_Avoid_: Current BPM, Altered Speed, Staged Tempo

**Dual Key (`K1` / `K2`)**:
The primary (`K1`) and secondary (`K2`) tonal center estimates for a **Track**, persisted in canonical Camelot notation (`1A–12B`) with optional musical key display (`A minor`, `D major`) and per-key confidence indicators (`high`, `medium`, `low`).
_Avoid_: Chord, Pitch Class, Single Key

**Analysis Completeness**:
The four-state analysis status shown on **Release** headers (dot and analyzed **Track** count without representative BPM/Key), **Track** rows, and the **Floating Deck** summary readout: **Complete** (green), **Partial** (amber, incomplete fields or subset of playable **Tracks** analyzed), **Unanalyzed** (gray / persisted `pending`), and **Failed** (red, paired with retry).
_Avoid_: Cache Status, Scan Flag, Error State

**Floating Deck**:
The translucent, draggable floating player supporting three collapse modes (Full Deck, Compact Deck, and Mini Pill—all supporting interactive playback time scrubbing), Dark/Light frosted-glass themes, 3-band frequency waveform scrubbing, a unified Tempo & BPM panel (separating **Effective BPM** playback pitch with `Key Lock` from **Base BPM** calibration), and sortable **Track** tables.
_Avoid_: Bottom Bar, Mini Player, Overlay Popup

**Audition History**:
The audit record tracking individual **Tracks** within a **Release** that have been sampled, visually dimming their appearance until the parent **Release** is reset to unlistened.
_Avoid_: Play History, Listening Log, Track Cache

**Active Release**:
The **Release** currently loaded in the player for audio audition, anchoring playback transport and continuous cross-release progression.
_Avoid_: Playing Album, Current Card, Focused Release

**Selected Release**:
The **Release** currently highlighted by the timeline browsing cursor, navigable independently of the **Active Release**.
_Avoid_: Active Card, Focused Album, Playing Item

## Browse Views & Export

**Release Card View**:
The default grid-based browsing layout presenting each **Release** as a vinyl-jacket card with **Analysis Completeness** on the **Release** header and per-**Track** **Base BPM** and primary key (`K1`) in the inline tracklist.
_Avoid_: Album View, Grid Mode, Cover Layout

**Release List View**:
The expandable, Rekordbox-inspired tabular browsing layout listing **Releases** as compact rows that expand to reveal per-**Track** metadata, **Dual Key (`K1` / `K2`)**, **Base BPM**, duration, and interactive 3-band mini waveforms.
_Avoid_: Table View, Compact Mode, Track Sheet

**Starred Export**:
A UTF-8 CSV (`.csv`) export of all **Starred** **Releases** flattened to one row per **Track** (retaining a single placeholder row for each **Degraded Release**), including **Base BPM**, **Dual Key (`K1` / `K2`)** in the active notation, duration, and Bandcamp URLs for offline DJ set preparation and curation.
_Avoid_: Favorite Download, Excel Dump, Playlist Export



