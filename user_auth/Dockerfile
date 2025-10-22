# Koristimo Python 3.11 image
FROM python:3.11-slim

# Set working directory
WORKDIR /app

# Kopiramo sve fajlove u container
COPY . /app

# Instaliramo dependencies
RUN pip install --no-cache-dir flask flask_sqlalchemy flask_migrate pymysql werkzeug pyjwt cryptography

# Expose port 5000
EXPOSE 5001

# Pokretanje aplikacije
CMD ["python", "app.py"]
