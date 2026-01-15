#!/bin/bash
# Margot Development Server Startup Script
# Enhanced with graceful process termination and scoped hot reload

set -e

MARGOT_ROOT="$(cd "$(dirname "$0")" && pwd)"
BACKEND_DIR="$MARGOT_ROOT/margot-backend"
FRONTEND_DIR="$MARGOT_ROOT/margot-ui"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
NC='\033[0m' # No Color

# =============================================================================
# Helper Functions: Graceful Process Termination
# =============================================================================

# Graceful kill: SIGTERM first, wait, then SIGKILL if needed
graceful_kill() {
    local pattern="$1"
    local timeout="${2:-3}"

    # Check if any matching processes exist
    if ! pgrep -f "$pattern" >/dev/null 2>&1; then
        return 0
    fi

    echo "  Terminating: $pattern"
    pkill -TERM -f "$pattern" 2>/dev/null || true

    # Wait for graceful shutdown
    local count=0
    while [ $count -lt $timeout ]; do
        if ! pgrep -f "$pattern" >/dev/null 2>&1; then
            echo "  ✓ Gracefully stopped"
            return 0
        fi
        sleep 1
        ((count++))
    done

    # Force kill if still running
    if pgrep -f "$pattern" >/dev/null 2>&1; then
        echo "  Force killing..."
        pkill -9 -f "$pattern" 2>/dev/null || true
    fi
}

# Graceful port cleanup: SIGTERM first, wait, then SIGKILL
graceful_port_kill() {
    local port="$1"
    local timeout="${2:-3}"

    # Check if port is in use
    if ! lsof -ti:$port >/dev/null 2>&1; then
        return 0
    fi

    echo "  Freeing port $port..."
    lsof -ti:$port | xargs kill -TERM 2>/dev/null || true

    # Wait for graceful shutdown
    local count=0
    while [ $count -lt $timeout ]; do
        if ! lsof -i:$port >/dev/null 2>&1; then
            echo "  ✓ Port $port freed"
            return 0
        fi
        sleep 1
        ((count++))
    done

    # Force kill if still in use
    if lsof -i:$port >/dev/null 2>&1; then
        echo "  Force killing port $port..."
        lsof -ti:$port | xargs kill -9 2>/dev/null || true
    fi
}

# =============================================================================
# Cleanup Functions
# =============================================================================

clean_backend() {
    echo -e "${YELLOW}🧹 Cleaning up backend processes...${NC}"

    # Graceful termination of backend processes
    graceful_kill "uvicorn.*app.main" 3
    graceful_kill "python.*run_dev" 3
    graceful_kill "python.*margot-backend" 3
    graceful_kill "google_cloud_mcp_server" 2
    graceful_kill "desktop-commander" 2
    graceful_kill "github.*mcp" 2

    # Free port with grace period
    graceful_port_kill 8000 3

    # Brief delay for OS to release resources
    sleep 0.5

    # Final verification
    if lsof -i:8000 >/dev/null 2>&1; then
        echo -e "${RED}  ERROR: Port 8000 still in use!${NC}"
        lsof -i:8000
        exit 1
    fi
    echo -e "${GREEN}  ✓ Port 8000 verified free${NC}"
}

clean_frontend() {
    echo -e "${YELLOW}🧹 Cleaning up frontend processes...${NC}"

    # Kill in reverse dependency order (children first)
    # 1. The Tauri app binary
    graceful_kill "Margot" 2

    # 2. Cargo/Rust build processes
    graceful_kill "cargo.*build" 2
    graceful_kill "rustc" 2

    # 3. Tauri CLI
    graceful_kill "tauri" 2

    # 4. Vite dev server
    graceful_kill "vite" 2
    graceful_kill "node.*vite" 2

    # Remove stale lock files
    rm -f "$FRONTEND_DIR/src-tauri/target/.cargo-lock" 2>/dev/null && echo "  Removed cargo lock" || true
    rm -f "$FRONTEND_DIR/src-tauri/target/debug/.cargo-lock" 2>/dev/null || true
    rm -f "$FRONTEND_DIR/src-tauri/target/release/.cargo-lock" 2>/dev/null || true

    # Free ports with grace period
    graceful_port_kill 1420 3  # Vite dev server
    graceful_port_kill 1421 2  # HMR websocket

    # Brief delay for OS to release resources
    sleep 0.5

    # Final verification
    if lsof -i:1420 >/dev/null 2>&1; then
        echo -e "${RED}  ERROR: Port 1420 still in use!${NC}"
        lsof -i:1420
        exit 1
    fi
    echo -e "${GREEN}  ✓ Port 1420 verified free${NC}"
}

