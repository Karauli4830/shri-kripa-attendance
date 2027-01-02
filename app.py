import cloudinary
import cloudinary.uploader
import os
import math
import base64
import uuid
import csv
import io

import os
import math
import base64
import uuid
import csv
import io

from zoneinfo import ZoneInfo
from datetime import datetime, date
from functools import wraps

import cloudinary
import cloudinary.uploader

cloudinary.config(
    cloud_name=os.getenv('CLOUDINARY_CLOUD_NAME'),
    api_key=os.getenv('CLOUDINARY_API_KEY'),
    api_secret=os.getenv('CLOUDINARY_API_SECRET'),
    secure=True
)
from datetime import datetime, date
from functools import wraps

from flask import (
    Flask, render_template, request, redirect, url_for,
    flash, send_file, jsonify, abort, send_from_directory
)
from flask_sqlalchemy import SQLAlchemy
from flask_login import (
    LoginManager, UserMixin, login_user, logout_user,
    login_required, current_user
)
from werkzeug.security import generate_password_hash, check_password_hash


# --------------------------------------------------
# APPLICATION CONFIGURATION
# --------------------------------------------------

BASE = os.path.abspath(os.path.dirname(__file__))

app = Flask(__name__)

database_url = os.environ.get(
    'DATABASE_URL',
    'sqlite:///' + os.path.join(BASE, 'attendance.db')
)

if database_url.startswith('postgres://'):
    database_url = 'postgresql://' + database_url[len('postgres://'):]

if database_url.startswith('postgresql://'):
    database_url = database_url.replace(
        'postgresql://',
        'postgresql+psycopg2://',
        1
    )

if os.environ.get('RENDER') and not os.environ.get('SECRET_KEY'):
    raise RuntimeError('Set SECRET_KEY in Render environment variables.')

if os.environ.get('RENDER') and not os.environ.get('OWNER_PASSWORD'):
    raise RuntimeError('Set OWNER_PASSWORD in Render environment variables.')

app.config.update(
    SECRET_KEY=os.environ.get(
        'SECRET_KEY',
        'local-development-only-change-me'
    ),
    SQLALCHEMY_DATABASE_URI=database_url,
    SQLALCHEMY_TRACK_MODIFICATIONS=False,
    MAX_CONTENT_LENGTH=8 * 1024 * 1024,
    UPLOAD_FOLDER=os.environ.get(
        'UPLOAD_FOLDER',
        os.path.join(BASE, 'uploads')
    ),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE='Lax',
    SESSION_COOKIE_SECURE=bool(os.environ.get('RENDER'))
)

os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

db = SQLAlchemy(app)
class Company(db.Model):
    id = db.Column(db.Integer, primary_key=True)

    name = db.Column(
        db.String(150),
        unique=True,
        nullable=False
    )

    active = db.Column(
        db.Boolean,
        default=True
    )

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow
    )
lm = LoginManager(app)
lm.login_view = 'login'


# --------------------------------------------------
# DEALERSHIP SETTINGS
# --------------------------------------------------

SITE_LAT = float(os.getenv('SITE_LAT', '26.5039165'))
SITE_LON = float(os.getenv('SITE_LON', '76.7415367'))
RADIUS = float(os.getenv('GEOFENCE_METRES', '100'))

SHIFT_START = '09:30 AM'
SHIFT_END = '06:30 PM'


# --------------------------------------------------
# DATABASE MODELS
# --------------------------------------------------

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)

    employee_code = db.Column(
        db.String(40),
        unique=True,
        nullable=False
    )

    name = db.Column(db.String(120), nullable=False)

    department = db.Column(
        db.String(80),
        default='General'
    )

    phone = db.Column(db.String(30), default='')

    role = db.Column(
        db.String(20),
        default='employee'
    )

    password_hash = db.Column(
        db.String(255),
        nullable=False
    )

    active = db.Column(
        db.Boolean,
        default=True
    )

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class Attendance(db.Model):
    id = db.Column(db.Integer, primary_key=True)

    user_id = db.Column(
        db.Integer,
        db.ForeignKey('user.id'),
        nullable=False
    )

    work_date = db.Column(
        db.Date,
        nullable=False,
        default=date.today
    )

    check_in = db.Column(db.DateTime)
    check_out = db.Column(db.DateTime)

    in_lat = db.Column(db.Float)
    in_lon = db.Column(db.Float)

    out_lat = db.Column(db.Float)
    out_lon = db.Column(db.Float)

    in_photo = db.Column(db.String(255))
    out_photo = db.Column(db.String(255))

    user = db.relationship(
        'User',
        backref='attendance'
    )

    __table_args__ = (
        db.UniqueConstraint('user_id', 'work_date'),
    )


