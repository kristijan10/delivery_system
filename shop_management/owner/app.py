import jwt
from flask import request, jsonify

from db import create_app, db, Product, Category, Order, init_db, SECRET_KEY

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
                db.session.add(category_obj)
            product.categories.append(category_obj)

        products_to_add.append(product)

    for p in products_to_add:
        db.session.add(p)
    db.session.commit()

    return jsonify({"message": "Products updated successfully."}), 200


# ----------------- STATISTIKA PROIZVODA -----------------
@app.route('/product_statistics', methods=['GET'])
def product_statistics():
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
            if order_status == "COMPLETE":
                sold += item.quantity
            elif order_status in ["CREATED", "PENDING"]:
                waiting += item.quantity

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
    user, error_response, status_code = require_token(required_role="owner")
    if error_response:
        return error_response, status_code

    category_count = {}

    complete_orders = Order.query.filter_by(status="COMPLETE").all()
    for order in complete_orders:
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
    init_db(app)
    app.run(host='0.0.0.0', port=5002)
