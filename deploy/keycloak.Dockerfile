FROM quay.io/keycloak/keycloak:26.8.2@sha256:7e66a96e4739239070aeaf72e4c5decf0f7f682cfc725b9f7ea2b336eaba38b3 AS distribution

FROM cgr.dev/chainguard/wolfi-base@sha256:1f6b749929164c3d9e7cad0289254f39b2ba51e1dddaeb0fa57532ea03f2db31
RUN apk upgrade --no-cache && apk add --no-cache openjdk-21-jre bash coreutils ca-certificates-bundle curl su-exec \
    'openssl-4.0-libcrypto>=4.0.4-r0' 'openssl-4.0-libssl>=4.0.4-r0' \
    'glibc-2.44>=2.44-r34' 'glibc-2.44-locale-posix>=2.44-r34' \
    'ld-linux-2.44>=2.44-r34' 'libcrypt1-2.44>=2.44-r34' && \
    adduser -D -u 1000 -G root -h /opt/keycloak keycloak
COPY --from=distribution --chown=1000:0 /opt/keycloak /opt/keycloak
# Fail on a distribution layout change. Quarkus references this filename.
RUN test -f /opt/keycloak/lib/lib/main/com.google.guava.guava-33.6.0-jre.jar
# Fetch the pinned artifact using HTTPS-only Maven Central endpoints and
# the Google-hosted Central mirror. Transport failures may fall back;
# a checksum mismatch always fails closed, regardless of the endpoint.
RUN set -eu; \
    jar=/opt/keycloak/lib/lib/main/com.google.guava.guava-33.6.0-jre.jar; \
    artifact=com/google/guava/guava/33.7.2-jre/guava-33.7.2-jre.jar; \
    tmp=$(mktemp); trap 'rm -f "$tmp"' EXIT; \
    fetched=0; \
    for endpoint in https://repo.maven.apache.org/maven2 \
                    https://repo1.maven.org/maven2 \
                    https://maven-central.storage-download.googleapis.com/maven2; do \
      if curl --fail --location --silent --show-error --retry 2 --retry-all-errors \
        --proto '=https' --proto-redir '=https' --connect-timeout 15 --max-time 120 \
        "$endpoint/$artifact" --output "$tmp"; then \
        echo "b530942257fb935f8b2cfaa5f8eb5bd59c555fd8e8d01b8ce98912e077ea606c  $tmp" | sha256sum --check --status; \
        fetched=1; break; \
      fi; \
      rm -f "$tmp"; \
    done; \
    test "$fetched" = 1; \
    install -m 0644 "$tmp" "$jar"
ENV PATH=/usr/lib/jvm/java-21-openjdk/bin:$PATH \
    LANG=C.UTF-8 \
    KC_RUN_IN_CONTAINER=true
EXPOSE 8080 8443 9000
WORKDIR /opt/keycloak
USER 1000:0
ENTRYPOINT ["/opt/keycloak/bin/kc.sh"]