class LeaveRequest(db.Model):
    id = db.Column(db.Integer, primary_key=True)

    user_id = db.Column(
        db.Integer,
        db.ForeignKey('user.id'),
        nullable=False
    )

    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)

    reason = db.Column(db.Text, nullable=False)

    status = db.Column(
        db.String(20),
        default='Pending'
    )

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow
    )

    user = db.relationship(
        'User',
        backref='leave_requests'
    )


# --------------------------------------------------
# LOGIN AND ACCESS CONTROL
# --------------------------------------------------

@lm.user_loader
def load_user(uid):
    return db.session.get(User, int(uid))


def owner_only(fn):
    @wraps(fn)
    @login_required
    def wrapper(*args, **kwargs):
        if current_user.role != 'owner':
            abort(403)

        return fn(*args, **kwargs)

    return wrapper


# --------------------------------------------------
# DATE AND LOCATION FUNCTIONS
# --------------------------------------------------

def india_now():
    return datetime.now(
        ZoneInfo('Asia/Kolkata')
    ).replace(tzinfo=None)


def india_today():
    return india_now().date()


def distance(a, b, c, d):
    earth_radius = 6371000

    p1 = math.radians(a)
    p2 = math.radians(c)

    dp = math.radians(c - a)
    dl = math.radians(d - b)

    x = (
        math.sin(dp / 2) ** 2
        + math.cos(p1)
        * math.cos(p2)
        * math.sin(dl / 2) ** 2
    )

    return 2 * earth_radius * math.atan2(
        math.sqrt(x),
        math.sqrt(1 - x)
    )


# --------------------------------------------------
# SELFIE STORAGE
# --------------------------------------------------

def save_photo(data, tag):

    if not data or ',' not in data:
        raise ValueError('A selfie is required.')

    head, enc = data.split(',', 1)

    if not any(
        image_type in head
        for image_type in (
            'image/jpeg',
            'image/jpg',
            'image/png',
            'image/webp'
        )
    ):
        raise ValueError('Unsupported selfie format.')

    try:
        raw = base64.b64decode(enc, validate=True)
    except Exception:
        raise ValueError('Invalid selfie data.')

    if len(raw) > 5 * 1024 * 1024:
        raise ValueError('Selfie must be smaller than 5 MB.')

    try:
        result = cloudinary.uploader.upload(
            io.BytesIO(raw),
            folder='shri-kripa-attendance/selfies',
            public_id=f'{tag}_{uuid.uuid4().hex}',
            resource_type='image'
        )

        photo_url = result.get('secure_url')

        if not photo_url:
            raise ValueError('Cloudinary did not return an image URL.')

        return photo_url

    except Exception as error:
        app.logger.exception('Cloudinary selfie upload failed')
        raise ValueError('Selfie upload failed. Please try again.')


# --------------------------------------------------
# HOME AND LOGIN
# --------------------------------------------------

@app.route('/')
def home():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))

    return redirect(url_for('login'))


@app.route('/login', methods=['GET', 'POST'])
def login():

    if request.method == 'POST':

        employee_code = request.form.get(
            'employee_code',
            ''
        ).strip()

        password = request.form.get(
            'password',
            ''
        )

        user = User.query.filter_by(
            employee_code=employee_code,
            active=True
        ).first()

        if user and user.check_password(password):
            login_user(user)
            return redirect(url_for('dashboard'))

        flash(
            'Incorrect Employee ID/password or inactive account.',
            'error'
        )

    return render_template('login.html')


@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))


# --------------------------------------------------
# DASHBOARD
# --------------------------------------------------

@app.route('/dashboard')
@login_required
def dashboard():

    if current_user.role == 'owner':

        people = User.query.filter_by(
            role='employee'
        ).order_by(User.name).all()

        today = india_today()

        records = Attendance.query.filter_by(
            work_date=today
        ).all()

        pending = LeaveRequest.query.filter_by(
            status='Pending'
        ).order_by(
            LeaveRequest.created_at.desc()
        ).all()

        return render_template(
            'admin.html',
            people=people,
            records=records,
            pending=pending,
            today=today
        )

    today = india_today()

    record = Attendance.query.filter_by(
        user_id=current_user.id,
        work_date=today
    ).first()

    leaves = LeaveRequest.query.filter_by(
        user_id=current_user.id
    ).order_by(
        LeaveRequest.created_at.desc()
    ).limit(5).all()

    return render_template(
        'employee.html',
        record=record,
        leaves=leaves,
        today=today
    )


# --------------------------------------------------
# EMPLOYEE CHECK-IN AND CHECK-OUT
# --------------------------------------------------

