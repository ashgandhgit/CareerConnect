# CareerConnect - Government & Private Job Portal

## Run the project
1. Open a terminal in the `CareerConnect` folder.
2. Run: `python app.py`
3. Open your browser at: `http://127.0.0.1:5000`

## Files
- `app.py` - Flask backend, SQLite database (`careerconnect.db`), auth, and permitted job API sync
- `seed_data.py` - Initial verified Government & Private job listings linking to official portals
- `index.html` - Minimal UI with Government Jobs, Private & Internships, Dashboard, and Admin modal
- `style.css` - Responsive design system
- `script.js` - Live search, multi-filters, job detail modal with APPLY NOW redirects, and dashboard sync

## Admin Access
- Sign in via the top-right **Sign in** button using:
  - Email: `admin@careerconnect.in`
  - Password: `admin123`
- Once signed in, click **Admin** in the navbar to:
  - Sync live private jobs from permitted public APIs (Remotive & Arbeitnow)
  - Add & verify new Government or Private vacancies with official source URLs
  - Update vacancy status (`Open`, `Closing Soon`, `Closed`) or remove expired listings
