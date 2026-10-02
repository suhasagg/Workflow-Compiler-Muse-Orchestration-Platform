FROM python:3.12-slim
WORKDIR /app
RUN useradd -r -u 10001 workflow
COPY pyproject.toml .
RUN pip install --no-cache-dir .
COPY . .
USER workflow
EXPOSE 8090
CMD ["uvicorn","app.main:app","--host","0.0.0.0","--port","8090"]
