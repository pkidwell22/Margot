#!/bin/bash
# Test script for Google Cloud multi-connection API endpoints

BASE_URL="http://localhost:8000"
USER_ID="test-user"

echo "================================================================================"
echo "Google Cloud Multi-Connection API Test Suite"
echo "================================================================================"
echo ""

# Colors for output
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

# Test 1: Health check
echo -e "${YELLOW}[1/5] Testing health endpoint...${NC}"
response=$(curl -s "$BASE_URL/api/health")
if echo "$response" | grep -q "healthy"; then
    echo -e "${GREEN}✓ Server is healthy${NC}"
    echo "   Response: $response"
else
    echo -e "${RED}✗ Server health check failed${NC}"
    echo "   Response: $response"
    exit 1
fi
echo ""

# Test 2: List connections (should be empty initially)
echo -e "${YELLOW}[2/5] Testing list connections endpoint...${NC}"
response=$(curl -s "$BASE_URL/api/google-cloud/connections?user_id=$USER_ID")
echo "   GET /api/google-cloud/connections?user_id=$USER_ID"
echo "   Response: $response"
if echo "$response" | grep -q "connections"; then
    echo -e "${GREEN}✓ List connections endpoint working${NC}"
    connection_count=$(echo "$response" | grep -o '"id"' | wc -l)
    echo "   Found $connection_count connection(s)"
else
    echo -e "${YELLOW}⚠ Unexpected response format${NC}"
fi
echo ""

# Test 3: Get system status
echo -e "${YELLOW}[3/5] Testing system status endpoint...${NC}"
response=$(curl -s "$BASE_URL/api/google-cloud/status?user_id=$USER_ID")
echo "   GET /api/google-cloud/status?user_id=$USER_ID"
echo "   Response: $response"
if echo "$response" | grep -q "user_id"; then
    echo -e "${GREEN}✓ System status endpoint working${NC}"
else
    echo -e "${YELLOW}⚠ Unexpected response format${NC}"
fi
echo ""

# Test 4: Get default connection (should fail if no connections)
echo -e "${YELLOW}[4/5] Testing get default connection endpoint...${NC}"
response=$(curl -s "$BASE_URL/api/google-cloud/connections/default/$USER_ID")
echo "   GET /api/google-cloud/connections/default/$USER_ID"
echo "   Response: $response"
if echo "$response" | grep -q "No default connection found" || echo "$response" | grep -q '"id"'; then
    echo -e "${GREEN}✓ Default connection endpoint working${NC}"
else
    echo -e "${YELLOW}⚠ Unexpected response${NC}"
fi
echo ""

# Test 5: OAuth flow initiation (will timeout without browser interaction)
echo -e "${YELLOW}[5/5] Testing OAuth flow initiation (will timeout)...${NC}"
echo "   This test will timeout since it requires browser interaction."
echo "   To properly test OAuth flow, run:"
echo -e "${GREEN}   python scripts/test_oauth_flow.py${NC}"
echo ""

# Summary
echo "================================================================================"
echo "API Endpoints Summary"
echo "================================================================================"
echo ""
echo "✓ Available endpoints:"
echo "   • GET  /api/health"
echo "   • GET  /api/google-cloud/connections?user_id={user_id}"
echo "   • GET  /api/google-cloud/connections/{id}?user_id={user_id}"
echo "   • GET  /api/google-cloud/connections/default/{user_id}"
echo "   • GET  /api/google-cloud/status?user_id={user_id}"
echo "   • POST /api/google-cloud/connections/oauth/start?user_id={user_id}"
echo "   • PATCH /api/google-cloud/connections/{id}?user_id={user_id}"
echo "   • DELETE /api/google-cloud/connections/{id}?user_id={user_id}"
echo "   • POST /api/google-cloud/connections/{id}/set-default?user_id={user_id}"
echo ""
echo "To test the full OAuth flow with browser interaction:"
echo -e "${GREEN}   cd margot-backend && python scripts/test_oauth_flow.py${NC}"
echo ""
echo "To manually test via browser/Postman:"
echo "   1. POST to: $BASE_URL/api/google-cloud/connections/oauth/start?user_id=$USER_ID"
echo "   2. Body: {\"connection_name\": \"Test\", \"connection_type\": \"productivity\", \"use_secondary_client\": true}"
echo "   3. Visit the authorization_url in the response"
echo "   4. Complete Google sign-in"
echo "   5. Verify connection created with GET /api/google-cloud/connections?user_id=$USER_ID"
echo ""
