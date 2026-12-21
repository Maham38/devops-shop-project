FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py wsgi.py ./
RUN useradd --create-home appuser
USER appuser
EXPOSE 5000
# One worker + threads: keeps Prometheus metrics consistent (no multiprocess mode needed)
CMD ["gunicorn", "-w", "1", "--threads", "8", "--timeout", "120", "-b", "0.0.0.0:5000", "wsgi:app"]