@app.route('/api/attendance', methods=['POST'])
@login_required
def mark():

    if current_user.role != 'employee':
        return jsonify(
            ok=False,
            error='Employee accounts only.'
        ), 403

    data = request.get_json(silent=True) or {}

    action = data.get('action')

    if action not in ('check-in', 'check-out'):
        return jsonify(
            ok=False,
            error='Invalid attendance action.'
        ), 400

    try:
        lat = float(data['latitude'])
        lon = float(data['longitude'])
    except (KeyError, TypeError, ValueError):
        return jsonify(
            ok=False,
            error='GPS location is required.'
        ), 400

    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return jsonify(
            ok=False,
            error='Invalid GPS coordinates.'
        ), 400
    app.logger.warning(f"GPS DEBUG: SITE={SITE_LAT},{SITE_LON} PHONE={lat},{lon}")

    dist = distance(
        SITE_LAT,
        SITE_LON,
        lat,
        lon
    )

    if dist > RADIUS:
        return jsonify(
            ok=False,
            error=(
                f'You are {round(dist)} metres away. '
                f'Attendance allowed only within '
                f'{int(RADIUS)} metres.'
            )
        ), 403

    today = india_today()

    record = Attendance.query.filter_by(
        user_id=current_user.id,
        work_date=today
    ).first()

    if action == 'check-in':
        if record and record.check_in:
            return jsonify(
                ok=False,
                error='Already checked in today.'
            ), 409

    elif action == 'check-out':
        if not record or not record.check_in:
            return jsonify(
                ok=False,
                error='Please check in first.'
            ), 409

        if record.check_out:
            return jsonify(
                ok=False,
                error='Already checked out today.'
            ), 409

    try:
        photo = save_photo(
            data.get('selfie'),
            action
        )
    except Exception as error:
        return jsonify(
            ok=False,
            error=str(error)
        ), 400

    now = india_now()

    if action == 'check-in':

        if not record:
            record = Attendance(
                user_id=current_user.id,
                work_date=today
            )

            db.session.add(record)

        record.check_in = now
        record.in_lat = lat
        record.in_lon = lon
        record.in_photo = photo

    else:

        record.check_out = now
        record.out_lat = lat
        record.out_lon = lon
        record.out_photo = photo

    db.session.commit()

    return jsonify(
        ok=True,
        message=action.replace('-', ' ').title() + ' recorded.',
        time=now.strftime('%I:%M %p')
    )


# --------------------------------------------------
# EMPLOYEE LEAVE REQUEST
# --------------------------------------------------

@app.route('/leave', methods=['POST'])
@login_required
def leave():

    if current_user.role != 'employee':
        abort(403)

    try:
        start = date.fromisoformat(
            request.form['start_date']
        )

        end = date.fromisoformat(
            request.form['end_date']
        )

        reason = request.form['reason'].strip()

        if end < start or not reason:
            raise ValueError()

        leave_request = LeaveRequest(
            user_id=current_user.id,
            start_date=start,
            end_date=end,
            reason=reason
        )

        db.session.add(leave_request)
        db.session.commit()

        flash(
            'Leave request submitted.',
            'success'
        )

    except Exception:
        db.session.rollback()

        flash(
            'Enter valid dates and reason.',
            'error'
        )

    return redirect(url_for('dashboard'))


# --------------------------------------------------
# OWNER: ADD EMPLOYEE
# --------------------------------------------------

@app.route('/owner/add', methods=['POST'])
@owner_only
def add():

    code = request.form.get(
        'employee_code',
        ''
    ).strip()

    name = request.form.get(
        'name',
        ''
    ).strip()

    password = request.form.get(
        'password',
        ''
    )

    if not code or not name or len(password) < 8:

        flash(
            'Employee ID, name and password (8+ characters) required.',
            'error'
        )

    elif User.query.filter_by(
        employee_code=code
    ).first():

        flash(
            'Employee ID already exists.',
            'error'
        )

    else:

        user = User(
            employee_code=code,
            name=name,
            department=request.form.get(
                'department',
                'General'
            ),
            phone=request.form.get(
                'phone',
                ''
            )
        )

        user.set_password(password)

        db.session.add(user)
        db.session.commit()

        flash(
            'Employee account created.',
            'success'
        )

    return redirect(url_for('dashboard'))


# --------------------------------------------------
# OWNER: ACTIVATE / DEACTIVATE EMPLOYEE
# --------------------------------------------------

@app.route('/owner/toggle/<int:uid>', methods=['POST'])
@owner_only
def toggle(uid):

    user = User.query.get_or_404(uid)

    if user.role == 'owner':
        abort(403)

    user.active = not user.active

    db.session.commit()

    flash(
        'Employee account status updated.',
        'success'
    )

    return redirect(url_for('dashboard'))


