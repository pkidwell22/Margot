# Ticket 24: AppleScript Media Control Skills

## Priority: P2 Medium
## Status: READY
## Estimated Effort: 45-60 minutes

---

## Problem Statement

Add AppleScript skills for media control (Music and QuickTime Player) so Margot can play media and retrieve playback details.

---

## Implementation

Create the following skills under `margot-backend/skills/`:

### 1) `applescript-music-playback/SKILL.md`

**Scope:**
- Play a playlist
- Play a specific track
- Pause/next/previous

**Required frontmatter:**
- `agent_types: [coordinator]`
- `allowed-tools: [run_applescript]`
- `max_context_tokens: 900`
- `tags: [applescript, music]`

### 2) `applescript-music-now-playing/SKILL.md`

**Scope:**
- Retrieve current track name + artist

### 3) `applescript-quicktime-open-play/SKILL.md`

**Scope:**
- Open a local video file and start playback

**Missing info checklist:**
- File path to media

---

## Verification

1) Play a playlist in Music
2) Fetch now-playing details
3) Open a local video in QuickTime and play

---

## Rollback

Remove the skill directories under `margot-backend/skills/`.
