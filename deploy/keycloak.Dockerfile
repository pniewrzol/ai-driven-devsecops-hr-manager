FROM quay.io/keycloak/keycloak:26.8.2@sha256:7e66a96e4739239070aeaf72e4c5decf0f7f682cfc725b9f7ea2b336eaba38b3 AS distribution

FROM cgr.dev/chainguard/wolfi-base@sha256:1f6b749929164c3d9e7cad0289254f39b2ba51e1dddaeb0fa57532ea03f2db31
RUN apk upgrade --no-cache && apk add --no-cache openjdk-21-jre bash coreutils ca-certificates-bundle curl su-exec \
    'openssl-4.0-libcrypto>=4.0.4-r0' 'openssl-4.0-libssl>=4.0.4-r0' && \
    adduser -D -u 1000 -G root -h /opt/keycloak keycloak
COPY --from=distribution --chown=1000:0 /opt/keycloak /opt/keycloak
# Fail on a distribution layout change. Quarkus references this filename.
RUN test -f /opt/keycloak/lib/lib/main/com.google.guava.guava-33.6.0-jre.jar
# Fetch the exact pinned artifact from either official Maven Central endpoint.
# A transport failure may fall back; a checksum mismatch must fail closed.
RUN set -eu; \
    jar=/opt/keycloak/lib/lib/main/com.google.guava.guava-33.6.0-jre.jar; \
    artifact=com/google/guava/guava/33.7.2-jre/guava-33.7.2-jre.jar; \
    tmp=$(mktemp); trap 'rm -f "$tmp"' EXIT; \
    if ! curl --fail --location --silent --show-error --retry 2 --retry-all-errors \
      --proto '=https' --proto-redir '=https' --connect-timeout 15 --max-time 120 \
      "https://repo.maven.apache.org/maven2/$artifact" --output "$tmp"; then \
      rm -f "$tmp"; \
      curl --fail --location --silent --show-error --retry 3 --retry-all-errors \
        --proto '=https' --proto-redir '=https' --connect-timeout 15 --max-time 120 \
        "https://repo1.maven.org/maven2/$artifact" --output "$tmp"; \
    fi; \
    echo "b530942257fb935f8b2cfaa5f8eb5bd59c555fd8e8d01b8ce98912e077ea606c  $tmp" | sha256sum --check --status; \
    install -m 0644 "$tmp" "$jar"
ENV PATH=/usr/lib/jvm/java-21-openjdk/bin:$PATH \
    LANG=C.UTF-8 \
    KC_RUN_IN_CONTAINER=true
EXPOSE 8080 8443 9000
WORKDIR /opt/keycloak
USER 1000:0
ENTRYPOINT ["/opt/keycloak/bin/kc.sh"]
