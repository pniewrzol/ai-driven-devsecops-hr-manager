FROM golang:1.26.12-alpine@sha256:a413fa9a8bae6e26af1a4dd481cb0bad8ed842fc9570aeaf0fc92db5b760b68d AS gosu-builder

RUN CGO_ENABLED=0 go install github.com/tianon/gosu@v0.0.0-20250923190938-6456aaa0f3c8

FROM postgres:16-alpine@sha256:1d5b02d3a9941fbd52437db4107f8c52d6297dac553ca1e5c299ebb3756b4857
RUN apk upgrade --no-cache
COPY --from=gosu-builder /go/bin/gosu /usr/local/bin/gosu
RUN gosu nobody true
