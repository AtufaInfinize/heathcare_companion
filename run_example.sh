#!/usr/bin/env bash
# Quick-start script — runs a single-turn example through the CLI.

set -euo pipefail

echo "=== Wellbeing Companion — Example Run ==="
echo ""

python cli.py --once "I've been feeling really overwhelmed with work lately. I'm not sleeping well and my energy is low. I have about 30 minutes free this evening."
