# Smart Bus Tracking & Student Commute Optimization System

This project is split into:

- `backend/` - Flask API for live bus simulation, ETA logic, alerts, route control, crowding, and analytics
- `frontend/` - Vanilla HTML/CSS/JS dashboard with Google Maps integration

## Run locally

### Backend

```bash
cd backend
pip install -r requirements.txt
python app.py
```

### Frontend

1. Update `frontend/config.js` with your Google Maps API key.
2. Open `frontend/index.html` with Live Server.

## Environment files

- `backend/.env`
- `frontend/config.js`

Both are intentionally gitignored to avoid exposing secrets. For first run, placeholder versions are included locally in the workspace.
