FROM apache/airflow:2.10.2-python3.11

ARG INSTALL_GCP_EXTRAS=false
ARG AIRFLOW_CONSTRAINTS_URL="https://raw.githubusercontent.com/apache/airflow/constraints-2.10.2/constraints-3.11.txt"
ARG FNMT_ACCOMP_URL="http://www.cert.fnmt.es/certs/ACCOMP.crt"

USER root
RUN apt-get update && apt-get install -y --no-install-recommends build-essential ca-certificates curl openssl && \
    curl -fsSL "${FNMT_ACCOMP_URL}" -o /tmp/fnmt-accomp.der && \
    openssl x509 -inform DER -in /tmp/fnmt-accomp.der -out /usr/local/share/ca-certificates/fnmt-accomp.crt && \
    update-ca-certificates && \
    rm -f /tmp/fnmt-accomp.der && \
    apt-get clean && rm -rf /var/lib/apt/lists/*

USER airflow
COPY requirements-docker.txt /tmp/requirements-docker.txt
COPY requirements-cloud.txt /tmp/requirements-cloud.txt
RUN pip install --no-cache-dir -r /tmp/requirements-docker.txt && \
    if [ "$INSTALL_GCP_EXTRAS" = "true" ]; then \
      pip install --no-cache-dir --constraint "${AIRFLOW_CONSTRAINTS_URL}" -r /tmp/requirements-cloud.txt ; \
    fi

WORKDIR /opt/airflow
COPY src /opt/airflow/src
COPY airflow/dags /opt/airflow/dags
COPY airflow/include /opt/airflow/include
COPY dashboard /opt/airflow/dashboard
COPY --chmod=755 scripts/docker-entrypoint.sh /opt/airflow/scripts/docker-entrypoint.sh
COPY tests /opt/airflow/tests
COPY pyproject.toml README.md requirements.txt requirements-docker.txt requirements-cloud.txt /opt/airflow/
ENV REQUESTS_CA_BUNDLE=/etc/ssl/certs/ca-certificates.crt
ENV SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt
ENV PYTHONPATH=/opt/airflow/src:/opt/airflow/dags
ENTRYPOINT ["/opt/airflow/scripts/docker-entrypoint.sh"]
