#!/bin/bash
set -e

echo "🚀 Setting up TEKUP Admission development environment..."

# Install Python dependencies
echo "📦 Installing Python dependencies..."
if [ -f "apps/api/requirements.txt" ]; then
    pip install --upgrade pip
    pip install -r apps/api/requirements.txt
fi

if [ -f "apps/ai-worker/requirements.txt" ]; then
    pip install -r apps/ai-worker/requirements.txt
fi

# Install Node.js dependencies
echo "📦 Installing Node.js dependencies..."
if [ -f "apps/frontend/package.json" ]; then
    cd apps/frontend
    npm install
    cd ../..
fi

# Install pre-commit hooks
echo "🔧 Setting up pre-commit hooks..."
if [ -f ".pre-commit-config.yaml" ]; then
    pip install pre-commit
    pre-commit install
fi

# Create .env from example if not exists
echo "⚙️ Setting up environment variables..."
if [ ! -f ".env" ] && [ -f ".env.example" ]; then
    cp .env.example .env
    echo "Created .env from .env.example - please update with your values"
fi

# Wait for services to be ready
echo "⏳ Waiting for services to be ready..."
sleep 5

echo "✅ Development environment setup complete!"
echo ""
echo "📝 Quick Start:"
echo "   make up       - Start all services"
echo "   make logs     - View service logs"
echo "   make down     - Stop all services"
echo "   make test     - Run tests"
echo ""
echo "🌐 Service URLs:"
echo "   Frontend:      http://localhost:3000"
echo "   API Docs:      http://localhost:8000/docs"
echo "   Keycloak:      http://localhost:8080"
echo "   MinIO Console: http://localhost:9001"
echo ""
