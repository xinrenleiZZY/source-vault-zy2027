# Portal V1-B Local Services

## Containers

| Container | Internal endpoint |
|---|---|
| `portal-v1-local-db` | `portal-v1-local-db:5432` |
| `portal-v1-flow` | `http://portal-v1-flow:8000` |
| `portal-v1-file` | `http://portal-v1-file:8000` |

Host PostgreSQL port: `192.168.40.194:6683`.

## Databases

| Database | Login |
|---|---|
| `flow_db` | `flow_svc_rw` |
| `file_db` | `file_svc_rw` |
| `postgres` | `portal_v1_admin` |

Passwords are in the Git-ignored `.env`.

## Tests

```powershell
docker exec portal-v1-flow python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8000/healthz').read().decode())"
docker exec portal-v1-file python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8000/healthz').read().decode())"
docker exec portal-v1-local-db psql -U flow_svc_rw -d flow_db -c "SELECT code,name FROM flow_template ORDER BY code"
docker exec portal-v1-local-db psql -U file_svc_rw -d file_db -c "SELECT * FROM file_quota"
```

The public edge does not route flow/file yet because user authorization is not
integrated into those endpoints. Keep them on the internal Docker network until
the portal UI and auth bridge are implemented.
