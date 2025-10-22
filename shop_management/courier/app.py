import os
from decimal import Decimal
from flask import Flask, request, jsonify
from flask_sqlalchemy import SQLAlchemy
import jwt
from datetime import datetime, timezone

app = Flask(__name__)

# ----------------- BAZA -----------------
DB_USER = os.getenv('MYSQL_USER', 'flaskuser')
DB_PASSWORD = os.getenv('MYSQL_PASSWORD', 'flaskpass')
DB_HOST = os.getenv('MYSQL_HOST', 'localhost')
DB_NAME = os.getenv('MYSQL_DATABASE', 'delivery_db_shop')
SECRET_KEY = os.getenv("SECRET_KEY", "JWT_SECRET_DEV_KEY")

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
    customer_email = db.Column(db.String(255), nullable=False)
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

# ----------------- TOKEN -----------------
def verify_token(token):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=["HS256"])
        return payload
    except jwt.InvalidTokenError:
        return None

def require_token(required_role):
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

    roles = user.get("roles", [])
    if required_role not in roles:
        return None, jsonify({"msg": "Missing Authorization Header"}), 401

    return user, None, None

# ----------------- ENDPOINTI -----------------
@app.route('/orders_to_deliver', methods=['GET'])
def orders_to_deliver():
    # 1️⃣ Autentifikacija kurira
    user, err, code = require_token("courier")
    if err:
        return err, code

    # 2️⃣ Dohvati sve narudžbine koje još nisu preuzete
    orders = Order.query.filter(Order.status == "CREATED").all()

    # 3️⃣ Formatiraj JSON odgovor — koristimo email iz baze
    result = [
        {
            "id": o.id,
            "email": o.customer_email
        }
        for o in orders
    ]

    return jsonify({"orders": result}), 200

@app.route('/pick_up_order', methods=['POST'])
def pick_up_order():
    # 1️⃣ Autentifikacija kurira
    user, err, code = require_token("courier")
    if err:
        return err, code

    # 2️⃣ Parsiranje tela zahteva
    data = request.get_json()
    if not data or 'id' not in data:
        return jsonify({"message": "Missing order id."}), 400

    # 3️⃣ Provera validnosti ID-ja
    try:
        order_id = int(data['id'])
        if order_id <= 0:
            raise ValueError()
    except (ValueError, TypeError):
        return jsonify({"message": "Invalid order id."}), 400

    # 4️⃣ Dohvatanje narudžbine
    order = db.session.get(Order, order_id)
    if not order or order.status != "CREATED":
        return jsonify({"message": "Invalid order id."}), 400

    # 5️⃣ Ažuriranje statusa i dodela kurira
    order.courier_id = abs(hash(user.get("sub"))) % (10**8)
    order.status = "PENDING"
    db.session.commit()

    # 6️⃣ Odgovor bez sadržaja
    return "", 200


# ----------------- START -----------------
if __name__ == "__main__":
    app.run(host='0.0.0.0', port=5004)
