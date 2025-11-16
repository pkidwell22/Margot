# Voice Features Integration Guide

## ✅ Implementation Complete!

All TTS/STT components have been implemented. Here's what was built and how to integrate it into your chat interface.

---

## 📁 Files Created

### Backend
- ✅ `app/services/elevenlabs_service.py` - ElevenLabs TTS service
- ✅ `app/routers/tts.py` - TTS streaming endpoints
- ✅ `app/config.py` - Added ElevenLabs configuration
- ✅ `app/main.py` - Registered TTS router

### Frontend
- ✅ `src/hooks/useAudioPlayback.ts` - Web Audio API playback hook
- ✅ `src/hooks/useSpeechRecognition.ts` - Web Speech API recognition hook
- ✅ `src/components/VoiceInputButton.tsx` - Microphone button component
- ✅ `src/components/TTSControls.tsx` - TTS toggle and controls
- ✅ `src/services/voiceSettings.ts` - Settings persistence
- ✅ `src/index.css` - Voice component styles (appended)

---

## 🔌 Integration Steps

### Step 1: Add Environment Variables

Make sure your `.env` has:
```bash
ELEVENLABS_API_KEY=your_api_key_here
ELEVENLABS_VOICE_ID=your_voice_id_here
ELEVENLABS_MODEL=eleven_turbo_v2_5
```

### Step 2: Integrate TTS into Chat Component

In your main chat component (likely `App.tsx` or similar), add:

```typescript
import { useState, useEffect } from 'react';
import { useAudioPlayback } from './hooks/useAudioPlayback';
import { TTSControls } from './components/TTSControls';
import { VoiceInputButton } from './components/VoiceInputButton';
import { loadVoiceSettings, saveVoiceSettings } from './services/voiceSettings';

// Inside your component:
const [ttsEnabled, setTtsEnabled] = useState(false);
const { playAudioChunk, playWithBrowserTTS, stopPlayback, isPlaying } = useAudioPlayback();

// Load TTS settings on mount
useEffect(() => {
  const settings = loadVoiceSettings();
  setTtsEnabled(settings.ttsEnabled);
}, []);

// Handle TTS toggle
const handleTTSToggle = (enabled: boolean) => {
  setTtsEnabled(enabled);
  const settings = loadVoiceSettings();
  saveVoiceSettings({ ...settings, ttsEnabled: enabled });

  if (!enabled) {
    stopPlayback(); // Stop any playing audio when disabling
  }
};

// Handle voice input transcript
const handleVoiceTranscript = (text: string) => {
  // Append to message input
  setMessage((prev) => prev + (prev ? ' ' : '') + text);
};
```

### Step 3: Add TTS Streaming When Messages Arrive

When you receive assistant messages, send them to TTS:

```typescript
// Buffer for sentence detection
const [textBuffer, setTextBuffer] = useState('');

// When you receive text chunks from the assistant:
const handleTextChunk = (chunk: string) => {
  // Display the text normally
  setMessages(/* ... */);

  // If TTS is enabled, buffer for TTS
  if (ttsEnabled) {
    const newBuffer = textBuffer + chunk;

    // Check for sentence boundaries
    const sentences = newBuffer.split(/(?<=[.!?])\s+/);

    // Send complete sentences to TTS
    if (sentences.length > 1) {
      const completeSentences = sentences.slice(0, -1);
      const remaining = sentences[sentences.length - 1];

      completeSentences.forEach(sentence => {
        sendToTTS(sentence);
      });

      setTextBuffer(remaining);
    } else {
      setTextBuffer(newBuffer);
    }
  }
};

// Function to send text to TTS
const sendToTTS = async (text: string) => {
  try {
    const response = await fetch('http://localhost:8000/api/tts/stream', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ text }),
    });

    const reader = response.body?.getReader();
    const decoder = new TextDecoder();

    while (reader) {
      const { done, value } = await reader.read();
      if (done) break;

      const chunk = decoder.decode(value);
      const lines = chunk.split('\n');

      for (const line of lines) {
        if (line.startsWith('data: ')) {
          const data = JSON.parse(line.slice(6));

          if (data.audio) {
            await playAudioChunk(data.audio);
          } else if (data.fallback || data.error) {
            // Fallback to browser TTS
            playWithBrowserTTS(text);
            break;
          }
        }
      }
    }
  } catch (error) {
    console.error('[TTS] Streaming error:', error);
    // Fallback to browser TTS
    playWithBrowserTTS(text);
  }
};
```

### Step 4: Add UI Components to Chat

Place these components in your chat interface:

```tsx
{/* TTS Controls in header or near input */}
<TTSControls
  enabled={ttsEnabled}
  onToggle={handleTTSToggle}
  isPlaying={isPlaying}
  onStop={stopPlayback}
/>

{/* Voice Input Button next to message input */}
<VoiceInputButton
  onTranscript={handleVoiceTranscript}
  disabled={isLoading}
  autoSend={false}  // Set to true to auto-send after voice input
/>
```

