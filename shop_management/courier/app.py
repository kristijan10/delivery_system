from flask import request, jsonify
import jwt

from db import create_app, db, Order, SECRET_KEY

app = create_app()
db.init_app(app)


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
    user, err, code = require_token("courier")
    if err:
        return err, code

    # 2️⃣ Dohvati sve narudžbine koje još nisu preuzete
    orders = Order.query.filter(Order.status == "CREATED").all()

    result = [{
        "id": o.id,
        "email": o.customer_email
    } for o in orders
    ]

    return jsonify({"orders": result}), 200


@app.route('/pick_up_order', methods=['POST'])
def pick_up_order():
    user, err, code = require_token("courier")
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
    if not order or order.status != "CREATED":
        return jsonify({"message": "Invalid order id."}), 400

    order.courier_id = abs(hash(user.get("sub"))) % (10 ** 8)
    order.status = "PENDING"
    db.session.commit()

    return "", 200


# ----------------- START -----------------
if __name__ == "__main__":
    app.run(host='0.0.0.0', port=5004)
