# Koristimo Python 3.11
FROM python:3.11-slim

WORKDIR /app

# Kopiraj fajlove
COPY app.py .

# Instaliraj zavisnosti
RUN pip install --no-cache-dir flask pymysql pyjwt flask_sqlalchemy cryptography requests

# Port koji Flask koristi
EXPOSE 5005

# Start aplikacije
CMD ["python", "app.py"]
