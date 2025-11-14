#!/bin/bash

echo "🧪 Testing CORS OPTIONS Request"
echo "================================"
echo ""

# Wait for backend to be ready
echo "⏳ Waiting for backend to start..."
sleep 2

echo "📡 Sending OPTIONS request to /api/chat/completions"
echo ""

curl -X OPTIONS http://127.0.0.1:8000/api/chat/completions \
  -H "Origin: tauri://localhost" \
  -H "Access-Control-Request-Method: POST" \
  -H "Access-Control-Request-Headers: Content-Type" \
  -i \
  2>&1

echo ""
echo ""
echo "================================"
echo "✅ If status is 200 OK → CORS works!"
echo "❌ If status is 400 Bad Request → CORS broken"
