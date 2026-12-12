FROM python:3.11-slim
WORKDIR /work
COPY src ./src
ENV PYTHONPATH=/work/src PYTHONDONTWRITEBYTECODE=1 RANKGATE_DB=/var/lib/rankgate/ledger.db
EXPOSE 8080
CMD ["python3", "-m", "rankgate", "serve", "--host", "0.0.0.0"]
