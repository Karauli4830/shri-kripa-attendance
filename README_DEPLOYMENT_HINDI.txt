SHRI KRIPA HYUNDAI ATTENDANCE APP – DEPLOYMENT FILES

Configured settings:
- Location: 19.6972, 75.0105
- GPS radius: 100 metres
- Shift: 09:30 AM to 06:30 PM (India time)
- Attendance: GPS + selfie at check-in and check-out

IMPORTANT: This package is the app source code. It is not a hosted/live website yet.

For Render production deployment, configure these environment variables:
SECRET_KEY = a long random secret (do not share it)
OWNER_ID = OWNER
OWNER_PASSWORD = set a new strong password (do not use the demo password)
OWNER_NAME = Shri Kripa Hyundai Owner
DATABASE_URL = Render PostgreSQL Internal Database URL
SITE_LAT = 19.6972
SITE_LON = 75.0105
GEOFENCE_METRES = 100
UPLOAD_FOLDER = /var/data/uploads

Render Web Service settings:
Build Command: pip install -r requirements.txt
Start Command: gunicorn app:app
Add a persistent disk mounted at /var/data for selfie files.
Create a managed PostgreSQL database and use its Internal Database URL.
Set up HTTPS (Render provides HTTPS on its onrender.com domain).

Owner first login after fresh deployment:
Employee ID: value of OWNER_ID (default OWNER)
Password: value set in OWNER_PASSWORD
Immediately keep it private.

Production caveats:
- App should be reviewed and tested before real employee data is entered.
- A Render persistent disk and PostgreSQL may require paid plans. Check current prices before creating paid resources.
- Configure database backups and photo retention/privacy policy.
- GPS depends on phone location accuracy and cannot fully prevent spoofing.
