# Korak 1: Koristimo Python 3.11
FROM python:3.11-slim

# Korak 2: Radni direktorijum u kontejneru
WORKDIR /app

# Korak 3: Kopiranje requirements fajla i instalacija
RUN pip install --no-cache-dir flask pymysql requests cryptography flask_sqlalchemy pyjwt

# Korak 4: Kopiranje aplikacije
COPY app.py .

# Korak 5: Expose port
EXPOSE 5002

# Korak 6: Pokretanje Flask aplikacije
CMD ["sh", "-c", "flask db upgrade && python app.py"]
