FROM python:3.11-slim

WORKDIR /app

RUN pip install --no-cache-dir flask pymysql pyjwt flask_sqlalchemy cryptography requests

COPY ../ .

EXPOSE 5003

CMD ["python", "-m", "customer.app"]