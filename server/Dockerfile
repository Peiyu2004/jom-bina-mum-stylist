FROM python:3.11-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py image_helper.py ./

ENV PORT=5000
ENV WARDROBE_DATA_DIR=/app/data
ENV WARDROBE_UPLOAD_DIR=/app/uploads
EXPOSE 5000

CMD ["sh", "-c", "gunicorn --bind 0.0.0.0:${PORT:-5000} --timeout 600 --graceful-timeout 30 --workers 1 app:app"]
