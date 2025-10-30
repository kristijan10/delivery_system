from decimal import Decimal
import jwt
from flask import request, jsonify
from datetime import datetime, timezone

from db import create_app, db, SECRET_KEY, Product, Category, product_category, Order, OrderItem, init_db

app = create_app()
db.init_app(app)

# ----------------- POMOĆNE FUNKCIJE -----------------
def verify_token(token):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=["HS256"])
        print(payload)
        return payload
    except jwt.ExpiredSignatureError:
        return None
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

    if required_role:
        roles = user.get("roles", [])
        if not roles and "role" in user:
            roles = [user["role"]]
        if required_role not in roles:
            return None, jsonify({"msg": "Missing Authorization Header"}), 401

    return user, None, None

# ----------------- ENDPOINTI -----------------
@app.route('/search', methods=['GET'])
def search_products():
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

    # Uzimamo email korisnika iz tokena
    customer_email = user.get("email")
    if not customer_email:
        return jsonify({"message": "Invalid token: missing email"}), 400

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
        customer_email=customer_email,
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

    customer_email = user.get("email")

    # Dohvati sve narudžbine za korisnika, sortirano po vremenu kreiranja
    orders = Order.query.filter_by(customer_email=customer_email).order_by(Order.timestamp.asc()).all()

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
def delivered():
    user, err, code = require_token("customer")
    if err:
        return err, code

    data = request.get_json()
    if not data or 'id' not in data:
        return jsonify({"message": "Missing order id."}), 400

    try:
        order_id = int(data['id'])
        if order_id <= 0:
            raise ValueError()
    except (ValueError, TypeError):
        return jsonify({"message": "Invalid order id."}), 400

    order = db.session.get(Order, order_id)
    if not order:
        return jsonify({"message": "Invalid order id."}), 400

    if order.status == "CREATED":
        return jsonify({"message": "Delivery not complete."}), 400

    if order.status == "PENDING":
        order.status = "COMPLETE"
        db.session.commit()
        return "", 200

    if order.status == "COMPLETE":
        return jsonify({"message": "Invalid order id."}), 400

    return jsonify({"message": "Invalid order id."}), 400

# ----------------- START -----------------
if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5003)