November 9: 
# Start the backend server:
cd /Users/patrickkidwell/Desktop/Margot/margot-backend
source venv/bin/activate
python3 -m uvicorn app.main:app --reload

# Test UI:
open /Users/patrickkidwell/Desktop/Margot/test-ui.html