### Step 5: Stop Audio on New User Messages

When the user sends a new message, stop any playing audio:

```typescript
const handleSendMessage = () => {
  // Stop any playing TTS
  stopPlayback();

  // Clear text buffer
  setTextBuffer('');

  // Send message normally
  // ...
};
```

---

## 🧪 Testing

### Backend Testing

1. **Test TTS endpoint:**
```bash
curl -X POST http://localhost:8000/api/tts/stream \
  -H "Content-Type: application/json" \
  -d '{"text": "Hello from Margot!"}'
```

2. **Test voices endpoint:**
```bash
curl http://localhost:8000/api/tts/voices
```

3. **Validate API key:**
```bash
curl http://localhost:8000/api/tts/validate
```

### Frontend Testing

1. **Test Speech Recognition:**
   - Click the microphone button
   - Speak a message
   - Verify transcript appears in input

2. **Test TTS:**
   - Enable TTS via toggle
   - Send a message
   - Verify audio plays

3. **Test Browser Fallback:**
   - Disable ElevenLabs API key temporarily
   - Send message
   - Verify browser TTS kicks in

---

## 📊 API Endpoints

### POST `/api/tts/stream`
Stream TTS audio as Server-Sent Events.

**Request:**
```json
{
  "text": "Hello world",
  "voice_id": "optional_voice_id",
  "model": "eleven_turbo_v2_5"
}
```

**Response (SSE):**
```
data: {"audio": "base64...", "done": false, "chunk": 1}
data: {"audio": "base64...", "done": false, "chunk": 2}
data: {"done": true}
```

**Fallback on Error:**
```
data: {"error": "tts_failed", "fallback": true}
```

### GET `/api/tts/voices`
Get available ElevenLabs voices.

**Response:**
```json
{
  "voices": [
    {
      "voice_id": "abc123",
      "name": "Rachel",
      "preview_url": "https://...",
      "category": "premade",
      "labels": {}
    }
  ],
  "count": 10
}
```

### GET `/api/tts/validate`
Validate ElevenLabs API key.

**Response:**
```json
{
  "valid": true,
  "message": "API key is valid"
}
```

---

## 🎨 Customization

### Change Voice

Get available voices:
```typescript
const response = await fetch('http://localhost:8000/api/tts/voices');
const { voices } = await response.json();
```

Update settings:
```typescript
import { updateVoiceSetting } from './services/voiceSettings';
updateVoiceSetting('voiceId', 'new_voice_id');
```

### Adjust Speech Speed

The speed control slider is already in `TTSControls`. It ranges from 0.5x to 2.0x.

### Auto-send Voice Input

Set `autoSend={true}` on `VoiceInputButton`:
```tsx
<VoiceInputButton
  onTranscript={handleVoiceTranscript}
  autoSend={true}  // Message sent automatically after speaking
/>
```

---

## 🐛 Troubleshooting

### TTS Not Playing
1. Check backend logs for ElevenLabs API errors
2. Verify API key in `.env`
3. Check browser console for audio errors
4. Ensure TTS toggle is enabled

### Microphone Not Working
1. Check browser permissions
2. Ensure using HTTPS (or localhost)
3. Verify browser supports Web Speech API:
   - Chrome: ✅
   - Edge: ✅
   - Safari: ✅ (limited)
   - Firefox: ❌

### Audio Stuttering
1. Increase buffer size in `useAudioPlayback.ts`:
   ```typescript
   const buffer_size = 8192; // Increase to 16384
   ```
2. Check network latency to ElevenLabs
3. Consider caching common phrases

---

## 🚀 Future Enhancements

- [ ] Wake word detection ("Hey Margot")
- [ ] Whisper API for more accurate STT
- [ ] Voice cloning for personalized assistant
- [ ] Multi-language support
- [ ] Hands-free conversation mode
- [ ] Audio caching with Redis
- [ ] Voice commands ("Search for...", "Summarize...")

---

## 📝 Settings Schema

Stored in `localStorage` as `margot_voice_settings`:

```typescript
{
  "ttsEnabled": false,
  "voiceId": "your_voice_id",
  "speed": 1.0,
  "autoPlay": true,
  "sttEnabled": false,
  "autoSendOnVoice": false
}
```

---

## ✨ Summary

You now have a fully functional voice interface for Margot! The implementation includes:

✅ ElevenLabs TTS streaming with fallback to browser TTS
✅ Web Speech API for voice input
✅ Settings persistence
✅ Clean UI components matching your design
✅ Comprehensive error handling
✅ Browser compatibility checks

**Next step:** Follow the integration steps above to wire these components into your main chat interface!
