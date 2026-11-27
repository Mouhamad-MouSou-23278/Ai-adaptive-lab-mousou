#!/bin/bash
echo "Setting up Python virtual environment..."
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
if [ ! -f .env ]; then
    cp .env.example .env
    echo ".env created. Please fill in your API keys."
fi
echo "Done! Activate with: source .venv/bin/activate"
