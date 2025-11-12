November 9: 
# Start the backend server:
cd /Users/user/Desktop/Margot/margot-backend
source venv/bin/activate
python3 -m uvicorn app.main:app --reload

# Test UI:
open /Users/user/Desktop/Margot/test-ui.html