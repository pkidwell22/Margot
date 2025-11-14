#!/bin/bash
# Test Google Cloud integration through Margot backend

echo "Testing Gate Depot revenue query..."
curl -s -X POST http://127.0.0.1:8000/api/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "messages": [
      {
        "role": "user",
        "content": "What was Gate Depot'\''s total revenue for the last 7 days?"
      }
    ],
    "stream": false
  }' | python3 -m json.tool
