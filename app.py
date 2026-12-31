import os, math, base64, uuid, csv, io
from zoneinfo import ZoneInfo
from datetime import datetime, date
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, flash, send_file, jsonify, abort, send_from_directory
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash

BASE=os.path.abspath(os.path.dirname(__file__))
app=Flask(__name__)
database_url=os.environ.get('DATABASE_URL','sqlite:///'+os.path.join(BASE,'attendance.db'))
if database_url.startswith('postgres://'):
 database_url='postgresql://'+database_url[len('postgres://'):]
if database_url.startswith('postgresql://'):
 database_url=database_url.replace('postgresql://','postgresql+psycopg2://',1)
if os.environ.get('RENDER') and not os.environ.get('SECRET_KEY'):
 raise RuntimeError('Set a strong SECRET_KEY in Render environment variables.')
if os.environ.get('RENDER') and not os.environ.get('OWNER_PASSWORD'):
 raise RuntimeError('Set OWNER_PASSWORD in Render environment variables before deployment.')
app.config.update(SECRET_KEY=os.environ.get('SECRET_KEY','local-development-only-change-me'), SQLALCHEMY_DATABASE_URI=database_url, SQLALCHEMY_TRACK_MODIFICATIONS=False, MAX_CONTENT_LENGTH=8*1024*1024, UPLOAD_FOLDER=os.environ.get('UPLOAD_FOLDER',os.path.join(BASE,'uploads')), SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax', SESSION_COOKIE_SECURE=bool(os.environ.get('RENDER')))
os.makedirs(app.config['UPLOAD_FOLDER'],exist_ok=True)
db=SQLAlchemy(app); lm=LoginManager(app); lm.login_view='login'
SITE_LAT=float(os.getenv('SITE_LAT','19.6972')); SITE_LON=float(os.getenv('SITE_LON','75.0105')); RADIUS=float(os.getenv('GEOFENCE_METRES','100'))

class User(UserMixin,db.Model):
 id=db.Column(db.Integer,primary_key=True); employee_code=db.Column(db.String(40),unique=True,nullable=False); name=db.Column(db.String(120),nullable=False); department=db.Column(db.String(80),default='General'); phone=db.Column(db.String(30),default=''); role=db.Column(db.String(20),default='employee'); password_hash=db.Column(db.String(255),nullable=False); active=db.Column(db.Boolean,default=True)
 def set_password(self,p): self.password_hash=generate_password_hash(p)
 def check_password(self,p): return check_password_hash(self.password_hash,p)
class Attendance(db.Model):
 id=db.Column(db.Integer,primary_key=True); user_id=db.Column(db.Integer,db.ForeignKey('user.id'),nullable=False); work_date=db.Column(db.Date,nullable=False,default=date.today); check_in=db.Column(db.DateTime); check_out=db.Column(db.DateTime); in_lat=db.Column(db.Float); in_lon=db.Column(db.Float); out_lat=db.Column(db.Float); out_lon=db.Column(db.Float); in_photo=db.Column(db.String(255)); out_photo=db.Column(db.String(255)); user=db.relationship('User',backref='attendance'); __table_args__=(db.UniqueConstraint('user_id','work_date'),)
class LeaveRequest(db.Model):
 id=db.Column(db.Integer,primary_key=True); user_id=db.Column(db.Integer,db.ForeignKey('user.id'),nullable=False); start_date=db.Column(db.Date,nullable=False); end_date=db.Column(db.Date,nullable=False); reason=db.Column(db.Text,nullable=False); status=db.Column(db.String(20),default='Pending'); created_at=db.Column(db.DateTime,default=datetime.utcnow); user=db.relationship('User',backref='leave_requests')
@lm.user_loader
def load_user(uid): return db.session.get(User,int(uid))
def owner_only(fn):
 @wraps(fn)
 @login_required
 def w(*a,**k):
  if current_user.role!='owner': abort(403)
  return fn(*a,**k)
 return w
def distance(a,b,c,d):
 r=6371000; p1,p2=math.radians(a),math.radians(c); dp=math.radians(c-a); dl=math.radians(d-b); x=math.sin(dp/2)**2+math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2; return 2*r*math.atan2(math.sqrt(x),math.sqrt(1-x))
def save_photo(data,tag):
 if not data or ',' not in data: raise ValueError('A selfie is required.')
 head,enc=data.split(',',1)
 if not any(x in head for x in ('image/jpeg','image/jpg','image/png','image/webp')): raise ValueError('Unsupported selfie format.')
 raw=base64.b64decode(enc,validate=True)
 if len(raw)>5*1024*1024: raise ValueError('Selfie must be smaller than 5 MB.')
 ext='png' if 'png' in head else 'webp' if 'webp' in head else 'jpg'; name=f'{tag}_{uuid.uuid4().hex}.{ext}'
 with open(os.path.join(app.config['UPLOAD_FOLDER'],name),'wb') as f:f.write(raw)
 return name
@app.context_processor
def settings(): return dict(geofence=int(RADIUS),shift_start='09:30 AM',shift_end='06:30 PM')
def india_now(): return datetime.now(ZoneInfo('Asia/Kolkata')).replace(tzinfo=None)
def india_today(): return india_now().date()
@app.route('/')
def home(): return redirect(url_for('dashboard') if current_user.is_authenticated else url_for('login'))
@app.route('/login',methods=['GET','POST'])
def login():
 if request.method=='POST':
  u=User.query.filter_by(employee_code=request.form.get('employee_code','').strip(),active=True).first()
  if u and u.check_password(request.form.get('password','')):
   login_user(u); return redirect(url_for('dashboard'))
  flash('Incorrect Employee ID/password or inactive account.','error')
 return render_template('login.html')
@app.route('/logout')
@login_required
def logout(): logout_user(); return redirect(url_for('login'))
@app.route('/dashboard')
@login_required
def dashboard():
 if current_user.role=='owner':
  people=User.query.filter_by(role='employee').order_by(User.name).all(); today=india_today(); records=Attendance.query.filter_by(work_date=today).all(); pending=LeaveRequest.query.filter_by(status='Pending').order_by(LeaveRequest.created_at.desc()).all()
  return render_template('admin.html',people=people,records=records,pending=pending,today=today)
 today=india_today(); record=Attendance.query.filter_by(user_id=current_user.id,work_date=today).first(); leaves=LeaveRequest.query.filter_by(user_id=current_user.id).order_by(LeaveRequest.created_at.desc()).limit(5).all()
 return render_template('employee.html',record=record,leaves=leaves,today=today)
@app.route('/api/attendance',methods=['POST'])
@login_required
def mark():
 if current_user.role!='employee': return jsonify(ok=False,error='Employee accounts only.'),403
 d=request.get_json(silent=True) or {}
 try: lat=float(d['latitude']); lon=float(d['longitude'])
 except: return jsonify(ok=False,error='GPS location is required.'),400
 if not(-90<=lat<=90 and -180<=lon<=180): return jsonify(ok=False,error='Invalid GPS coordinates.'),400
 dist=distance(SITE_LAT,SITE_LON,lat,lon)
 if dist>RADIUS:return jsonify(ok=False,error=f'You are {round(dist)} metres away. Attendance allowed only within {int(RADIUS)} metres.'),403
 try: photo=save_photo(d.get('selfie'),d.get('action','attendance'))
 except Exception as e:return jsonify(ok=False,error=str(e)),400
 today=india_today(); rec=Attendance.query.filter_by(user_id=current_user.id,work_date=today).first(); now=india_now(); action=d.get('action')
 if action=='check-in':
  if rec and rec.check_in:return jsonify(ok=False,error='Already checked in today.'),409
  if not rec:rec=Attendance(user_id=current_user.id,work_date=today);db.session.add(rec)
  rec.check_in=now;rec.in_lat=lat;rec.in_lon=lon;rec.in_photo=photo
 elif action=='check-out':
  if not rec or not rec.check_in:return jsonify(ok=False,error='Please check in first.'),409
  if rec.check_out:return jsonify(ok=False,error='Already checked out today.'),409
  rec.check_out=now;rec.out_lat=lat;rec.out_lon=lon;rec.out_photo=photo
 else:return jsonify(ok=False,error='Invalid attendance action.'),400
 db.session.commit();return jsonify(ok=True,message=action.replace('-',' ').title()+' recorded.',time=now.strftime('%I:%M %p'))
@app.route('/leave',methods=['POST'])
@login_required
def leave():
 if current_user.role!='employee':abort(403)
 try:
  s=date.fromisoformat(request.form['start_date']);e=date.fromisoformat(request.form['end_date']);reason=request.form['reason'].strip()
  if e<s or not reason:raise ValueError()
  db.session.add(LeaveRequest(user_id=current_user.id,start_date=s,end_date=e,reason=reason));db.session.commit();flash('Leave request submitted.','success')
 except:flash('Enter valid dates and reason.','error')
 return redirect(url_for('dashboard'))
@app.route('/owner/add',methods=['POST'])
@owner_only
def add():
 code=request.form.get('employee_code','').strip();name=request.form.get('name','').strip();pw=request.form.get('password','')
 if not code or not name or len(pw)<8:flash('Employee ID, name and password (8+ characters) required.','error')
 elif User.query.filter_by(employee_code=code).first():flash('Employee ID already exists.','error')
 else:
  u=User(employee_code=code,name=name,department=request.form.get('department','General'),phone=request.form.get('phone',''));u.set_password(pw);db.session.add(u);db.session.commit();flash('Employee account created.','success')
 return redirect(url_for('dashboard'))
@app.route('/owner/toggle/<int:uid>',methods=['POST'])
@owner_only
def toggle(uid):
 u=User.query.get_or_404(uid)
 if u.role=='owner':abort(403)
 u.active=not u.active;db.session.commit();flash('Employee account status updated.','success');return redirect(url_for('dashboard'))
@app.route('/owner/leave/<int:lid>/<decision>',methods=['POST'])
@owner_only
def decide(lid,decision):
 if decision not in ('Approved','Rejected'):abort(400)
 l=LeaveRequest.query.get_or_404(lid);l.status=decision;db.session.commit();flash('Leave '+decision.lower()+'.','success');return redirect(url_for('dashboard'))
@app.route('/owner/reports')
@owner_only
def reports():
 try:s=date.fromisoformat(request.args.get('start',india_today().replace(day=1).isoformat()));e=date.fromisoformat(request.args.get('end',india_today().isoformat()))
 except:abort(400)
 rows=Attendance.query.filter(Attendance.work_date>=s,Attendance.work_date<=e).order_by(Attendance.work_date.desc()).all();return render_template('reports.html',rows=rows,start=s,end=e)
@app.route('/owner/export')
@owner_only
def export():
 s=date.fromisoformat(request.args.get('start',india_today().replace(day=1).isoformat()));e=date.fromisoformat(request.args.get('end',india_today().isoformat()));rows=Attendance.query.filter(Attendance.work_date>=s,Attendance.work_date<=e).order_by(Attendance.work_date,Attendance.user_id).all();out=io.StringIO();w=csv.writer(out);w.writerow(['Date','Employee ID','Name','Department','Check In','Check Out','In Latitude','In Longitude','Out Latitude','Out Longitude'])
 for r in rows:w.writerow([r.work_date,r.user.employee_code,r.user.name,r.user.department,r.check_in or '',r.check_out or '',r.in_lat or '',r.in_lon or '',r.out_lat or '',r.out_lon or ''])
 b=io.BytesIO(out.getvalue().encode('utf-8-sig'));b.seek(0);return send_file(b,mimetype='text/csv',as_attachment=True,download_name=f'attendance_{s}_{e}.csv')
@app.route('/owner/photo/<path:name>')
@owner_only
def photo(name):return send_from_directory(app.config['UPLOAD_FOLDER'],name)
with app.app_context():
 db.create_all()
code = os.getenv('OWNER_ID', 'OWNER')
pw = os.getenv('OWNER_PASSWORD', 'ChangeMe123!')

u = User.query.filter_by(employee_code=code).first()

if not u:
    u = User(
        employee_code=code,
        name=os.getenv('OWNER_NAME', 'Shri Kripa Hyundai Owner'),
        department='Management',
        role='owner'
    )
    db.session.add(u)

u.set_password(pw)
db.session.commit()
 if not u:u=User(employee_code=code,name=os.getenv('OWNER_NAME','Shri Kripa Hyundai Owner'),department='Management',role='owner');u.set_password(pw);db.session.add(u);db.session.commit()
if __name__=='__main__':app.run(host='0.0.0.0',port=int(os.getenv('PORT','5000')))
