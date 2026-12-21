FROM python:3.12-slim
WORKDIR /srv
COPY pyproject.toml README.md ./
COPY dockdash dockdash
RUN pip install --no-cache-dir .
EXPOSE 8080
CMD ["python", "-m", "dockdash", "--host", "0.0.0.0", "--port", "8080"]
