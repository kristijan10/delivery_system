import os
from datetime import datetime
from decimal import Decimal
import jwt
import pymysql
from flask import Flask, request, jsonify
from flask_sqlalchemy import SQLAlchemy
import csv
import io
import requests
from sqlalchemy import Numeric

app = Flask(__name__)

# MySQL konfiguracija preko env varijabli
DB_USER = os.getenv('MYSQL_USER', 'flaskuser')
DB_PASSWORD = os.getenv('MYSQL_PASSWORD', 'flaskpass')
DB_HOST = os.getenv('MYSQL_HOST', 'localhost')
DB_NAME = os.getenv('MYSQL_DATABASE', 'delivery_db_shop')
SECRET_KEY = os.getenv("SECRET_KEY", "JWT_SECRET_DEV_KEY")

AUTH_SERVICE_URL = "http://system1-api:5001"

# SQLAlchemy konfiguracija sa pymysql
app.config['SQLALCHEMY_DATABASE_URI'] = f"mysql+pymysql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}/{DB_NAME}"
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)

# ----------------- MODELI -----------------
# Veza m:n između proizvoda i kategorija
product_category = db.Table('product_category',
    db.Column('product_id', db.Integer, db.ForeignKey('product.id'), primary_key=True),
    db.Column('category_id', db.Integer, db.ForeignKey('category.id'), primary_key=True)
)

class Category(db.Model):
    __tablename__ = 'category'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255), unique=True, nullable=False)
    products = db.relationship('Product', secondary=product_category, back_populates='categories')

class Product(db.Model):
    __tablename__ = 'product'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255), unique=True, nullable=False)
    price = db.Column(db.Numeric(10, 2), nullable=False)
    categories = db.relationship('Category', secondary=product_category, back_populates='products')
    order_items = db.relationship('OrderItem', backref='product', lazy=True)

class Order(db.Model):
    __tablename__ = "order"
    id = db.Column(db.Integer, primary_key=True)
    status = db.Column(
        db.Enum("CREATED", "PENDING", "COMPLETE", name="order_status"),
        nullable=False,
        default="CREATED",
    )
    total_price = db.Column(db.Float, nullable=False)

    # Umesto FK — samo ID polje (jer user tabela nije u ovoj bazi)
    customer_id = db.Column(db.Integer, nullable=False)
    courier_id = db.Column(db.Integer, nullable=True)

    timestamp = db.Column(db.DateTime, nullable=False, default=db.func.now())

    # Relacije koje ostaju unutar system2 baze
    items = db.relationship("OrderItem", backref="order", lazy=True)

class OrderItem(db.Model):
    __tablename__ = 'order_item'
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('order.id'), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=False)
    quantity = db.Column(db.Integer, nullable=False)

# ----------------- INICIJALIZACIJA BAZE -----------------
def init_db():
    """Kreira bazu ako ne postoji i sve tabele u SQLAlchemy"""
    # 1. Kreiranje baze preko pymysql (bez specificirane baze)
    conn = pymysql.connect(
        host=DB_HOST,
        user=DB_USER,
        password=DB_PASSWORD,
        charset='utf8mb4',
        cursorclass=pymysql.cursors.DictCursor
    )
    conn.autocommit(True)
    with conn.cursor() as cursor:
        cursor.execute(f"CREATE DATABASE IF NOT EXISTS {DB_NAME}")
    conn.close()

    # 2. Kreiranje tabela u kontekstu Flask aplikacije
    with app.app_context():
        db.create_all()
        print("Baza i tabele su kreirane ili postoje.")

# ----------------- POMOĆNE FUNKCIJE -----------------
def verify_token(token):
    """Proverava validnost JWT tokena i vraća payload ili None."""
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=["HS256"])
        print(payload)
        return payload
    except jwt.ExpiredSignatureError:
        return None
    except jwt.InvalidTokenError:
        return None

def require_token(required_role):
    """Proverava da li postoji Authorization header i validan token."""
    auth_header = request.headers.get("Authorization")
    if not auth_header:
        return None, jsonify({"msg": "Missing Authorization Header"}), 401

    parts = auth_header.split(" ")
    if len(parts) != 2 or parts[0] != "Bearer":
        return None, jsonify({"msg": "Missing Authorization Header"}), 401

    token = parts[1]
    user = verify_token(token)
    if not user:
        return None, jsonify({"msg": "Missing Authorization Header"}), 401

    if required_role:
        roles = user.get("roles", [])
        if not roles and "role" in user:
            roles = [user["role"]]
        if required_role not in roles:
            return None, jsonify({"msg": "Missing Authorization Header"}), 401

    return user, None, None