# --------------------------------------------------
# OWNER: APPROVE / REJECT LEAVE
# --------------------------------------------------

@app.route('/owner/leave/<int:lid>/<decision>', methods=['POST'])
@owner_only
def decide(lid, decision):

    if decision not in ('Approved', 'Rejected'):
        abort(400)

    leave_request = LeaveRequest.query.get_or_404(lid)

    leave_request.status = decision

    db.session.commit()

    flash(
        'Leave ' + decision.lower() + '.',
        'success'
    )

    return redirect(url_for('dashboard'))


# --------------------------------------------------
# OWNER: ATTENDANCE REPORTS
# --------------------------------------------------

@app.route('/owner/reports')
@owner_only
def reports():

    try:
        start = date.fromisoformat(
            request.args.get(
                'start',
                india_today().replace(day=1).isoformat()
            )
        )

        end = date.fromisoformat(
            request.args.get(
                'end',
                india_today().isoformat()
            )
        )

        if end < start:
            abort(400)

    except ValueError:
        abort(400)

    rows = Attendance.query.filter(
        Attendance.work_date >= start,
        Attendance.work_date <= end
    ).order_by(
        Attendance.work_date.desc()
    ).all()

    return render_template(
        'reports.html',
        rows=rows,
        start=start,
        end=end
    )
@app.route('/employee/reports')
@login_required
def employee_reports():

    rows = Attendance.query.filter(
        Attendance.user_id == current_user.id
    ).order_by(
        Attendance.work_date.desc()
    ).all()

    return render_template(
        'employee_reports.html',
        rows=rows
    )

# --------------------------------------------------
# OWNER: EXPORT ATTENDANCE CSV
# --------------------------------------------------

@app.route('/owner/export')
@owner_only
def export():

    try:
        start = date.fromisoformat(
            request.args.get(
                'start',
                india_today().replace(day=1).isoformat()
            )
        )

        end = date.fromisoformat(
            request.args.get(
                'end',
                india_today().isoformat()
            )
        )

        if end < start:
            abort(400)

    except ValueError:
        abort(400)

    rows = Attendance.query.filter(
        Attendance.work_date >= start,
        Attendance.work_date <= end
    ).order_by(
        Attendance.work_date,
        Attendance.user_id
    ).all()

    output = io.StringIO()

    writer = csv.writer(output)

    writer.writerow([
        'Date',
        'Employee ID',
        'Name',
        'Department',
        'Check In',
        'Check Out',
        'In Latitude',
        'In Longitude',
        'Out Latitude',
        'Out Longitude'
    ])

    for record in rows:

        writer.writerow([
            record.work_date,
            record.user.employee_code,
            record.user.name,
            record.user.department,
            record.check_in or '',
            record.check_out or '',
            record.in_lat or '',
            record.in_lon or '',
            record.out_lat or '',
            record.out_lon or ''
        ])

    file_data = io.BytesIO(
        output.getvalue().encode('utf-8-sig')
    )

    file_data.seek(0)

    return send_file(
        file_data,
        mimetype='text/csv',
        as_attachment=True,
        download_name=f'attendance_{start}_{end}.csv'
    )


# --------------------------------------------------
# OWNER: VIEW ATTENDANCE SELFIES
# --------------------------------------------------


@app.route('/owner/photo/<path:name>')
@owner_only
def photo(name):

    if name.startswith('https://res.cloudinary.com/'):
        return redirect(name)

    return send_from_directory(
        app.config['UPLOAD_FOLDER'],
        name
    )


# --------------------------------------------------
# DATABASE AND OWNER ACCOUNT INITIALIZATION
# --------------------------------------------------

with app.app_context():

    db.create_all()

    owner_code = os.getenv('OWNER_ID', 'OWNER')

    owner_password = os.getenv(
        'OWNER_PASSWORD',
        'ChangeMe123!'
    )

    owner_name = os.getenv(
        'OWNER_NAME',
        'Shri Kripa Hyundai Owner'
    )

    owner = User.query.filter_by(
        employee_code=owner_code
    ).first()

    if not owner:

        owner = User(
            employee_code=owner_code,
            name=owner_name,
            department='Management',
            role='owner',
            active=True
        )

        db.session.add(owner)

    owner.name = owner_name
    owner.department = 'Management'
    owner.role = 'owner'
    owner.active = True

    # Synchronize Owner password with Render setting.
    owner.set_password(owner_password)

    db.session.commit()


# --------------------------------------------------
# START APPLICATION
# --------------------------------------------------

if __name__ == '__main__':

    app.run(
        host='0.0.0.0',
        port=int(os.getenv('PORT', '5000'))
    )
