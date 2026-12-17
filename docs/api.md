# REST API v1

Base URL for native development is `http://127.0.0.1:5000/api/v1`. Requests accept JSON. Each response has `success`, `data`, `error` and `request_id`. Authentication uses the same session cookie as the web application. Sign in through the web UI for private operations.

Get a CSRF token from `GET /session` and use the same cookie jar and `X-CSRFToken` header with every POST or DELETE. After a login or logout, fetch a new token. Production requires the HTTPS origin and same-origin referrer for unsafe methods. The API has no cross-origin credential access.

| Method and path | Access | Input or output |
| --- | --- | --- |
| GET `/session` | Public | CSRF token and authentication state |
| POST `/scans/auto` or `/scans/message` | Public | `text` up to 6,000 characters |
| POST `/scans/job` | Public | Required `description`; optional `title`, `company`, `salary`, `location`, `recruitment_email`, `website`, `fee`, `interview`, `requirements` |
| POST `/scans/email` | Public | Required `body`; optional `sender`, `subject`, `reply_to`, `headers`, `links` |
| POST `/scans/upi` | Public | `text` up to 6,000 characters |
| POST `/scans/url` | Public | `url` up to 2,048 characters |
| GET `/scans` | Signed in | Owned scans. Filters `q`, `category`, `risk`, `from`, `to`; `page` and `per_page` up to 50 |
| GET or DELETE `/scans/{id}` | Owner | Redacted details or deletion confirmation |
| GET `/dashboard` | Signed in | Totals, categories, warning counts, monthly trend and recent results |
| POST `/reports` | Signed in | `category`, `description`, `consent: true`; optional `sender`, `loss` in INR as decimal string, `incident_date`, `region` |
| POST `/feedback` | Owner | `scan_id`, `feedback_type`, optional `comments` |
| GET `/models` | Public | Loaded model versions, training evaluation and thresholds |
| GET `/health` | Public | Database readiness. `/health` at the app root is process liveness |

Scan requests optionally accept `"save": true` for authenticated sessions. Omit it to run without persistence. A successful guest scan returns 200, a saved scan returns 201. Reports enter moderation with status `pending`. Feedback types are `correct`, `incorrect`, `false positive` and `false negative`. Date filters use `YYYY-MM-DD` with IST boundaries.

## Guest example

```sh
BASE=http://127.0.0.1:5000/api/v1
JAR="$(mktemp)"
CSRF="$(curl -fsS -c "$JAR" "$BASE/session" | python -c 'import json,sys; print(json.load(sys.stdin)["data"]["csrf_token"])')"
curl -fsS -b "$JAR" -H "X-CSRFToken: $CSRF" -H 'Content-Type: application/json' \
  -d '{"text":"This collect request must be approved to receive a refund."}' \
  "$BASE/scans/upi"
rm "$JAR"
```

The response includes `scanner`, `routed_scanner`, redacted `preview`, `risk_score`, `risk_level`, category and points per indicator. When configured, the response also includes model version, calibrated estimate for its label, assessment threshold, and contributions. Errors use the same envelope. For example, a guest requesting history receives HTTP 401 with `{"success":false,"data":null,"error":"Sign in to access this resource.","request_id":"<generated-id>"}`. Other statuses include 400 for validation/CSRF, 403 for role restrictions, 404 for unavailable resources, 413 for large bodies and 429 for limits.
