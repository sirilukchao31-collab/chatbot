#!/bin/bash
set -e

ENV_FILE="apps/chatbot-api/.env"

if [ ! -f "$ENV_FILE" ]; then
  echo "❌  ไม่พบ $ENV_FILE"
  echo "   รัน: cp apps/chatbot-api/.env.example apps/chatbot-api/.env"
  echo "   แล้วใส่ ANTHROPIC_API_KEY ก่อน"
  exit 1
fi

if grep -q "sk-ant-api03-\.\.\." "$ENV_FILE"; then
  echo "❌  กรุณาใส่ ANTHROPIC_API_KEY จริงใน $ENV_FILE ก่อน"
  exit 1
fi

echo "🔨  Building..."
docker compose build

echo "🚀  Starting..."
docker compose up -d

echo ""
echo "✅  Ready"
echo "   Web  → http://localhost"
echo "   API  → http://localhost:8000/docs"
echo ""
echo "หยุด: docker compose down"
