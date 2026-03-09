---
name: applescript-music
description: Control Apple Music - play, pause, skip, playlists, and playback
requires:
  os:
    - darwin
agent_types:
  - coordinator
triggers:
  - play music
  - pause music
  - stop music
  - play song
  - play playlist
  - play album
  - play artist
  - next song
  - previous song
  - skip song
  - shuffle
  - repeat
allowed_tools:
  - run_applescript
tags:
  - applescript
  - music
  - media
  - playback
max_context_tokens: 1500
slash_commands:
  - applescript-music

---

# Apple Music Control with AppleScript

## Overview

Use AppleScript to control the Apple Music app - play/pause, skip tracks, play playlists, and manage playback settings.

## Instructions

The Music app must be running for most commands. Use specific playlist/album/artist names exactly as they appear in the library.

## Example Scripts

### Play/Pause Toggle

```applescript
tell application "Music"
    playpause
end tell
```

### Play

```applescript
tell application "Music"
    play
end tell
```

### Pause

```applescript
tell application "Music"
    pause
end tell
```

### Stop

```applescript
tell application "Music"
    stop
end tell
```

### Next Track

```applescript
tell application "Music"
    next track
end tell
```

### Previous Track

```applescript
tell application "Music"
    previous track
end tell
```

### Play a Specific Playlist

```applescript
tell application "Music"
    play playlist "Chill Vibes"
end tell
```

### Play a Specific Song

```applescript
tell application "Music"
    play track "Bohemian Rhapsody"
end tell
```

### Play Songs by Artist

```applescript
tell application "Music"
    set artistTracks to every track whose artist is "The Beatles"
    if (count of artistTracks) > 0 then
        play item 1 of artistTracks
    end if
end tell
```

### Search and Play

```applescript
tell application "Music"
    set searchResults to search library playlist 1 for "jazz"
    if (count of searchResults) > 0 then
        play item 1 of searchResults
    end if
end tell
```

### Enable Shuffle

```applescript
tell application "Music"
    set shuffle enabled to true
end tell
return "Shuffle enabled"
```

### Disable Shuffle

```applescript
tell application "Music"
    set shuffle enabled to false
end tell
return "Shuffle disabled"
```

### Set Repeat Mode

```applescript
tell application "Music"
    -- Options: off, one, all
    set song repeat to all
end tell
return "Repeat all enabled"
```

### Set Volume

```applescript
tell application "Music"
    set sound volume to 50
end tell
```

### Get Current Volume

```applescript
tell application "Music"
    return sound volume
end tell
```

### List All Playlists

```applescript
tell application "Music"
    set playlistNames to name of every user playlist
    return playlistNames
end tell
```

### Add Current Song to Playlist

```applescript
tell application "Music"
    set currentTrack to current track
    duplicate currentTrack to playlist "Favorites"
end tell
return "Added to Favorites"
```

### Fast Forward

```applescript
tell application "Music"
    set player position to (player position + 30)
end tell
```

### Rewind

```applescript
tell application "Music"
    set player position to (player position - 30)
end tell
```

## Required Parameters

- **Playlist/Song/Artist name**: For specific playback requests

## Notes

- Music app launches automatically when called
- Playlist and track names must match exactly (case-sensitive)
- Apple Music subscription required for streaming content
- Local library tracks work without subscription
- Use `shuffle enabled` and `song repeat` for playback modes
