# 00-arch-001: Choose Desktop Framework (Tauri vs Electron)

**Status**: ✅ COMPLETE  
**Phase**: 00 - Foundation  
**Priority**: P0 - Must decide before any UI work  
**Decision Date**: 2024-11-09  
**Decision**: **Tauri 2.0 with Claude Code**

## Description

Make the critical architectural decision between Tauri 2.0 and Electron for Margot's desktop application framework. This decision impacts bundle size, performance, security model, and development velocity.

## DECISION MADE: Tauri 2.0 ✅

**Development Environment**: Claude Code (eliminates Rust complexity barrier)

**Key Factors**:
1. **Claude Code eliminates Rust learning curve** - AI handles complex async Rust
2. **Superior end product** - 2MB bundle vs 85MB, 40MB memory vs 200MB
3. **Better security model** - Compile-time capability system
4. **Modern stack** - 2024-2025 best practices
5. **Direct distribution** - No App Store constraints, full system access

## Why Tauri Won

### With Claude Code Development:
- **Rust complexity handled by AI** - Claude Code writes async Rust, error handling, JSON-RPC
- **Development velocity maintained** - No learning curve penalty
- **Better end product** - All Tauri benefits without traditional Rust pain

### Concrete Benefits:
- **Bundle size**: 2-5 MB (vs 85-120 MB Electron) - 40x smaller
- **Memory usage**: 30-40 MB (vs 200-300 MB Electron) - 6-10x better
- **Startup time**: <0.5s (vs 1-2s Electron) - 2-4x faster
- **Security**: Compile-time capability system with granular permissions
- **Native feel**: WebKit rendering, native APIs, glass effects
- **Menu bar viable**: Low memory footprint enables always-running assistant

### Claude Code Makes Rust a Non-Issue:
```
You: "Create a Tauri command to spawn Python MCP servers via stdio"
Claude: [Generates 200 lines of async Rust with proper error handling]

You: "Add timeout and retry logic"
Claude: [Adds sophisticated error handling]

You: [Test, iterate with Claude on edge cases]
```

## Implementation Plan

### Immediate Next Steps (with Claude Code):

**Step 1: Initial Project Setup (Day 1)**
```
Prompt Claude Code:
"Create a new Tauri 2.0 project called Margot with:
- React 18 + TypeScript
- Tailwind CSS for styling
- Zustand for state management
- Vite for build tooling
- Basic chat interface layout
- EventSource setup for SSE streaming from FastAPI backend at localhost:8000"
```

**Step 2: Tauri Commands (Day 1-2)**
```
Prompt Claude Code:
"Add Tauri commands for:
1. spawn_mcp_server - Launch Python MCP server via stdio
2. call_mcp_tool - Send JSON-RPC requests to MCP server
3. read_file - Read files with capability-based permissions
4. write_file - Write files with capability-based permissions"
```

**Step 3: Menu Bar Integration (Day 2)**
```
Prompt Claude Code:
"Set up menu bar integration with:
- System tray icon
- Quick access menu
- Global keyboard shortcut
- Glass effect window on macOS"
```

**Step 4: Backend Connection (Day 2-3)**
```
Prompt Claude Code:
"Connect to FastAPI backend:
- HTTP client for API calls
- EventSource for SSE streaming
- Error handling and reconnection logic
- Loading states and progress indicators"
```

## Technical Considerations

### Direct Distribution Implications
- Both frameworks support full system access with notarization
- No App Store sandbox constraints
- Terminal command execution available in both

### Performance Targets
- Startup time: \u003c1 second
- Memory usage: \u003c100 MB idle
- Time-to-first-token: \u003c500ms

## Success Criteria

- [x] Framework chosen: **Tauri 2.0**
- [x] Rationale documented (Claude Code eliminates Rust barrier)
- [ ] Initial project generated via Claude Code
- [ ] SSE streaming working from FastAPI backend
- [ ] Basic window management working
- [ ] MCP server spawning from Tauri (Python stdio)
- [ ] Menu bar integration functional

## Performance Targets (Tauri)

- Startup time: <0.5 seconds ✅
- Memory usage: <50 MB idle ✅
- Bundle size: <5 MB ✅
- Time-to-first-token: <500ms (backend dependent)

## Blocks

- 00-ui-001: Desktop UI Implementation
- 05-ui-001: Glass Effects and Native Integration

## References

- Tauri 2.0 docs: https://v2.tauri.app/
- Tauri + React guide: https://v2.tauri.app/start/frontend/react/
- Architectural guide: "Native macOS integration"
- Claude Code: AI-assisted development eliminates Rust complexity

## Notes

**Game Changer**: Claude Code development environment removes the primary barrier to Tauri adoption (Rust learning curve). All the complexity of async Rust, error handling, and system integration is handled by AI.

**Development Flow**:
1. Describe what you need in natural language
2. Claude Code generates Rust implementation
3. Test and iterate with Claude on issues
4. Result: Production-quality Rust without manual Rust expertise

**Migration**: If needed later, frontend code is 95% portable to Electron. But with Tauri's benefits (2MB bundle, 40MB memory, native performance), migration should be unnecessary.

**Notarization**: Both Tauri and Electron require notarization for direct distribution on macOS. Process is identical for both frameworks.
