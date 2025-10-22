import json
import os
from decimal import ROUND_HALF_UP, Decimal
import jwt
import pymysql
from flask import Flask, request, jsonify
from flask_sqlalchemy import SQLAlchemy
import requests
from datetime import datetime, timezone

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
    """Kreira bazu ako ne postoji i tabele"""
    # Kreiranje baze preko pymysql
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
@app.route('/search', methods=['GET'])
def search_products():
    # Autentikacija
    user, error_response, status_code = require_token(required_role="customer")
    if error_response:
        return error_response, status_code

    # Parametri za pretragu
    name_q = request.args.get("name", "", type=str).strip()
    cat_q  = request.args.get("category", "", type=str).strip()

    name_like = f"%{name_q}%"
    cat_like  = f"%{cat_q}%"

    # Query za kategorije, redosled po nazivu kategorije u proizvodima
    categories_q = (
        db.session.query(Category.name)
        .join(product_category, product_category.c.category_id == Category.id)
        .join(Product, Product.id == product_category.c.product_id)
        .filter(Category.name.ilike(cat_like))
        .filter(Product.name.ilike(name_like))
        .distinct()
        .order_by(Category.name.asc())
    )
    categories = [n for (n,) in categories_q.all()]

    # Query za proizvode
    products_q = (
        db.session.query(Product)
        .join(product_category, product_category.c.product_id == Product.id)
        .join(Category, Category.id == product_category.c.category_id)
        .filter(Product.name.ilike(name_like))
        .filter(Category.name.ilike(cat_like))
        .distinct()
        .order_by(Product.id.asc())
    )
    products = products_q.all()

    out_products = []
    for p in products:
        cat_names = [c.name for c in p.categories]
        cat_names.sort()  # sortiraj kategorije proizvoda
        out_products.append({
            "categories": cat_names,
            "id": p.id,
            "name": p.name,
            "price": float(p.price) if p.price is not None else 0.0
        })

    return jsonify({
        "categories": categories,
        "products": out_products
    }), 200


@app.route('/order', methods=['POST'])
def create_order():
    user, error_response, status_code = require_token(required_role="customer")
    if error_response:
        return error_response, status_code

    customer_id = abs(hash(user.get("sub"))) % (10**8)
    data = request.get_json()
    if not data or 'requests' not in data:
        return jsonify({"message": "Field requests is missing."}), 400

    order_requests = data['requests']
    if not isinstance(order_requests, list):
        return jsonify({"message": "Field requests must be a list."}), 400

    products_to_add = []
    total_price = 0.0

    for i, req in enumerate(order_requests):
        if 'id' not in req:
            return jsonify({"message": f"Product id is missing for request number {i}."}), 400
        if 'quantity' not in req:
            return jsonify({"message": f"Product quantity is missing for request number {i}."}), 400

        try:
            product_id = int(req['id'])
        except Exception:
            return jsonify({"message": f"Invalid product id for request number {i}."}), 400
        if product_id <= 0:
            return jsonify({"message": f"Invalid product id for request number {i}."}), 400

        try:
            quantity = int(req['quantity'])
        except Exception:
            return jsonify({"message": f"Invalid product quantity for request number {i}."}), 400
        if quantity <= 0:
            return jsonify({"message": f"Invalid product quantity for request number {i}."}), 400

        product = db.session.get(Product, product_id)
        if not product:
            return jsonify({"message": f"Invalid product for request number {i}."}), 400

        products_to_add.append((product, quantity))
        total_price += float(product.price) * quantity

    order = Order(
        customer_id=customer_id,
        status="CREATED",
        timestamp=datetime.utcnow(),
        total_price=round(total_price, 2)
    )
    db.session.add(order)

    for product, quantity in products_to_add:
        order_item = OrderItem(order=order, product=product, quantity=quantity)
        db.session.add(order_item)

    db.session.commit()

    return jsonify({"id": order.id}), 200


@app.route('/status', methods=['GET'])
def order_status():
    user, error_response, status_code = require_token(required_role="customer")
    if error_response:
        return error_response, status_code

    customer_id = abs(hash(user.get("sub"))) % (10**8)

    # Dohvati sve narudžbine za korisnika, sortirano po vremenu kreiranja
    orders = Order.query.filter_by(customer_id=customer_id).order_by(Order.timestamp.asc()).all()

    orders_result = []

    for o in orders:
        products_list = []
        total_price = Decimal("0.00")

        for item in o.items:
            product = item.product
            qty = int(item.quantity)
            price = Decimal(product.price or 0)

            categories_list = sorted([c.name for c in product.categories])

            products_list.append({
                # "id": int(product.id),
                "name": product.name,
                "price": float(price),
                "quantity": qty,
                "categories": categories_list
            })

            total_price += price * qty

        status_str = o.status

        timestamp_iso = o.timestamp.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        orders_result.append({
            "products": products_list,
            "price": float(total_price.quantize(Decimal("0.01"))),
            "status": status_str,
            "timestamp": timestamp_iso
        })

    return jsonify({"orders": orders_result}), 200

