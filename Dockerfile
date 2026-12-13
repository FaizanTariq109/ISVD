FROM maven:3.9.11-eclipse-temurin-21 AS graph
WORKDIR /build
COPY joern/pom.xml joern/pom.xml
COPY joern/src joern/src
RUN mvn -B --no-transfer-progress -f joern/pom.xml package

FROM eclipse-temurin:21-jre AS java

FROM python:3.12-slim
ENV JAVA_HOME=/opt/java/openjdk \
    PATH=/opt/java/openjdk/bin:$PATH \
    PYTHONPATH=/opt/isvd/src \
    PYTHONUNBUFFERED=1 \
    ISVD_CHECKPOINT=/checkpoints \
    ISVD_HISTORY=/opt/isvd/.runtime/history.sqlite3
COPY --from=java /opt/java/openjdk /opt/java/openjdk
WORKDIR /opt/isvd
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip==26.3.1 setuptools==84.2.1 \
    && pip install --no-cache-dir torch==2.9.1 --index-url https://download.pytorch.org/whl/cpu \
    && pip install --no-cache-dir -r requirements.txt \
    && groupadd --gid 10001 isvd \
    && useradd --uid 10001 --gid 10001 --no-create-home isvd \
    && install -d -o isvd -g isvd -m 0700 /opt/isvd/.runtime
COPY app app
COPY src src
COPY reports/evaluation/metrics.json reports/evaluation/metrics.json
COPY reports/model-research/independent-baseline.json reports/model-research/independent-baseline.json
COPY reports/model-research/independent-candidate.json reports/model-research/independent-candidate.json
COPY --from=graph /build/joern/target/classes joern/target/classes
COPY --from=graph /build/joern/target/dependency joern/target/dependency
USER isvd
EXPOSE 8765
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8765", "--no-access-log"]
