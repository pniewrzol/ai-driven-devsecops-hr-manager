FROM golang:1.26.10-alpine@sha256:87c65a688975c0b1d4585d204874c45ca78354670e3a5f11368c5a492303d696 AS gosu-builder

RUN CGO_ENABLED=0 go install github.com/tianon/gosu@v0.0.0-20250923190938-6456aaa0f3c8

FROM postgres:16-alpine@sha256:1d5b02d3a9941fbd52437db4107f8c52d6297dac553ca1e5c299ebb3756b4857
RUN apk upgrade --no-cache
COPY --from=gosu-builder /go/bin/gosu /usr/local/bin/gosu
RUN gosu nobody true
COPY deploy/postgres-entrypoint.sh /usr/local/bin/hr-postgres-entrypoint
RUN chmod 0755 /usr/local/bin/hr-postgres-entrypoint
ENTRYPOINT ["/usr/local/bin/hr-postgres-entrypoint"]
