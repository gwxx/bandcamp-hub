# Bandcamp Hub

A local-first music curation and discovery hub that aggregates Bandcamp new releases from Gmail notifications and the user's personal Bandcamp Feed, extracts streaming audio and metadata, and organizes music into a weekly workflow for DJs and music enthusiasts.

## Core Concepts

**Release**:
A published musical work (album, EP, or single) on Bandcamp, serving as the primary aggregate root and curation unit.
_Avoid_: Album, Item, Product, Post

**Track**:
A playable individual audio piece contained within a Release, with its own title, position, duration, and stream URL.
_Avoid_: Song, Audio, MP3, File

**ISO Week**:
A calendar week identifier (`YYYY-Www`) assigned once upon initial ingestion from the **Release**'s Gmail notification timestamp or Bandcamp Feed **Story Timestamp**, serving as the stable primary timeline partition across subsequent cross-source merges.
_Avoid_: Release Week, Batch, Cohort, Date Group

**Story Timestamp**:
The calendar timestamp when an artist or label published a discovery event to the user's personal Bandcamp Feed, distinct from the **Release Date** and used both to bound Feed date-range scans and to assign initial **ISO Week** membership.
_Avoid_: Album Release Date, Publish Date, Post Time

**Release Date**:
The official publication calendar date (`YYYY-MM-DD`) of a **Release** on Bandcamp, surfaced on browse views and used to order **Releases** from newest to oldest within each **ISO Week**.
_Avoid_: Sync Date, Story Date, Ingestion Date

**Sync Watermark**:
The high-water Unix timestamp of the most recent successfully processed Gmail notification, used as a query boundary to fetch only incremental new notifications.
_Avoid_: Checkpoint, Sync Offset, Last Synced Date

**Release Source**:
The discovery channel label (`Mail` or `Bandcamp Feed`, displayed concisely as `Feed` in the UI while retaining `Bandcamp Feed` as the canonical value) attributed to a **Release**, governed by a strict priority where `Bandcamp Feed` supersedes `Mail` whenever a **Release** appears in both channels.
_Avoid_: Channel, Origin, Provider, Tag

## User States & Actions

**Listened**:
A binary status indicating whether the user has audited/reviewed a **Release**; promoted manually, automatically persisted once every playable **Track** in the **Release** has met the track completion threshold (natural end, 80% progress, or 30 seconds of accumulated playback regardless of tab focus), or implicitly when starring the sole **Track** of a single-track **Release** (starring a **Track** in a multi-track **Release** does not auto-promote **Listened**).
_Avoid_: Played, Read, Seen, Completed

**Starred**:
A **Track**-level favorite marker and master collection (`+` / `✓` opening **Playlist** curation, with **Release**-level tri-state batch curation on the **Floating Deck** header) indicating the user selected an individual **Track** (including named unplayable **Tracks**, excluding trackless **Degraded Releases**) for purchase, DJ sets, or future reference, acting as the superset of all **Playlist** memberships; every **Starred** **Track** belongs either to the **Uncategorized Playlist** or to one or more custom **Playlists**, starring the sole **Track** of a single-track **Release** promotes the parent **Release** to **Listened**, and unstarring removes the **Track** from all **Playlists** while retaining **Listened**.
_Avoid_: Favorited, Bookmarked, Liked, Saved, Release Star

**Uncategorized Playlist**:
The permanent, system-managed default **Playlist**（「未分類」, non-renamable and non-deletable) that holds **Starred** **Tracks** not currently assigned to any custom **Playlist**; **Tracks** leave it automatically when added to any custom **Playlist** and return to it automatically when removed from their last custom **Playlist** while remaining **Starred**.
_Avoid_: Orphan Tracks, Default Folder, Inbox Crate

