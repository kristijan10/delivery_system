FROM python:3.11-slim

WORKDIR /app

COPY ../ .

RUN pip install --no-cache-dir flask pymysql pyjwt flask_sqlalchemy cryptography requests

EXPOSE 5004

CMD ["python", "-m", "courier.app"]
