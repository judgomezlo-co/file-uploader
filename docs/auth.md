# Authentication

## JWT Login Flow

```
POST /api/v1/auth/login
Content-Type: application/json

{ "email": "user@example.com", "password": "secret" }
```

Response:
```json
{
  "success": true,
  "data": {
    "access_token": "<jwt>",
    "token_type": "bearer",
    "expires_in": 3600
  }
}
```

Use the token in subsequent requests:
```
Authorization: Bearer <jwt>
```

Tokens expire after `expires_in` seconds. When expired, re-authenticate — there is no refresh endpoint.

---

## API Key Flow

API keys are created by an admin via `POST /api/v1/admin/keys`. The `raw_key` is returned **once only** in the creation response — it is never stored in plaintext and cannot be retrieved again.

Use the key in requests:
```
X-API-Key: fup_<key_value>
```

### Scopes

API keys carry a list of scopes. A request that requires a scope not present in the key will receive `403 AUTH_INSUFFICIENT_PERMISSIONS`.

| Scope | Grants access to |
|---|---|
| `uploads:write` | POST /uploads |
| `uploads:read` | GET /uploads |
| `admin:schemas:write` | POST/DELETE /admin/schemas |
| `admin:schemas:read` | GET /admin/schemas |
| `admin:keys:manage` | POST/DELETE /admin/keys |
| `admin:users:manage` | POST/GET /admin/users, /admin/teams |

JWT tokens (human login) bypass scope checks — they have implicit access to everything.

---

## Current User

```
GET /api/v1/auth/me
Authorization: Bearer <jwt>
```

Returns the authenticated user's profile including team memberships.

---

## Revoking a Key

Revoked keys are soft-deleted (`deleted_at` is set). They stop working immediately.

```
DELETE /api/v1/admin/keys/{key_id}
```
