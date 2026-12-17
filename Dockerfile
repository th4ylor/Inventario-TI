FROM python:3.11.2-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

COPY requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8790

CMD ["waitress-serve", "--listen=0.0.0.0:8790", "--threads=8", "--max-request-body-size=12582912", "server:aplicacao"]
