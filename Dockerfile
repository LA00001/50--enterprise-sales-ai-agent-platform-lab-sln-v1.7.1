FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app/src
WORKDIR /app
COPY requirements-enterprise.txt ./
ARG INSTALL_ENTERPRISE=0
RUN if [ "$INSTALL_ENTERPRISE" = "1" ]; then pip install --no-cache-dir -r requirements-enterprise.txt; fi
COPY src ./src
COPY services ./services
COPY contracts ./contracts
COPY scripts ./scripts
COPY data ./data
COPY web ./web
COPY start_ui.py ./
EXPOSE 8144 50051
CMD ["python","start_ui.py","--host","0.0.0.0","--port","8144","--no-browser"]
