FROM quay.io/keycloak/keycloak:26.8.2@sha256:7e66a96e4739239070aeaf72e4c5decf0f7f682cfc725b9f7ea2b336eaba38b3 AS distribution

FROM cgr.dev/chainguard/wolfi-base@sha256:1f6b749929164c3d9e7cad0289254f39b2ba51e1dddaeb0fa57532ea03f2db31
RUN apk upgrade --no-cache && apk add --no-cache openjdk-21-jre bash coreutils ca-certificates-bundle && \
    adduser -D -u 1000 -G root -h /opt/keycloak keycloak
COPY --from=distribution --chown=1000:0 /opt/keycloak /opt/keycloak
# Fail on a distribution layout change. Quarkus references this filename.
RUN test -f /opt/keycloak/lib/lib/main/com.google.guava.guava-33.6.0-jre.jar
ADD --checksum=sha256:f95609e63b9b3b8daf7853f304b33eb5b04e1944d717f3684c62101210589013 --chmod=0644 https://repo.maven.apache.org/maven2/com/google/guava/guava/33.7.2-jre/guava-33.7.2-jre.jar /opt/keycloak/lib/lib/main/com.google.guava.guava-33.6.0-jre.jar
ENV PATH=/usr/lib/jvm/java-21-openjdk/bin:$PATH \
    LANG=C.UTF-8 \
    KC_RUN_IN_CONTAINER=true
EXPOSE 8080 8443 9000
WORKDIR /opt/keycloak
USER 1000:0
ENTRYPOINT ["/opt/keycloak/bin/kc.sh"]
