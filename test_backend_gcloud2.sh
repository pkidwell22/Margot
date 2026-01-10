#!/bin/bash
# Test explicit Google Analytics query

echo "Testing explicit GA4 query..."
curl -s -X POST http://127.0.0.1:8000/api/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "messages": [
      {
        "role": "user",
        "content": "Use Google Analytics to show me Gate Depot property [CLIENT_PROPERTY_ID] total revenue for November 1-7, 2025"
      }
    ],
    "stream": false
  }' | python3 -m json.tool
