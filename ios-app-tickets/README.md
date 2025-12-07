# Margot iOS Companion App

Native iOS client for Margot AI assistant with full feature parity to the desktop Tauri app.

## Overview

A SwiftUI-based iOS app that connects to the Margot FastAPI backend via Tailscale, providing mobile access to all Margot capabilities including chat, tool execution, and specialized agents.

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    iPhone (iOS App)                          │
│                                                              │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────────────┐  │
│  │  Chat UI    │  │  Settings   │  │  Push Notifications │  │
│  │  (SwiftUI)  │  │  (Toggles)  │  │  (APNs)             │  │
│  └──────┬──────┘  └──────┬──────┘  └──────────┬──────────┘  │
│         │                │                     │             │
│         └────────────────┼─────────────────────┘             │
│                          │                                   │
│                   ┌──────▼──────┐                            │
│                   │  API Client │                            │
│                   │  (SSE)      │                            │
│                   └──────┬──────┘                            │
└──────────────────────────┼──────────────────────────────────┘
                           │
                    Tailscale VPN
                    (100.x.x.x)
                           │
┌──────────────────────────┼──────────────────────────────────┐
│                    Mac (Backend)                             │
│                          │                                   │
│                   ┌──────▼──────┐                            │
│                   │  FastAPI    │                            │
│                   │  :8000      │                            │
│                   └──────┬──────┘                            │
│                          │                                   │
│         ┌────────────────┼────────────────┐                  │
│         │                │                │                  │
│  ┌──────▼──────┐  ┌──────▼──────┐  ┌──────▼──────┐          │
│  │ Coordinator │  │   Tools     │  │   Memory    │          │
│  │ (Grok 4.1)  │  │  (132+)     │  │  (Postgres) │          │
│  └─────────────┘  └─────────────┘  └─────────────┘          │
└─────────────────────────────────────────────────────────────┘
```

## Tickets

| Ticket | Title | Status | Effort |
|--------|-------|--------|--------|
| IOS-001 | Project Setup & Tailscale Networking | 🔲 | 2-3 hours |
| IOS-002 | Chat UI & Message Components | 🔲 | 4-6 hours |
| IOS-003 | SSE Streaming Implementation | 🔲 | 3-4 hours |
| IOS-004 | Feature Toggles & Settings | 🔲 | 2-3 hours |
| IOS-005 | Push Notifications (APNs) | 🔲 | 3-4 hours |
| IOS-006 | Backend Mobile Endpoints | 🔲 | 2-3 hours |

**Total Estimated Effort**: 16-23 hours

## Tech Stack

- **Language**: Swift 5.9+
- **UI Framework**: SwiftUI
- **Minimum iOS**: 17.0
- **Networking**: URLSession with SSE support
- **Push**: APNs (Apple Push Notification service)
- **VPN**: Tailscale for secure backend access
- **Storage**: UserDefaults (settings), Keychain (device token)

## Features

### Core
- [x] Real-time chat with SSE streaming
- [x] Conversation history (shared with desktop)
- [x] Tool execution status indicators
- [x] Markdown rendering

### Toggles (matching desktop)
- [x] Extended Thinking (reasoning)
- [x] Nano Banana (image generation)
- [x] Deep Research V2
- [x] Veo 3.1 (video generation)
- [x] Coding Mode (Freya)

### Mobile-Specific
- [x] Push notifications for async task completion
- [x] Face ID / passcode app lock
- [x] Haptic feedback
- [x] Share sheet integration

## Getting Started

1. Install Tailscale on Mac and iPhone
2. Configure backend URL in app settings
3. Build and run via Xcode

## Design Principles

- Match desktop styling: dark theme, minimal UI, white text
- Native iOS feel with SwiftUI components
- Responsive and fast - no unnecessary animations
- Offline-aware with clear connection status
