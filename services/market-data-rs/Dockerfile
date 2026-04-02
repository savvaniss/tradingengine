FROM rust:1.77-alpine AS builder
RUN apk add --no-cache build-base musl-dev
WORKDIR /app
COPY Cargo.toml Cargo.toml
COPY services/market-data-rs/Cargo.toml services/market-data-rs/Cargo.toml
COPY services/execution-rs/Cargo.toml services/execution-rs/Cargo.toml
RUN mkdir -p services/market-data-rs/src services/execution-rs/src
RUN echo "fn main() {}" > services/market-data-rs/src/main.rs
RUN echo "fn main() {}" > services/execution-rs/src/main.rs
RUN cargo build -p market-data-rs --release

COPY services/market-data-rs/src services/market-data-rs/src
RUN cargo build -p market-data-rs --release

FROM alpine:3.19
WORKDIR /app
COPY --from=builder /app/target/release/market-data-rs /app/market-data-rs
ENTRYPOINT ["/app/market-data-rs"]
