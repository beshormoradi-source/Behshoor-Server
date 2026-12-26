import os
from datetime import datetime, timezone
from flask import Flask, request, jsonify, g
from functools import wraps
import secrets, hashlib
from werkzeug.security import generate_password_hash, check_password_hash
from flask_sqlalchemy import SQLAlchemy

app = Flask(__name__)
db_url = os.getenv("DATABASE_URL", "sqlite:///behshoor.db")
if db_url.startswith("postgres://"):
    db_url = db_url.replace("postgres://", "postgresql://", 1)
app.config["SQLALCHEMY_DATABASE_URI"] = db_url
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
# Render/PostgreSQL may close idle SSL connections. Validate pooled connections
# before use and recycle them regularly so login commits do not reuse stale sockets.
app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
    "pool_pre_ping": True,
    "pool_recycle": 240,
    "pool_timeout": 30,
    "pool_size": 5,
    "max_overflow": 2,
}
if db_url.startswith("postgresql://"):
    app.config["SQLALCHEMY_ENGINE_OPTIONS"]["connect_args"] = {"connect_timeout": 10}
db = SQLAlchemy(app)

API_KEY = os.getenv("BEHSHOOR_API_KEY", "")

class Customer(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(160), nullable=False)
    phone = db.Column(db.String(50), default="")
    address = db.Column(db.Text, default="")
    active = db.Column(db.Boolean, default=True)

class Driver(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(160), nullable=False)
    username = db.Column(db.String(80), unique=True, nullable=False)
    pin = db.Column(db.String(128), nullable=False)
    active = db.Column(db.Boolean, default=True)

