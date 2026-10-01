# MANIT Attendance System - React UI Integration

This project now includes a modern React + Vite + Tailwind CSS frontend alongside the existing Flask backend.

## Architecture

- **Frontend**: React 19 + Vite 8 + Tailwind CSS v4 (runs on port 5173)
- **Backend**: Flask Python API (runs on port 5000)
- **Communication**: React proxies API calls to Flask backend via Vite proxy configuration

## Setup Instructions

### Prerequisites

- Python 3.8+
- Node.js 18+
- pnpm (preferred) or npm

### Backend Setup (Flask)

1. Activate Python virtual environment:
```bash
source .venv/bin/activate  # On macOS/Linux
# or
.venv\Scripts\activate  # On Windows
```

2. Install Python dependencies:
```bash
pip install -r requirements.txt
```

3. Set up environment variables (copy from example):
```bash
cp .env.example .env
# Edit .env with your configuration
```

4. Start Flask backend:
```bash
python app.py
```

The Flask API will run on `http://localhost:5000`

### Frontend Setup (React)

1. Install Node dependencies:
```bash
# If you have pnpm installed (recommended)
pnpm install

# Or use npm
npm install
```

2. Start React development server:
```bash
# With pnpm
pnpm dev

# Or with npm
npm run dev
```

The React frontend will run on `http://localhost:5173`

## Current Status

The React UI is currently in **preview mode** with a beautiful design from Figma Make. The UI includes:

- Landing page with feature showcase
- Student and Professor authentication pages
- Professor dashboard with QR code generation
- Student portal with attendance tracking
- History/reports page
- Wi-Fi restriction page

## Next Steps for Full Integration

To make the React UI fully functional with your Flask backend:

1. **Connect Authentication**: Update the React AuthPage component to call Flask login/register endpoints
2. **Integrate API Calls**: Replace mock data in React components with real Flask API calls
3. **Session Management**: Implement proper session handling between React and Flask
4. **Build for Production**: Run `npm run build` to create optimized static files
5. **Serve with Flask**: Configure Flask to serve the built React app instead of the old HTML templates

## Development Workflow

While developing:

1. Keep both servers running:
   - Flask: `python app.py` (port 5000)
   - React: `npm run dev` (port 5173)

2. The React dev server proxies API calls to Flask automatically via the Vite config

3. Make changes to React components - they'll hot-reload automatically

4. Make changes to Flask - restart the Flask server to see changes

## Old Templates

The old HTML templates in the `templates/` folder are still available and will be used as fallback until full React integration is complete.

## File Structure

```
manit_attendance_fixed-4/
├── app.py                    # Flask backend
├── db.py                     # Database layer
├── config.py                 # Configuration
├── requirements.txt          # Python dependencies
├── src/                      # React source
│   ├── App.tsx              # Main React component
│   ├── main.tsx             # React entry point
│   └── index.css            # Global styles
├── templates/               # Old HTML templates (fallback)
├── static/                  # Static assets
├── package.json             # Node dependencies
├── vite.config.ts           # Vite configuration
└── dist/                    # Built React app (after `npm run build`)
```

## Troubleshooting

### CORS Errors
If you see CORS errors in the browser console, ensure:
- Flask backend is running on port 5000
- CORS is enabled in app.py (already configured)
- React dev server is running on port 5173

### npm install fails
If npm has permission issues, try:
```bash
npm cache clean --force
npm install
```

Or use pnpm instead (faster and handles permissions better):
```bash
npm install -g pnpm
pnpm install
```

### Flask routes not accessible
Check that:
- Flask is running on port 5000
- No firewall is blocking port 5000
- The routes are defined in app.py

## Production Deployment

For production:

1. Build the React app:
```bash
npm run build
```

2. Configure Flask to serve the built files from `dist/` directory

3. Update Flask routes to serve React app as the main frontend

4. Disable the old HTML template routes

## Notes

- The current React UI is a design preview from Figma Make
- Full backend integration requires connecting the React components to Flask APIs
- The Wi-Fi restriction logic in Flask will still work with the React frontend
- Session management will need to be implemented for React-Flask communication
