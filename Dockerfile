# 1. Base image: official lightweight Python runtime (Django 6.x needs Python 3.12+)
FROM python:3.12-slim

# Do not write .pyc files and print logs straight to the terminal
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# 2. Working directory inside the container
WORKDIR /app

# 3. Dependencies: copy the manifest first so this layer is cached between builds
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 4. Application code and startup command
COPY . .
EXPOSE 8000
CMD ["sh", "-c", "python manage.py migrate --noinput && python manage.py runserver 0.0.0.0:8000"]