clean_all() {
    clean_backend
    clean_frontend
    echo -e "${GREEN}✓ Cleanup complete${NC}"
}

# =============================================================================
# Start Functions
# =============================================================================

start_backend() {
    clean_backend
    echo -e "${GREEN}🚀 Starting backend server (hot reload)...${NC}"
    cd "$BACKEND_DIR"

    # Use run_dev.py - properly configured hot reload
    if [ -f "./venv/bin/python" ]; then
        ./venv/bin/python run_dev.py
    else
        python3 run_dev.py
    fi
}

start_frontend() {
    clean_frontend
    echo -e "${GREEN}🚀 Starting frontend server...${NC}"
    cd "$FRONTEND_DIR"
    npm run tauri dev
}

# =============================================================================
# Status and Diagnostics
# =============================================================================

show_status() {
    echo -e "${YELLOW}📊 Development Environment Status${NC}"
    echo ""

    # Backend status
    echo -e "${GREEN}Backend (Port 8000):${NC}"
    if lsof -i:8000 >/dev/null 2>&1; then
        lsof -i:8000 | head -3
    else
        echo "  Not running"
    fi
    echo ""

    # Frontend status
    echo -e "${GREEN}Frontend (Port 1420):${NC}"
    if lsof -i:1420 >/dev/null 2>&1; then
        lsof -i:1420 | head -3
    else
        echo "  Not running"
    fi
    echo ""

    # Related processes
    echo -e "${GREEN}Related Processes:${NC}"
    if ps aux | grep -E 'uvicorn|run_dev|vite|tauri|cargo.*margot|Margot' | grep -v grep | head -8; then
        :
    else
        echo "  None found"
    fi
}

# =============================================================================
# Emergency Kill (Force SIGKILL everything)
# =============================================================================

kill_all() {
    echo -e "${RED}⚠️  Force killing ALL development processes...${NC}"

    # Immediate SIGKILL for everything
    pkill -9 -f "uvicorn" 2>/dev/null || true
    pkill -9 -f "python.*margot" 2>/dev/null || true
    pkill -9 -f "python.*run_dev" 2>/dev/null || true
    pkill -9 -f "google_cloud_mcp_server" 2>/dev/null || true
    pkill -9 -f "desktop-commander" 2>/dev/null || true
    pkill -9 -f "vite" 2>/dev/null || true
    pkill -9 -f "tauri" 2>/dev/null || true
    pkill -9 -f "cargo.*margot" 2>/dev/null || true
    pkill -9 -f "Margot" 2>/dev/null || true

    # Force kill ports
    lsof -ti:8000 | xargs kill -9 2>/dev/null || true
    lsof -ti:1420 | xargs kill -9 2>/dev/null || true
    lsof -ti:1421 | xargs kill -9 2>/dev/null || true

    sleep 1
    echo -e "${GREEN}✓ All processes killed${NC}"
}

# =============================================================================
# Help
# =============================================================================

show_help() {
    echo "Usage: ./dev.sh [command]"
    echo ""
    echo "Commands:"
    echo "  backend  (b)  - Clean & start backend with scoped hot reload"
    echo "  frontend (f)  - Clean & start frontend (Tauri + Vite)"
    echo "  clean    (c)  - Gracefully clean up all processes"
    echo "  status   (s)  - Show running processes and ports"
    echo "  kill     (k)  - Force kill ALL dev processes (emergency)"
    echo ""
    echo "Run in separate terminals:"
    echo "  Terminal 1: ./dev.sh backend"
    echo "  Terminal 2: ./dev.sh frontend"
    echo ""
    echo "Troubleshooting:"
    echo "  1. Check status:  ./dev.sh status"
    echo "  2. Try cleanup:   ./dev.sh clean"
    echo "  3. Force kill:    ./dev.sh kill"
}

# =============================================================================
# Main
# =============================================================================

MODE="${1:-help}"

case "$MODE" in
    backend|back|b)
        start_backend
        ;;
    frontend|front|f)
        start_frontend
        ;;
    clean|c)
        clean_all
        ;;
    status|s)
        show_status
        ;;
    kill|k|kill-all)
        kill_all
        ;;
    help|h|--help|-h)
        show_help
        ;;
    *)
        echo -e "${RED}Unknown command: $MODE${NC}"
        echo ""
        show_help
        exit 1
        ;;
esac
