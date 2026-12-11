# Cloud copy of the downloader (Render, Fly, any Docker host). Needs PASSWORD set; PORT comes from the host.
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY server.py .
COPY docs/index.html docs/index.html
ENV PYTHONUNBUFFERED=1 PORT=10000
CMD ["python", "server.py"]
