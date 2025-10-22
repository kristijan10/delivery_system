import os
import re
from datetime import datetime, timedelta, timezone

from flask import Flask, request, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from werkzeug.security import generate_password_hash, check_password_hash
import jwt

# ==============================
# Config
# "mysql+pymysql://root:123@localhost:3306/delivery_db"
# ==============================
class Config:
    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL",
        "mysql+pymysql://flaskuser:flaskpass@db:3306/delivery_db"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

SECRET_KEY = "JWT_SECRET_DEV_KEY"

# ==============================
# App, DB i Migrate
# ==============================
app = Flask(__name__)
app.config.from_object(Config)

db = SQLAlchemy(app)
migrate = Migrate(app, db)

# ==============================
# Models
# ==============================
class User(db.Model):
    __tablename__ = "user"
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), unique=True, nullable=False)
    password = db.Column(db.String(255), nullable=False)
    first_name = db.Column(db.String(100))
    last_name = db.Column(db.String(100))
    role = db.Column(
        db.Enum('customer', 'owner', 'courier', name='user_roles'),
        nullable=False
    )

# ==============================
# Helper functions
# ==============================
def is_valid_email(email):
    pattern = r'^[\w\.-]+@[\w\.-]+\.\w{2,}$'
    return re.match(pattern, email) is not None

# ==============================
# Routes
# ==============================
@app.route("/register_customer", methods=["POST"])
@app.route("/register_courier", methods=["POST"])
def register_user():
    data = request.get_json()

    for field in ["forename", "surname", "email", "password"]:
        if field not in data or not data[field]:
            return jsonify({"message": f"Field {field} is missing."}), 400

    if not is_valid_email(data["email"]):
        return jsonify({"message": "Invalid email."}), 400

    if len(data["password"]) < 8:
        return jsonify({"message": "Invalid password."}), 400

    if User.query.filter_by(email=data["email"]).first():
        return jsonify({"message": "Email already exists."}), 400

    role = "customer" if request.path.endswith("customer") else "courier"

    user = User(
        first_name=data["forename"],
        last_name=data["surname"],
        email=data["email"],
        password=generate_password_hash(data["password"], method='pbkdf2:sha256'),
        role=role
    )

    db.session.add(user)
    db.session.commit()
    return "", 200

@app.route("/login", methods=["POST"])
def login():
    data = request.get_json()

    for field in ["email", "password"]:
        if field not in data or not data[field]:
            return jsonify({"message": f"Field {field} is missing."}), 400

    if not is_valid_email(data["email"]):
        return jsonify({"message": "Invalid email."}), 400

    user = User.query.filter_by(email=data["email"]).first()
    if not user or not check_password_hash(user.password, data["password"]):
        return jsonify({"message": "Invalid credentials."}), 400

    payload = {
        "sub": user.email,
        "email": user.email,
        "forename": user.first_name,
        "surname": user.last_name,
        "role": user.role,
        "roles": [user.role],
        "type": "access",
        "nbf": datetime.now(timezone.utc),
        "exp": datetime.now(timezone.utc) + timedelta(hours=1)
    }

    token = jwt.encode(payload, SECRET_KEY, algorithm="HS256")
    return jsonify({"accessToken": token}), 200

@app.route("/delete", methods=["POST"])
def delete_user():
    auth_header = request.headers.get("Authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        return jsonify({"msg": "Missing Authorization Header"}), 401

    token = auth_header.split(" ")[1]

    try:
        decoded = jwt.decode(token, SECRET_KEY, algorithms=["HS256"])
        email = decoded.get("email")

        user = User.query.filter_by(email=email).first()
        if not user:
            return jsonify({"message": "Unknown user."}), 400

        db.session.delete(user)
        db.session.commit()
        return "", 200

    except jwt.ExpiredSignatureError:
        return jsonify({"message": "Token expired."}), 400
    except jwt.InvalidTokenError:
        return jsonify({"message": "Invalid token."}), 400

# ==============================
# DB Initialization
# ==============================
def init_db():
    with app.app_context():
        db.create_all()

        existing_owner = User.query.filter_by(email="onlymoney@gmail.com").first()
        if not existing_owner:
            print("Adding initial owner: Scrooge McDuck")
            owner = User(
                first_name="Scrooge",
                last_name="McDuck",
                email="onlymoney@gmail.com",
                password=generate_password_hash("evenmoremoney", method='pbkdf2:sha256'),
                role="owner"
            )
            db.session.add(owner)
            db.session.commit()
        else:
            print("Owner already exists")

# ==============================
# Main
# ==============================
if __name__ == "__main__":
    init_db()
    print("Database initialized successfully!")
    app.run(host="0.0.0.0", port=5001)