**Playlist**:
An ordered sub-collection of **Starred** **Tracks** (unique per **Playlist**, with many-to-many membership across custom **Playlists** and user-defined ordering both of **Tracks** within each **Playlist** and of custom **Playlists** in navigation) curated for cross-**Release** sequential audition and multi-playlist **Starred Export**.
_Avoid_: Folder, Crate, Tag, Album List, Song List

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
The primary (`K1`) and secondary alternate (`K2`) tonal center estimates for a **Track**, persisted in canonical Camelot notation (`1A–12B`) with optional shorthand musical key display (`Am`, `C`) and per-key confidence indicators (`high`, `medium`, `low`); browse views and track tables surface only the primary key to avoid ambiguity, while the alternate candidate appears as a muted suggestion in the **Floating Deck** until the primary key is manually locked.
_Avoid_: Chord, Pitch Class, Single Key

**Analysis Completeness**:
The four-state analysis status shown on **Release** headers (dot and analyzed **Track** count without representative BPM/Key), **Track** rows, and the **Floating Deck** summary readout: **Complete** (green), **Partial** (amber, incomplete fields or subset of playable **Tracks** analyzed), **Unanalyzed** (gray / persisted `pending`), and **Failed** (red, paired with retry).
_Avoid_: Cache Status, Scan Flag, Error State

**Floating Deck**:
The translucent, draggable floating player supporting three collapse modes (Full Deck, Compact Deck, and Mini Pill—all supporting interactive playback time scrubbing), Dark/Light frosted-glass themes, 3-band frequency waveform scrubbing, a unified Tempo & BPM panel (separating **Effective BPM** playback pitch with `Key Lock` from **Base BPM** calibration), **Release**-level header actions (analysis retry, tri-state batch **Playlist** curation, **Listened**, and Bandcamp link), and **Track**-level sortable tables (or ordered **Playlist** queue rows).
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
The default grid-based browsing layout (labeled「專輯版面」in the UI view switcher while retaining **Release** as the domain entity) presenting each **Release** as a vinyl-jacket card with **Analysis Completeness** on the **Release** header and per-**Track** **Base BPM**, primary key (`K1`), and **Starred** controls in the inline tracklist.
_Avoid_: Grid Mode, Cover Layout

**Release List View**:
The expandable, Rekordbox-inspired tabular browsing layout listing **Releases** as compact rows that expand to reveal per-**Track** metadata, primary key (`K1`, with `K2` on hover), **Base BPM**, **Starred** toggles, duration, and interactive 3-band mini waveforms.
_Avoid_: Table View, Compact Mode, Track Sheet

**Starred Export**:
A UTF-8 CSV (`.csv`) export of **Tracks** across one or more user-selected **Playlists** (including the **Uncategorized Playlist**, emitting one row per **Playlist** membership in **Playlist** order with the **Playlist** name column), including parent **Release** metadata, **Release Source**, **Base BPM**, **Dual Key (`K1` / `K2`)** in the active notation, duration, and Bandcamp URLs for offline DJ set preparation and curation.
_Avoid_: Favorite Download, Excel Dump

**Desktop Studio**:
The full-featured desktop client surface (「桌面版」) for **Weekly Digest** curation, Gmail and Bandcamp Feed ingestion, account configuration, manual **Base BPM** / **Dual Key** calibration, **Effective BPM** pitch control, **Playlist** structural management, and **Starred Export**.
_Avoid_: Main Site, Web Version, PC App

**Mobile Companion**:
A streamlined, listening-first client surface (「手機版」) for auditioning **Weekly Digests** and **Playlists** away from the desktop, sharing the canonical **Listened**, **Starred**, and **Uncategorized Playlist** state rules and surfacing (plus opportunistically analyzing) **Base BPM**, primary key (`K1`), and energy waveforms, while excluding ingestion, account configuration, manual **Base BPM** / **Dual Key** calibration, **Effective BPM** pitch control, **Playlist** structural management, and **Starred Export**.
_Avoid_: Mobile App, Remote Client, Lite Mode




