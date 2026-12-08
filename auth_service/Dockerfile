FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /srv
COPY requirements.txt /srv/requirements.txt
RUN pip install --no-cache-dir -r /srv/requirements.txt
COPY auth_service /srv/auth_service

RUN useradd --uid 1000 --create-home appuser
USER 1000:1000

EXPOSE 8081
CMD ["uvicorn", "auth_service.main:app", "--host", "0.0.0.0", "--port", "8081"]
