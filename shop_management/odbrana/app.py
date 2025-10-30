import os
from decimal import Decimal
from tokenize import Number

from flask import Flask, request, jsonify
from flask_sqlalchemy import SQLAlchemy
import jwt
from datetime import datetime, timezone

from sqlalchemy import select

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
    customer_email = db.Column(db.String(255), nullable=False)
    courier_id = db.Column(db.Integer, nullable=True)
    timestamp = db.Column(db.DateTime, nullable=False, default=db.func.now())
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
@app.route('/odbrana', methods=['GET'])
def orders_to_deliver():
    svi_orders = db.session.query(Order).all()
    data = [{'id': o.id,
             "customer_id": o.customer_email,
             'items': [{"product_id": oi.product_id,
                        'name': oi.product.name,
                        'price': oi.product.price,
                        "quantity": oi.quantity,
                        'categories': [c.name for c in oi.product.categories]
                        } for oi in o.items],
             'total_price': o.total_price
             } for o in svi_orders],
    return jsonify(data), 200


@app.route('/odbrana2', methods=["GET"])
def odb():
    svi_proizv = db.session.query(Product).all()
    data = [{
        'id': p.id,
        "name": p.name,
        'price': p.price,
        'categories': [c.name for c in p.categories],
        'order_items': [{
            "product_id": oi.product_id,
            "order_id": oi.order_id,
            'quantity': oi.quantity
        } for oi in p.order_items]
    } for p in svi_proizv]
    return jsonify(data), 200


@app.route('/odbrana3/<string:cat_name>', methods=["GET"])
def odb3(cat_name):
    svi_proizv = db.session.query(Product).join(Product.categories).filter(Category.name == cat_name).all()

    data = [{
        'id': p.id,
        "name": p.name,
        'price': p.price,
        'categories': [c.name for c in p.categories],
        'order_items': [{
            "product_id": oi.product_id,
            "order_id": oi.order_id,
            'quantity': oi.quantity
        } for oi in p.order_items]
    } for p in svi_proizv]
    return jsonify(data), 200


@app.route('/odbrana4/<int:lim>', methods=["GET"])
def odb4(lim):
    svi_proizv = db.session.query(Product).limit(lim).all()

    data = [{
        'id': p.id,
        "name": p.name,
        'price': p.price,
        'categories': [c.name for c in p.categories],
        'order_items': [{
            "product_id": oi.product_id,
            "order_id": oi.order_id,
            'quantity': oi.quantity
        } for oi in p.order_items]
    } for p in svi_proizv]
    return jsonify(data), 200


@app.route('/odbrana5', methods=["GET"])
# user_id, item_name, quantity
def odb5():
    svi_proizv = (db.session.query(OrderItem).all())

    data = [{
        'user_id': p.order.customer_email,
        'item_name': p.product.name,
        'quantity': p.quantity
    } for p in svi_proizv]

    return jsonify(data), 200


# ----------------- START -----------------
if __name__ == "__main__":
    app.run(host='0.0.0.0', port=5005, debug=True)
