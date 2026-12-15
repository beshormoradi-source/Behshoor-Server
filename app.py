import os
from datetime import datetime, timezone
from flask import Flask, request, jsonify
from flask_sqlalchemy import SQLAlchemy

app = Flask(__name__)
db_url = os.getenv("DATABASE_URL", "sqlite:///behshoor.db")
if db_url.startswith("postgres://"):
    db_url = db_url.replace("postgres://", "postgresql://", 1)
app.config["SQLALCHEMY_DATABASE_URI"] = db_url
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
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
    if request.path == "/health":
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
