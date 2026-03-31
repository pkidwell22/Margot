---
name: applescript-now-playing
description: Get information about the currently playing track in Music app
requires:
  os:
    - darwin
agent_types:
  - coordinator
triggers:
  - what's playing
  - whats playing
  - what is playing
  - current song
  - now playing
  - what song is this
  - current track
  - playing now
allowed_tools:
  - run_applescript
tags:
  - applescript
  - music
  - media
  - now playing
max_context_tokens: 1000
slash_commands:
  - applescript-now-playing

---

# Now Playing Information with AppleScript

## Overview

Use AppleScript to get information about the currently playing track in Apple Music, including title, artist, album, and playback status.

## Instructions

Query the Music app for current track properties. Returns nothing if no track is playing.

## Example Scripts

### Get Current Track Info

```applescript
tell application "Music"
    if player state is playing then
        set trackName to name of current track
        set trackArtist to artist of current track
        set trackAlbum to album of current track
        return "Now playing: " & trackName & " by " & trackArtist & " from " & trackAlbum
    else if player state is paused then
        set trackName to name of current track
        set trackArtist to artist of current track
        return "Paused: " & trackName & " by " & trackArtist
    else
        return "Nothing is playing"
    end if
end tell
```

### Get Just the Song Name

```applescript
tell application "Music"
    if player state is not stopped then
        return name of current track
    else
        return "No track loaded"
    end if
end tell
```

### Get Full Track Details

```applescript
tell application "Music"
    if player state is not stopped then
        set t to current track
        set info to "Title: " & name of t & linefeed
        set info to info & "Artist: " & artist of t & linefeed
        set info to info & "Album: " & album of t & linefeed
        set info to info & "Duration: " & (duration of t) & " seconds" & linefeed
        set info to info & "Genre: " & genre of t & linefeed
        set info to info & "Year: " & year of t
        return info
    else
        return "Nothing is playing"
    end if
end tell
```

### Get Playback Status

```applescript
tell application "Music"
    set state to player state as string
    return "Player state: " & state
end tell
```

### Get Current Position in Track

```applescript
tell application "Music"
    if player state is not stopped then
        set pos to player position
        set dur to duration of current track
        set mins to (pos div 60) as integer
        set secs to (pos mod 60) as integer
        set totalMins to (dur div 60) as integer
        set totalSecs to (dur mod 60) as integer
        return mins & ":" & secs & " / " & totalMins & ":" & totalSecs
    else
        return "Nothing playing"
    end if
end tell
```

### Check if Music is Playing

```applescript
tell application "Music"
    if player state is playing then
        return "Music is playing"
    else if player state is paused then
        return "Music is paused"
    else
        return "Music is stopped"
    end if
end tell
```

### Get Album Artwork (Save to File)

```applescript
tell application "Music"
    if player state is not stopped then
        set artworkData to raw data of artwork 1 of current track
        set artworkFile to ((path to desktop as text) & "album_art.jpg")
        set fileRef to open for access file artworkFile with write permission
        write artworkData to fileRef
        close access fileRef
        return "Artwork saved to Desktop"
    else
        return "No track playing"
    end if
end tell
```

## Required Parameters

None - queries the current state.

## Notes

- Player states: playing, paused, stopped, fast forwarding, rewinding
- Duration and position are in seconds
- Not all tracks have complete metadata (artist, album, year may be empty)
- Works with both local library and Apple Music streaming content
