#!/bin/bash
# Margot Development Environment Setup
# Run this with: bash setup.sh

set -e  # Exit on error

echo "Setting up Margot development environment..."
echo ""

# Check if Homebrew is installed
if ! command -v brew &> /dev/null; then
    echo "Installing Homebrew (this takes 5-10 minutes)..."
    /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
    
    # Add Homebrew to PATH for Apple Silicon Macs
    if [[ $(uname -m) == 'arm64' ]]; then
        echo 'eval "$(/opt/homebrew/bin/brew shellenv)"' >> ~/.zprofile
        eval "$(/opt/homebrew/bin/brew shellenv)"
    fi
else
    echo "Homebrew already installed"
fi

# Install Node.js
if ! command -v node &> /dev/null; then
    echo "Installing Node.js..."
    brew install node
else
    echo "Node.js already installed: $(node --version)"
fi

# Install Rust
if ! command -v rustc &> /dev/null; then
    echo "Installing Rust (this takes 5-10 minutes)..."
    curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y
    source $HOME/.cargo/env
else
    echo "Rust already installed: $(rustc --version)"
fi

# Install Python packages
echo "Installing Python packages..."
pip3 install --upgrade pip
pip3 install fastapi uvicorn openai python-dotenv --break-system-packages

echo ""
echo "Development environment setup complete!"
echo ""
echo "Verify installation:"
echo "  - Rust: $(rustc --version 2>/dev/null || echo 'NOT FOUND')"
echo "  - Node: $(node --version 2>/dev/null || echo 'NOT FOUND')"
echo "  - Python: $(python3 --version 2>/dev/null || echo 'NOT FOUND')"
echo ""
echo "IMPORTANT: Close this terminal and open a new one for Rust to work!"
echo ""
echo "Next steps:"
echo "1. Open a NEW terminal"
echo "2. cd /Users/patrickkidwell/Desktop/Margot"
echo "3. Ready to start building!"
