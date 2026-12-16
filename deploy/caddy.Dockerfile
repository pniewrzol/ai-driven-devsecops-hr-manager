FROM --platform=$BUILDPLATFORM golang:1.27.5-alpine@sha256:8880bf9b77fb0f31eaf36b526f5a11eeaa808318e3d54468af6ec8771f2229fb AS builder
WORKDIR /build
ARG TARGETARCH
RUN --mount=type=cache,target=/go/pkg/mod --mount=type=cache,target=/root/.cache/go-build \
    go mod init hr-caddy && \
    go get github.com/caddyserver/caddy/v2/cmd/caddy@v2.11.9 \
      github.com/smallstep/certificates@v0.30.3-0.20261124043810-6829c37cb533 \
      go.step.sm/crypto@v0.92.1 golang.org/x/net@v0.64.0 && \
    cp "$(go list -m -f '{{.Dir}}' github.com/caddyserver/caddy/v2)/cmd/caddy/main.go" . && \
    CGO_ENABLED=0 GOARCH="$TARGETARCH" go build -trimpath -o /out/caddy .

FROM caddy:2-alpine@sha256:003a97808e781aa9f7e75cc2f43d34d461099031faf5e20faefb9f61126836f0
RUN apk upgrade --no-cache
COPY --from=builder /out/caddy /usr/bin/caddy
RUN setcap cap_net_bind_service=p /usr/bin/caddy
