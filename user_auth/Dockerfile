FROM python:3.11-slim

WORKDIR /app

COPY . /app

RUN pip install --no-cache-dir flask flask_sqlalchemy pymysql werkzeug pyjwt cryptography

EXPOSE 5001

CMD ["python", "app.py"]
