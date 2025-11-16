# macOS Microphone Permission Fix - Instructions

## ✅ Changes Completed

All required configuration files have been created/updated:

1. **`src-tauri/tauri.conf.json`** - Updated:
   - `productName`: "Margot" (was "margot-ui")
   - `identifier`: "com.patrickkidwell.margot" (was "com.patrickkidwell.margot-ui")
   - Added `bundle.macOS.entitlements` reference

2. **`src-tauri/entitlements.plist`** - Created:
   - `com.apple.security.device.audio-input` = true (microphone access)
   - Network client/server permissions

3. **`src-tauri/Info.plist`** - Created:
   - `NSMicrophoneUsageDescription` (required by Apple)
   - Bundle information (name, display name, identifier)

---

## 🔨 Build Instructions

**IMPORTANT:** You must rebuild the app for these changes to take effect.

### Option 1: Development Build (Recommended for Testing)

```bash
# Navigate to project root
cd /Users/patrickkidwell/Desktop/Margot/margot-ui

# Clean previous builds
cd src-tauri
cargo clean
cd ..

# Rebuild and run in dev mode
npm run tauri dev
```

### Option 2: Production Build

```bash
# Navigate to project root
cd /Users/patrickkidwell/Desktop/Margot/margot-ui

# Clean previous builds
cd src-tauri
cargo clean
cd ..

# Build production version
npm run tauri build
```

---

## 🧪 Testing After Rebuild

### Step 1: Launch the App

After rebuilding, launch Margot. You should now see proper app naming.

### Step 2: Click the Microphone Button

1. Click the microphone button (next to the chat input)
2. **First time:** You should see a macOS permission dialog that says:
   > **"Margot" would like to access the microphone.**
   >
   > Margot needs microphone access for voice input to your AI assistant.

3. Click **"Allow"** or **"OK"**

### Step 3: Verify in System Settings

1. Open **System Settings** (or **System Preferences**)
2. Go to **Privacy & Security** → **Microphone**
3. You should now see **"Margot"** in the list
4. Ensure the checkbox next to "Margot" is **checked**

### Step 4: Test Voice Input

1. Click the microphone button again
2. The button should turn white and show "Listening..."
3. Speak clearly
4. You should see your speech transcribed in real-time
5. Click the button again to stop and send

---

## ✅ Success Indicators

After rebuilding, you should see:

- ✅ App is named "Margot" (not "margot-ui")
- ✅ Permission dialog appears with the usage description
- ✅ "Margot" appears in System Settings → Microphone
- ✅ Microphone button works without permission errors
- ✅ Speech-to-text transcription works

---

## 🐛 Troubleshooting

### Problem: Permission dialog doesn't appear

**Solution:**
```bash
# Reset the app's permissions
tccutil reset Microphone com.patrickkidwell.margot

# Then rebuild and test again
cd /Users/patrickkidwell/Desktop/Margot/margot-ui
cd src-tauri && cargo clean && cd ..
npm run tauri dev
```

### Problem: App still doesn't appear in System Settings

**Check entitlements were applied:**
```bash
# After building, check the app bundle (adjust path if needed)
codesign -d --entitlements - ~/Desktop/Margot/margot-ui/src-tauri/target/debug/bundle/macos/Margot.app

# Should show: com.apple.security.device.audio-input = true
```

**Verify Info.plist is included:**
```bash
# Check if Info.plist is in the bundle
cat ~/Desktop/Margot/margot-ui/src-tauri/target/debug/bundle/macos/Margot.app/Contents/Info.plist | grep -A 1 NSMicrophoneUsageDescription

# Should show the usage description
```

### Problem: Still getting "permission denied"

1. **Manually grant permission:**
   - Go to System Settings → Privacy & Security → Microphone
   - Click the lock to make changes
   - Click the "+" button
   - Navigate to your app and add it manually
   - Check the box to enable

2. **Check browser console:**
   - Open DevTools in the app (if available)
   - Look for permission errors
   - They should now show the proper permission dialog

### Problem: Changes aren't taking effect

**Make sure you did a clean rebuild:**
```bash
cd /Users/patrickkidwell/Desktop/Margot/margot-ui

# Kill any running instances
pkill -9 Margot

# Clean everything
cd src-tauri
cargo clean
rm -rf target/
cd ..

# Rebuild from scratch
npm run tauri dev
```

---

## 📋 Verification Checklist

Before considering this fixed, verify:

- [ ] `cargo clean` was run
- [ ] App was completely rebuilt (not just hot-reloaded)
- [ ] App is named "Margot" when running
- [ ] Permission dialog appears on first microphone click
- [ ] "Margot" appears in System Settings → Microphone
- [ ] Microphone checkbox is enabled in System Settings
- [ ] Microphone button shows "Listening..." when clicked
- [ ] Speech is transcribed in real-time
- [ ] No "permission denied" errors in console

---

## 🔍 Quick Verification Commands

After rebuilding, run these to verify configuration:

```bash
# 1. Check the app is running with correct name
ps aux | grep -i margot

# 2. Check entitlements (adjust path to your built app)
codesign -d --entitlements - ~/Desktop/Margot/margot-ui/src-tauri/target/debug/bundle/macos/Margot.app

# 3. Check Info.plist
cat ~/Desktop/Margot/margot-ui/src-tauri/target/debug/bundle/macos/Margot.app/Contents/Info.plist | grep -i microphone

# 4. Check TCC database (what macOS knows)
sqlite3 ~/Library/Application\ Support/com.apple.TCC/TCC.db \
  "SELECT client, auth_value FROM access WHERE service='kTCCServiceMicrophone' AND client LIKE '%margot%';"
# auth_value = 2 means allowed
```

---

## 📝 Summary

The issue was that macOS requires:
1. **Entitlements** - Tell macOS the app needs microphone access
2. **Info.plist** - Provide user-facing explanation (NSMicrophoneUsageDescription)
3. **Proper Bundle ID** - Consistent identifier across all config files

Without these, macOS won't:
- Show permission dialogs
- List the app in Privacy settings
- Grant microphone access

All three files have been created/updated. You just need to **rebuild the app** for the changes to take effect!

---

## 🚀 Next Steps

1. **Close any running instances** of the app
2. **Run `cargo clean`** in `src-tauri/`
3. **Rebuild**: `npm run tauri dev`
4. **Click microphone button** and grant permission
5. **Test voice input**

That's it! The microphone should now work properly. 🎤
