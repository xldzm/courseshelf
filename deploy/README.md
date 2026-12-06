# Docker Compose deployment

## Requirements

- Linux host with Docker Engine and the Docker Compose v2 plugin
- A DNS name that points to the host, with inbound TCP ports 80 and 443 available

## Configure and start

From the repository root, create `.env` from the production example and replace every placeholder with unique production values:

```sh
cp deploy/.env.production.example .env
```

Set `SECRET_KEY` to a random value of at least 50 characters. Set distinct strong values for `POSTGRES_ADMIN_PASSWORD` and `POSTGRES_PASSWORD`. Set `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, and `DOMAIN` to the deployment hostname. Keep `.env` private and out of version control.

Validate and build the services, then initialize PostgreSQL and the application:

```sh
docker compose config --quiet
docker compose build
docker compose up -d db
docker compose run --rm web python manage.py migrate
docker compose run --rm web python manage.py createsuperuser
docker compose up -d web worker gateway
docker compose exec web python manage.py check --deploy
docker compose exec web python manage.py reconcile_storage
```

The Caddy gateway serves the frontend and proxies `/api/`, `/admin/`, and `/static/` to Django. Caddy obtains HTTPS certificates for `DOMAIN` when DNS and inbound ports are correctly configured. PostgreSQL data and uploaded files use the `postgres_data` and `private_files` Docker volumes.

View service logs with `docker compose logs -f web worker gateway`. Do not load development demo data into a production database.
