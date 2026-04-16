#!/bin/bash
set -e

DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"

# Create virtual environment if it doesn't exist
if [ ! -d ".venv" ]; then
  echo "Creating virtual environment..."
  python3 -m venv .venv
fi

# Activate and install dependencies
source .venv/bin/activate
pip install -q -r requirements.txt

# Start the Streamlit app
echo ""
echo "  AI News Dashboard"
echo "  Opening http://localhost:8501 in your browser"
echo "  Press Ctrl+C to stop"
echo ""
streamlit run app.py
