import os
from flask import Flask
from flask_sqlalchemy import SQLAlchemy
import pymysql

# ----------------- KONFIGURACIJA BAZE -----------------
DB_USER = os.getenv('MYSQL_USER', 'flaskuser')
DB_PASSWORD = os.getenv('MYSQL_PASSWORD', 'flaskpass')
DB_HOST = os.getenv('MYSQL_HOST', 'localhost')
DB_NAME = os.getenv('MYSQL_DATABASE', 'delivery_db_shop')
SECRET_KEY = os.getenv('SECRET_KEY', "JWT_SECRET_DEV_KEY")


def create_app():
    app = Flask(__name__)
    app.config['SQLALCHEMY_DATABASE_URI'] = f"mysql+pymysql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}/{DB_NAME}"
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    return app


# ----------------- DB i MODELI -----------------
db = SQLAlchemy()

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


# ----------------- INICIJALIZACIJA BAZE -----------------
def init_db(app=None):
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

    if app is None:
        app = create_app()
    with app.app_context():
        db.create_all()
