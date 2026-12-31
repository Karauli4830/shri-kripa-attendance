# Shri Kripa Hyundai Employee Attendance App

Mobile-friendly Flask application with employee login, Owner dashboard, employee account creation, GPS boundary validation, selfie capture, check-in/check-out, leave applications and approvals, attendance reports and CSV export.

## Configured
- Dealership GPS centre: 19.6972, 75.0105
- Allowed GPS radius: 100 metres
- Shift: 9:30 AM to 6:30 PM
- Mandatory GPS + selfie for check-in and check-out

## Run on a computer for testing
1. Install Python 3.10+.
2. Open this folder in Terminal/Command Prompt.
3. Run `pip install -r requirements.txt`.
4. Set a strong `SECRET_KEY` and change `OWNER_PASSWORD` environment variables before use.
5. Run `python app.py` and open `http://127.0.0.1:5000`.

First-run owner login defaults (change immediately): Employee ID `OWNER`, password `ChangeMe123!`. Owner can add employees and issue their IDs/passwords.

## Make it available to every employee
Deploy to a web host using HTTPS. GPS and camera access require HTTPS on phones (localhost is the exception). Set environment variables from `.env.example`. For production use PostgreSQL and private persistent photo storage; SQLite and the local uploads folder are intended only for a small pilot. Use a production WSGI server such as Gunicorn (`pip install gunicorn`, start command `gunicorn app:app`). Back up database and photos.

## Production safeguards before rollout
Change default Owner credentials and SECRET_KEY; enable HTTPS; validate the GPS pin at the physical workshop; configure database/photo backups; publish an employee privacy notice and selfie/location retention policy. Device GPS can be inaccurate and this app cannot fully prevent GPS spoofing. It does not yet include payroll, biometric identity verification, shift rosters, push notifications or offline attendance.
