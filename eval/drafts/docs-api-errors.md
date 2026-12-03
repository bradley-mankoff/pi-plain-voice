Delve into our error format and you'll find a crucial, consistent tapestry. Every error leverages the same robust envelope, making client handling seamless across endpoints. Moreover, codes are stable — clients can switch on them with confidence.

- Error bodies carry exactly 3 fields: `code`, `message`, `request_id`
- `code` values look like `billing_card_declined`, never free text
- `GET /v1/invoices/INV-2041` with an expired token returns `auth_token_expired` and HTTP 401
- `request_id` matches the `x-request-id` response header