class Route(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    customer_id = db.Column(db.Integer, db.ForeignKey("customer.id"), nullable=False)
    driver_id = db.Column(db.Integer, db.ForeignKey("driver.id"))
    status = db.Column(db.String(30), default="available")
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

class Delivery(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    route_id = db.Column(db.Integer, db.ForeignKey("route.id"), nullable=False)
    driver_id = db.Column(db.Integer, db.ForeignKey("driver.id"), nullable=False)
    delivered_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

class Location(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    driver_id = db.Column(db.Integer, db.ForeignKey("driver.id"), nullable=False)
    lat = db.Column(db.Float, nullable=False)
    lon = db.Column(db.Float, nullable=False)
    recorded_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

@app.before_request
def protect_api():
    if request.path == "/health" or request.path.startswith("/api/v2/"):
        return
    if not API_KEY or request.headers.get("X-Behshoor-Key") != API_KEY:
        return jsonify(error="Unauthorized"), 401

@app.get("/health")
def health():
    return {"ok": True, "service": "Behshoor API"}

@app.post("/customers")
def add_customer():
    d = request.get_json(force=True)
    c = Customer(name=d["name"].strip(), phone=d.get("phone",""), address=d.get("address",""))
    db.session.add(c); db.session.commit()
    return jsonify(id=c.id, name=c.name), 201

@app.get("/customers")
def customers():
    return jsonify([{"id":c.id,"name":c.name,"phone":c.phone,"address":c.address}
                    for c in Customer.query.filter_by(active=True).order_by(Customer.name).all()])

@app.post("/drivers")
def add_driver():
    d = request.get_json(force=True)
    x = Driver(name=d["name"], username=d["username"], pin=d["pin"])
    db.session.add(x); db.session.commit()
    return jsonify(id=x.id, name=x.name), 201

@app.get("/drivers")
def drivers():
    return jsonify([{"id":x.id,"name":x.name,"username":x.username,"active":x.active}
                    for x in Driver.query.all()])

@app.post("/routes")
def add_route():
    d = request.get_json(force=True)
    if not Customer.query.get(d["customer_id"]):
        return jsonify(error="Customer not found"), 404
    r = Route(customer_id=d["customer_id"], driver_id=d.get("driver_id"))
    db.session.add(r); db.session.commit()
    return jsonify(id=r.id, status=r.status), 201

@app.get("/routes")
def routes():
    rows = Route.query.order_by(Route.id.desc()).all()
    return jsonify([{"id":r.id,"customer_id":r.customer_id,"driver_id":r.driver_id,"status":r.status}
                    for r in rows])

@app.post("/routes/<int:route_id>/claim")
def claim_route(route_id):
    d = request.get_json(force=True)
    r = Route.query.get_or_404(route_id)
    if r.status != "available":
        return jsonify(error="Route is not available"), 409
    r.driver_id = int(d["driver_id"]); r.status = "assigned"
    db.session.commit()
    return jsonify(ok=True)

@app.post("/routes/<int:route_id>/deliver")
def deliver(route_id):
    d = request.get_json(force=True)
    r = Route.query.get_or_404(route_id)
    if not r.driver_id or r.driver_id != int(d["driver_id"]):
        return jsonify(error="Route is not assigned to this driver"), 403
    if r.status == "delivered":
        return jsonify(error="Already delivered"), 409
    r.status = "delivered"
    item = Delivery(route_id=r.id, driver_id=r.driver_id)
    db.session.add(item); db.session.commit()
    return jsonify(ok=True, delivered_at=item.delivered_at.isoformat())

@app.post("/location")
def location():
    d = request.get_json(force=True)
    item = Location(driver_id=int(d["driver_id"]), lat=float(d["lat"]), lon=float(d["lon"]))
    db.session.add(item); db.session.commit()
    return jsonify(ok=True, recorded_at=item.recorded_at.isoformat())

@app.get("/locations")
def locations():
    result = []
    for driver in Driver.query.all():
        p = Location.query.filter_by(driver_id=driver.id).order_by(Location.id.desc()).first()
        if p:
            result.append({"driver_id":driver.id,"driver_name":driver.name,
                           "lat":p.lat,"lon":p.lon,"recorded_at":p.recorded_at.isoformat()})
    return jsonify(result)

@app.get("/deliveries")
def deliveries():
    rows = Delivery.query.order_by(Delivery.id.desc()).all()
    return jsonify([{"id":x.id,"route_id":x.route_id,"driver_id":x.driver_id,
                     "delivered_at":x.delivered_at.isoformat()} for x in rows])

with app.app_context():
    db.create_all()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", 5000)))


# Version 2 API: per-user sessions; no shared API key is embedded in the Android app.
class ApiSession(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    token_hash = db.Column(db.String(64), unique=True, nullable=False)
    role = db.Column(db.String(20), nullable=False)
    user_id = db.Column(db.Integer, nullable=True)
    expires_at = db.Column(db.DateTime, nullable=False)

def _token_hash(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()

def require_session(*roles):
    def outer(fn):
        @wraps(fn)
        def inner(*args, **kwargs):
            raw = request.headers.get("Authorization", "")
            token = raw[7:] if raw.startswith("Bearer ") else ""
            session = ApiSession.query.filter_by(token_hash=_token_hash(token)).first() if token else None
            now = datetime.now(timezone.utc)
            if not session or session.expires_at.replace(tzinfo=timezone.utc) <= now:
                return jsonify(error="ورود منقضی شده است"), 401
            if roles and session.role not in roles:
                return jsonify(error="دسترسی غیرمجاز"), 403
            g.session = session
            return fn(*args, **kwargs)
        return inner
    return outer

@app.post("/api/v2/login")
def v2_login():
    data = request.get_json(silent=True) or {}
    role, username, pin = data.get("role"), str(data.get("username","")).strip(), str(data.get("pin",""))
    if not username or not pin or role not in ("manager", "driver"):
        return jsonify(error="اطلاعات ورود ناقص است"), 400
    user_id = None
    if role == "manager":
        expected_user = os.getenv("MANAGER_USERNAME", "")
        expected_pin = os.getenv("MANAGER_PASSWORD", "")
        if not expected_user or not expected_pin or not secrets.compare_digest(username, expected_user) or not secrets.compare_digest(pin, expected_pin):
            return jsonify(error="نام کاربری یا رمز اشتباه است"), 401
    else:
        driver = Driver.query.filter_by(username=username, active=True).first()
        if not driver:
            return jsonify(error="نام کاربری یا رمز اشتباه است"), 401
        valid = check_password_hash(driver.pin, pin) if driver.pin.startswith(("pbkdf2:", "scrypt:")) else secrets.compare_digest(driver.pin, pin)
        if not valid:
            return jsonify(error="نام کاربری یا رمز اشتباه است"), 401
        if not driver.pin.startswith(("pbkdf2:", "scrypt:")):
            driver.pin = generate_password_hash(pin)
            db.session.commit()
        user_id = driver.id
    token = secrets.token_urlsafe(36)
    session = ApiSession(token_hash=_token_hash(token), role=role, user_id=user_id,
                         expires_at=datetime.now(timezone.utc) + __import__("datetime").timedelta(days=14))
    db.session.add(session); db.session.commit()
    return jsonify(token=token, role=role, user_id=user_id, name=("مدیر" if role == "manager" else driver.name if role == "driver" else ""))

@app.post("/api/v2/logout")
@require_session()
def v2_logout():
    db.session.delete(g.session); db.session.commit()
    return jsonify(ok=True)

@app.get("/api/v2/customers")
@require_session("manager")
def v2_customers():
    return jsonify([{"id":x.id,"name":x.name,"phone":x.phone,"address":x.address} for x in Customer.query.filter_by(active=True).order_by(Customer.name).all()])

@app.post("/api/v2/customers")
@require_session("manager")
def v2_add_customer():
    d=request.get_json(silent=True) or {}
    name=str(d.get("name","")).strip()
    if not name: return jsonify(error="نام مشتری الزامی است"),400
    x=Customer(name=name,phone=str(d.get("phone","")),address=str(d.get("address","")))
    db.session.add(x);db.session.commit()
    return jsonify(id=x.id,name=x.name),201

@app.post("/api/v2/drivers")
@require_session("manager")
def v2_add_driver():
    d=request.get_json(silent=True) or {}
    name=str(d.get("name","")).strip(); username=str(d.get("username","")).strip(); pin=str(d.get("pin",""))
    if not name or not username or len(pin)<4: return jsonify(error="نام، نام کاربری و رمز حداقل چهاررقمی لازم است"),400
    if Driver.query.filter_by(username=username).first(): return jsonify(error="این نام کاربری قبلاً ثبت شده است"),409
    x=Driver(name=name,username=username,pin=generate_password_hash(pin))
    db.session.add(x);db.session.commit()
    return jsonify(id=x.id,name=x.name),201

@app.get("/api/v2/routes")
@require_session("manager","driver")
def v2_routes():
    q=Route.query.order_by(Route.id.desc())
    if g.session.role=="driver": q=q.filter((Route.status=="available") | (Route.driver_id==g.session.user_id))
    return jsonify([{"id":r.id,"customer_id":r.customer_id,"customer_name":Customer.query.get(r.customer_id).name if Customer.query.get(r.customer_id) else "مشتری","driver_id":r.driver_id,"status":r.status,"address":Customer.query.get(r.customer_id).address if Customer.query.get(r.customer_id) else ""} for r in q.all()])

@app.post("/api/v2/routes")
@require_session("manager")
def v2_add_route():
    d=request.get_json(silent=True) or {}
    customer=Customer.query.get(d.get("customer_id"))
    if not customer or not customer.active: return jsonify(error="مشتری پیدا نشد"),404
    x=Route(customer_id=customer.id);db.session.add(x);db.session.commit()
    return jsonify(id=x.id,status=x.status),201

@app.post("/api/v2/routes/<int:route_id>/claim")
@require_session("driver")
def v2_claim(route_id):
    x=Route.query.get_or_404(route_id)
    if x.status!="available": return jsonify(error="این مسیر قبلاً انتخاب شده است"),409
    x.driver_id=g.session.user_id;x.status="assigned";db.session.commit()
    return jsonify(ok=True)

@app.post("/api/v2/routes/<int:route_id>/deliver")
@require_session("driver")
def v2_deliver(route_id):
    x=Route.query.get_or_404(route_id)
    if x.driver_id!=g.session.user_id or x.status!="assigned": return jsonify(error="این مسیر متعلق به شما نیست"),403
    x.status="delivered";item=Delivery(route_id=x.id,driver_id=g.session.user_id);db.session.add(item);db.session.commit()
    return jsonify(ok=True,delivered_at=item.delivered_at.isoformat())

@app.get("/api/v2/deliveries")
@require_session("manager")
def v2_deliveries():
    return jsonify([{"id":x.id,"route_id":x.route_id,"driver_id":x.driver_id,"delivered_at":x.delivered_at.isoformat()} for x in Delivery.query.order_by(Delivery.id.desc()).all()])
