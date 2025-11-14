#!/bin/bash
# Test: List all available GSC sites

echo "Testing: List all GSC sites..."
curl -s -X POST http://127.0.0.1:8000/api/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "messages": [
      {
        "role": "user",
        "content": "List all my Google Search Console sites"
      }
    ],
    "stream": false
  }' | python3 -m json.tool
