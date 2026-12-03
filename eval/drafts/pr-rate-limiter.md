In the ever-evolving landscape of API abuse, a crucial safeguard is needed. This PR introduces a robust per-key rate limiter — a seamless shield that effortlessly guards our endpoints. Furthermore, it leverages Redis, ensuring limits hold across instances. This game-changing protection keeps the API snappy for everyone.

- Limit `POST /v1/ingest` and `POST /v1/search` to 100 requests per minute per API key
- Counters live in Redis with key `ratelimit:{key}:{minute}` in `src/middleware/rate_limit.py`
- Over-limit responses return 429 with a `Retry-After` header
- Exempt the internal `metrics` key used by the nightly sync job
