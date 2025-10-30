from werkzeug.security import generate_password_hash

from db import db, app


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
