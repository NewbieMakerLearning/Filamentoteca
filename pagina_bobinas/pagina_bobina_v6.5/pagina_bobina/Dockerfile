FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY *.py ./
COPY templates ./templates
COPY static ./static
ENV PAGINA_CONFIG=/app/config/config_pagina.ini PUERTO=7913 PYTHONUNBUFFERED=1
EXPOSE 7913
CMD ["python", "app.py"]
