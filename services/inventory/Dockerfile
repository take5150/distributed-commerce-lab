FROM python:3.12.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app:/app/generated DJANGO_SETTINGS_MODULE=config.settings
WORKDIR /app
COPY shared/requirements.lock shared/requirements.lock
RUN pip install --no-cache-dir -r shared/requirements.lock && pip check && python -c "import django,strawberry,boto3,grpc"
COPY services/inventory/requirements.txt requirements.txt
RUN pip install --no-index -r requirements.txt
COPY shared shared
COPY contracts contracts
RUN mkdir generated && if [ -f contracts/proto/inventory.proto ]; then python -m grpc_tools.protoc -Icontracts/proto --python_out=generated --grpc_python_out=generated contracts/proto/inventory.proto; fi
COPY pyproject.toml .
ENV SERVICE=inventory
COPY services/inventory .
CMD ["sh","shared/start.sh"]
