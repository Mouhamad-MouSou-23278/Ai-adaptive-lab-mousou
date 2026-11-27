FROM eclipse-temurin:21-jdk-alpine

RUN mkdir -p /opt/jdbc \
    && wget -q -O /opt/jdbc/postgresql-42.7.5.jar \
       https://repo1.maven.org/maven2/org/postgresql/postgresql/42.7.5/postgresql-42.7.5.jar \
    && chmod 755 /opt/jdbc \
    && chmod 644 /opt/jdbc/postgresql-42.7.5.jar