@app.route('/delivered', methods=['POST'])
def mark_delivered():
    # 1️⃣ Ауторизација курира
    user, error_response, status_code = require_token(required_role="courier")
    if error_response:
        return error_response, status_code

    # 2️⃣ Провера тела захтева
    data = request.get_json()
    if not data or 'id' not in data:
        return jsonify({"message": "Missing order id."}), 400

    # 3️⃣ Валидација order_id
    try:
        order_id = int(data['id'])
        if order_id <= 0:
            raise ValueError()
    except (ValueError, TypeError):
        return jsonify({"message": "Invalid order id."}), 400

    # 4️⃣ Провера постојања наруџбине и статуса
    order = Order.query.get(order_id)
    if not order or order.status != "IN_TRANSIT":
        return jsonify({"message": "Invalid order id."}), 400

    # 5️⃣ Обележавање као достављено
    order.status = "DELIVERED"
    db.session.commit()

    return "", 200


def debug_test18():
    # Simulacija korisnika iz test18
    user = {
        "sub": "jane@gmail.com",
        "roles": ["customer"]
    }
    customer_id = abs(hash(user.get("sub"))) % (10**8)

    # Podaci narudžbine iz test18
    test_requests = [
        {"id": 1, "quantity": 2},  # Product0
        {"id": 2, "quantity": 3},  # Product1
    ]

    print(f"[DEBUG] Customer ID: {customer_id}")
    products_to_add = []
    total_price = Decimal("0.00")

    for i, req in enumerate(test_requests):
        print(f"[DEBUG] Processing request {i}: {req}")

        product = db.session.get(Product, int(req["id"]))
        if not product:
            print(f"[DEBUG] Product with id {req['id']} not found!")
            return jsonify({"error": f"Invalid product id {req['id']}"}), 400

        quantity = int(req["quantity"])
        price = Decimal(product.price)
        products_to_add.append((product, quantity))
        total_price += price * quantity

        print(f"[DEBUG] Added product: {product.name}, quantity: {quantity}, unit price: {price}")

    # Kreiranje narudžbine
    order = Order(
        customer_id=customer_id,
        status="CREATED",
        timestamp=datetime.utcnow(),
        total_price=float(total_price.quantize(Decimal("0.01")))
    )
    db.session.add(order)
    db.session.commit()  # da bismo dobili ID narudžbine

    # Dodavanje stavki
    for product, quantity in products_to_add:
        order_item = OrderItem(order=order, product=product, quantity=quantity)
        db.session.add(order_item)
        print(f"[DEBUG] OrderItem added: product={product.name}, quantity={quantity}")

    db.session.commit()

    # Priprema odgovora kao u /status
    orders_result = []
    products_list = []
    for product, quantity in products_to_add:
        categories_list = sorted([c.name for c in product.categories])
        products_list.append({
            # "id": int(product.id),
            "name": product.name,
            "price": float(product.price),
            "quantity": quantity,
            "categories": categories_list
        })

    orders_result.append({
        "products": products_list,
        "price": float(total_price.quantize(Decimal("0.01"))),
        "status": "CREATED",
        "timestamp": order.timestamp.strftime("%Y-%m-%d %H:%M:%S")
    })

    print(f"[DEBUG] Final order JSON: {orders_result}")

    return jsonify({"orders": orders_result}), 200

def init_products():
    existing = db.session.query(Product).count()
    if existing > 0:
        return  # već inicijalizovano

    products = [
        Product(id=1, name="Product0", price=27.34),
        Product(id=2, name="Product1", price=41.44),
    ]
    db.session.add_all(products)
    db.session.commit()

    # Dodaj kategorije
    cat0 = Category.query.filter_by(name="Category0").first()
    if not cat0:
        cat0 = Category(name="Category0")
        db.session.add(cat0)
        db.session.commit()

    # Poveži proizvode sa kategorijama
    products[0].categories.append(cat0)
    products[1].categories.append(cat0)
    db.session.commit()

# ----------------- START -----------------
if __name__ == '__main__':
    init_db()
    # with app.app_context():
    #     db.create_all()
    #     init_products()
    #     debug_test18()
    app.run(host='0.0.0.0', port=5003)