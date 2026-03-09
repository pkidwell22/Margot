---
name: applescript-tts
description: Text-to-speech using the macOS say command
requires:
  os:
    - darwin
agent_types:
  - coordinator
triggers:
  - say
  - speak
  - read aloud
  - text to speech
  - tts
  - announce
  - voice
allowed_tools:
  - run_applescript
tags:
  - applescript
  - tts
  - speech
  - audio
max_context_tokens: 1000
slash_commands:
  - applescript-tts

---

# Text-to-Speech with AppleScript

## Overview

Use AppleScript's `say` command to convert text to speech using macOS built-in voices. Speaks text aloud through the system speakers.

## Instructions

The `say` command speaks text immediately. You can specify voice, rate, and save to audio file.

## Example Scripts

### Simple Speech

```applescript
say "Hello, I am Margot, your AI assistant."
```

### Speech with Specific Voice

```applescript
say "Hello there!" using "Samantha"
```

### List Available Voices

```applescript
do shell script "say -v '?'"
```

### Speech with Custom Rate

```applescript
-- Rate is words per minute (default ~175)
say "This is spoken slowly." using "Samantha" speaking rate 100
```

### Fast Speech

```applescript
say "This is spoken quickly." using "Alex" speaking rate 250
```

### Speak with Pause

```applescript
say "First sentence."
delay 1
say "Second sentence after a pause."
```

### Speak Multiple Lines

```applescript
say "Welcome to the system."
say "All systems are operational."
say "Ready for your command."
```

### Save Speech to Audio File

```applescript
do shell script "say -o ~/Desktop/greeting.aiff 'Hello, this is a saved message'"
return "Audio saved to Desktop"
```

### Save as MP4 Audio

```applescript
do shell script "say -o ~/Desktop/message.m4a --file-format=m4af 'This is an M4A audio file'"
return "Audio saved as M4A"
```

### Speak with Specific Voice to File

```applescript
do shell script "say -v 'Alex' -o ~/Desktop/alex_message.aiff 'Hello from Alex'"
```

### Popular Voices

```applescript
-- Common built-in voices:
-- English (US): Alex, Samantha, Victoria, Tom
-- English (UK): Daniel, Kate, Oliver
-- English (AU): Karen, Lee
-- Other: Kyoko (Japanese), Yuna (Korean), Anna (German)
say "Testing voice" using "Alex"
```

### Speak Contents of Text File

```applescript
set fileContent to do shell script "cat ~/Desktop/notes.txt"
say fileContent
```

### Non-blocking Speech (Background)

```applescript
do shell script "say 'This runs in the background' &"
return "Speech started in background"
```

### Stop Speaking

```applescript
do shell script "killall say"
```

## Required Parameters

- **Text**: The text to speak

## Notes

- The `say` command blocks until speech completes (unless run in background)
- Voice names are case-sensitive
- Speaking rate ranges from about 50 to 500 words per minute
- Saved files default to AIFF format
- Use `say -v '?'` to list all available voices
- For higher quality TTS, consider using the ElevenLabs API tool instead
