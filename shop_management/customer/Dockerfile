# Korak 1: Koristimo Python 3.11
FROM python:3.11-slim

# Korak 2: Radni direktorijum u kontejneru
WORKDIR /app

# Korak 3: Instalacija samo neophodnih paketa
RUN pip install --no-cache-dir flask pymysql pyjwt flask_sqlalchemy cryptography requests

# Korak 4: Kopiranje aplikacije
COPY app.py .

# Korak 5: Expose port
EXPOSE 5003

# Korak 6: Pokretanje Flask aplikacije
CMD ["python", "app.py"]
