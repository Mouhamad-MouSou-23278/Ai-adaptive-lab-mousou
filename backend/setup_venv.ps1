# AI Lab Cloud Code Workspace - Backend Setup Script
Write-Host "Setting up Python virtual environment..." -ForegroundColor Green

# Create venv
python -m venv .venv

# Activate
.\.venv\Scripts\Activate.ps1

# Upgrade pip
python -m pip install --upgrade pip

# Install requirements
pip install -r requirements.txt

# Copy .env example if .env doesn't exist
if (-not (Test-Path .env)) {
    Copy-Item .env.example .env
    Write-Host ".env file created from template. Please fill in your API keys." -ForegroundColor Yellow
}

Write-Host "Setup complete! Activate venv with: .\.venv\Scripts\Activate.ps1" -ForegroundColor Green
