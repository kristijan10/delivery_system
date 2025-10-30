FROM python:3.11-slim

WORKDIR /app

RUN pip install --no-cache-dir flask pymysql requests cryptography flask_sqlalchemy pyjwt

COPY ../ .

EXPOSE 5002

CMD ["python", "-m", "owner.app"]
