FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
COPY migrations ./migrations
COPY alembic.ini ./
RUN pip install --no-cache-dir .
EXPOSE 8501
CMD ["sh", "-c", "alembic upgrade head && streamlit run src/insider_radar/ui.py --server.address=0.0.0.0 --server.port=8501"]