@app.before_request
def log_request_info():
    print("----- NEW REQUEST -----")
    print("Method:", request.method)
    print("URL:", request.url)
    print("Headers:", dict(request.headers))
    print("Body:", request.get_data(as_text=True))
    print("------------------------")

# ----------------- ENDPOINTI -----------------
@app.route('/update', methods=['POST'])
def update_products():
    user, error_response, status_code = require_token(required_role="owner")
    if error_response:
        return error_response, status_code

    if 'file' not in request.files or request.files['file'].filename == '':
        return jsonify({"message": "Field file is missing."}), 400

    file = request.files['file']

    try:
        lines = file.read().decode('utf-8').splitlines()
    except Exception:
        return jsonify({"message": "Unable to read file."}), 400

    products_to_add = []

    for line_number, line in enumerate(lines):
        values = line.strip().split(',')

        if len(values) != 3:
            return jsonify({"message": f"Incorrect number of values on line {line_number}."}), 400

        category_field, product_name, price_str = values

        try:
            price = float(price_str)
            if price < 0:
                raise ValueError()
        except ValueError:
            return jsonify({"message": f"Incorrect price on line {line_number}."}), 400

        if Product.query.filter_by(name=product_name).first():
            return jsonify({"message": f"Product {product_name} already exists."}), 400

        product = Product(name=product_name, price=price)
        category_names = category_field.split('|')
        for cat_name in category_names:
            category_obj = Category.query.filter_by(name=cat_name).first()
            if not category_obj:
                category_obj = Category(name=cat_name)
                db.session.add(category_obj)  # ⚠️ dodajemo odmah novu kategoriju u sesiju
            product.categories.append(category_obj)

        products_to_add.append(product)

    # Dodajemo sve proizvode u sesiju i commitujemo
    for p in products_to_add:
        db.session.add(p)
    db.session.commit()

    return jsonify({"message": "Products updated successfully."}), 200


# ----------------- STATISTIKA PROIZVODA -----------------
@app.route('/product_statistics', methods=['GET'])
def product_statistics():
    # 1️⃣ Ауторизација власника
    user, error_response, status_code = require_token(required_role="owner")
    if error_response:
        return error_response, status_code

    stats = []
    products = Product.query.all()

    for p in products:
        sold = 0
        waiting = 0

        for item in p.order_items:
            order_status = item.order.status
            if order_status == "DELIVERED":
                sold += item.quantity
            elif order_status in ["CREATED", "WAITING", "IN_TRANSIT"]:
                waiting += item.quantity
            # Ostale statuse zanemarujemo

        # Uključujemo samo proizvode koji imaju makar jednu prodaju ili čekaju isporuku
        if sold > 0 or waiting > 0:
            stats.append({
                "name": p.name,
                "sold": sold,
                "waiting": waiting
            })

    return jsonify({"statistics": stats}), 200


# ----------------- STATISTIKA KATEGORIJA -----------------
@app.route('/category_statistics', methods=['GET'])
def category_statistics():
    # 1️⃣ Ауторизација власника
    user, error_response, status_code = require_token(required_role="owner")
    if error_response:
        return error_response, status_code

    category_count = {}

    # 2️⃣ Сви достављени производи
    delivered_orders = Order.query.filter_by(status="DELIVERED").all()
    for order in delivered_orders:
        for item in order.items:
            for cat in item.product.categories:
                category_count[cat.name] = category_count.get(cat.name, 0) + item.quantity

    # 3️⃣ Укључи све категорије које постоје у бази (чак и ако немају достављене производе)
    all_categories = Category.query.all()
    for cat in all_categories:
        if cat.name not in category_count:
            category_count[cat.name] = 0

    # 4️⃣ Сортирање: прво опадајуће по количини, затим растуће по имену
    sorted_categories = sorted(
        category_count.items(),
        key=lambda x: (-x[1], x[0])
    )

    # 5️⃣ Враћање само имена категорија
    statistics = [cat for cat, _ in sorted_categories]

    return jsonify({"statistics": statistics}), 200

# ----------------- START -----------------
if __name__ == '__main__':
    init_db()
    app.run(host='0.0.0.0', port=5002)
