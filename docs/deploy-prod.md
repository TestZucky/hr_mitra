# Deploying production

The whole of production, from an empty Google Cloud project to a live site at
**https://hrmitra.online**, and how to deploy, back up and restore it after.
One VM, sized for a solo start (`.claude/docs/production-readiness.md`).

| | |
| --- | --- |
| Google Cloud project | `hrmitra` (number 843156522488) |
| Region | Mumbai, `asia-south1` (zone `asia-south1-a`) |
| VM | `hr-mitra-prod`, e2-small, Debian 12, 20 GB disk, 2 GB swap |
| Service account | `hr-mitra-vm@hrmitra.iam.gserviceaccount.com`, keyless |
| Buckets | `hrmitra-prod-files` (CVs, recordings), `hrmitra-prod-backups` (database dumps, kept 14 days) |
| Domain | `hrmitra.online`, `www` redirects to it |
| App on the VM | `/opt/hr-mitra`, settings in `/opt/hr-mitra/.env.prod` |

```mermaid
flowchart LR
    B["Browser"] -->|"https 443"| C["caddy<br/>certificate, http to https"]
    C --> W["web (nginx)<br/>the app, security headers"]
    W -->|"/api"| A["api"]
    A --> D[("db<br/>PostgreSQL")]
    A --> R[("redis<br/>queue")]
    K["worker"] --> D
    K --> R
    S["scheduler"] --> R
    A -->|"CVs, recordings"| G[("GCS bucket")]
    K --> G
    A -->|"signs download links"| I["IAM Credentials API"]
    A --> O["OpenAI, Resend, Sentry"]
    K --> O
```

Every container is in `compose.prod.yaml`. Only Caddy is reachable from the
internet; the database and Redis are on the VM's private Docker network.

## What you need before starting

- The Google Cloud project `hrmitra` with billing on.
- The domain `hrmitra.online`, and access to its DNS records.
- The prod OpenAI key, with a hard monthly limit on its project.
- The Resend API key (the sending domain `send.hrmitra.online` is already
  verified).
- The two Sentry DSNs: `hr-mitra-api` and `hr-mitra-web`.

## 1. Spend caps (5 minutes, console)

Before anything that costs money:

- **Google Cloud**: Billing, Budgets & alerts, Create budget: project
  `hrmitra`, amount **$30** a month, alerts at 50%, 90% and 100%, emailed to
  you.
- **OpenAI**: the prod project, Limits: a monthly budget of **$20** with the
  hard limit on and an email at 50%.

## 2. Google Cloud resources (Cloud Shell, 10 minutes)

Open **Cloud Shell** (the `>_` button at the top of console.cloud.google.com)
and paste these blocks in order.

```bash
gcloud config set project hrmitra
gcloud services enable compute.googleapis.com storage.googleapis.com \
    iamcredentials.googleapis.com monitoring.googleapis.com
SA=hr-mitra-vm@hrmitra.iam.gserviceaccount.com
```

**The service account the VM runs as.** It holds no key: the app signs CV
download links by asking Google to sign as it (`STORAGE_SIGNER=iam`), which
needs the Token Creator role on itself.

```bash
gcloud iam service-accounts create hr-mitra-vm --display-name="HR Mitra VM"
gcloud iam service-accounts add-iam-policy-binding "$SA" \
    --member="serviceAccount:$SA" --role=roles/iam.serviceAccountTokenCreator
```

**The two buckets**, private, in Mumbai. Only the VM's account can use them.

```bash
for bucket in hrmitra-prod-files hrmitra-prod-backups; do
    gcloud storage buckets create "gs://$bucket" --location=asia-south1 \
        --uniform-bucket-level-access --public-access-prevention
    gcloud storage buckets add-iam-policy-binding "gs://$bucket" \
        --member="serviceAccount:$SA" --role=roles/storage.objectAdmin
done
echo '{"rule":[{"action":{"type":"Delete"},"condition":{"age":14}}]}' > lifecycle.json
gcloud storage buckets update gs://hrmitra-prod-backups --lifecycle-file=lifecycle.json
```

**A fixed IP address, the firewall, and the VM.**

```bash
gcloud compute addresses create hr-mitra-ip --region=asia-south1
gcloud compute firewall-rules create allow-web --network=default \
    --allow=tcp:80,tcp:443,udp:443 --target-tags=web
gcloud compute instances create hr-mitra-prod --zone=asia-south1-a \
    --machine-type=e2-small --image-family=debian-12 --image-project=debian-cloud \
    --boot-disk-size=20GB --boot-disk-type=pd-balanced \
    --service-account="$SA" --scopes=cloud-platform \
    --tags=web --address=hr-mitra-ip
gcloud compute addresses describe hr-mitra-ip --region=asia-south1 --format='value(address)'
```

The last line prints the VM's IP address. Keep it for DNS.

## 3. DNS (at your DNS provider)

Add two records, and change nothing else (the `send` and `_dmarc` records
are email's):

| Type | Name | Value |
| --- | --- | --- |
| A | `@` (the bare `hrmitra.online`) | the IP from step 2 |
| A | `www` | the same IP |

Check from any terminal until it answers with the IP (minutes, sometimes an
hour): `dig +short hrmitra.online`.

## 4. Set up the VM (once)

Connect from Cloud Shell:

```bash
gcloud compute ssh hr-mitra-prod --zone=asia-south1-a
```

Everything below runs **on the VM**.

**Swap**, so a build or a busy moment does not run the 2 GB out of memory:

```bash
sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile
sudo mkswap /swapfile && sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
```

**Docker, git and automatic security updates**, with container logs capped so
they cannot fill the disk:

```bash
sudo apt-get update && sudo apt-get install -y git unattended-upgrades
curl -fsSL https://get.docker.com | sudo sh
echo '{"log-driver":"json-file","log-opts":{"max-size":"10m","max-file":"3"}}' \
    | sudo tee /etc/docker/daemon.json
sudo systemctl restart docker
sudo usermod -aG docker "$USER"
exit
```

Connect again (`gcloud compute ssh ...` as above), so the docker group applies.

**Read access to the repository**, which is private: a deploy key that can
only read this one repo.

```bash
ssh-keygen -t ed25519 -f ~/.ssh/hr_mitra_deploy -N "" -C hr-mitra-prod
printf 'Host github.com\n  IdentityFile ~/.ssh/hr_mitra_deploy\n' >> ~/.ssh/config
cat ~/.ssh/hr_mitra_deploy.pub
```

Copy the printed line into GitHub: the repository, **Settings, Deploy keys,
Add deploy key**, title `hr-mitra-prod`, **Allow write access off**. Then:

```bash
sudo mkdir -p /opt/hr-mitra && sudo chown "$USER" /opt/hr-mitra
git clone git@github.com:TestZucky/hr_mitra.git /opt/hr-mitra
cd /opt/hr-mitra
cp .env.prod.example .env.prod && chmod 600 .env.prod
```

**The settings.** Make three random values, then paste them and your keys
into the file:

```bash
for name in POSTGRES_PASSWORD SECRET_KEY METRICS_TOKEN; do
    echo "$name=$(openssl rand -hex 32)"
done
nano .env.prod
```

Replace every `CHANGE_ME`: the three values above, `OPENAI_API_KEY`,
`RESEND_API_KEY`, `SENTRY_DSN` (`hr-mitra-api`), `VITE_SENTRY_DSN`
(`hr-mitra-web`) and `TURNSTILE_SECRET_KEY` (Cloudflare, Turnstile, the HR
Mitra widget's secret key). Everything else is already right. Save with Ctrl+O, Enter,
Ctrl+X. The deploy refuses to start while any `CHANGE_ME` is left.

## 5. Deploy

```bash
cd /opt/hr-mitra && ops/prod/deploy.sh
```

It pulls `main`, builds the images, starts the database and Redis, migrates,
starts everything, and waits until `https://hrmitra.online/api/health/ready`
answers. The first build takes several minutes on this VM. Caddy fetches the
HTTPS certificate on the first request once DNS points here.

**Every later deploy is the same one command**, after a PR is merged.

### Check it works

1. Open **https://hrmitra.online**: the landing page, with a padlock.
2. Sign up with the owner address (the one in `OWNER_EMAILS`): the code
   arrives by email.
3. Open **/admin**: the owner dashboard loads.
4. Create an opening, upload one CV, wait for the verdict, and **download the
   CV**. The download proves the IAM signer and the bucket.
5. Send Sentry a test event, and see it arrive in `hr-mitra-api`:

```bash
docker compose -f compose.prod.yaml --env-file .env.prod exec -T api python -c "
import sentry_sdk
from app.core.config import load_settings
from app.core.error_reporting import init_error_reporting
init_error_reporting(load_settings())
sentry_sdk.capture_message('HR Mitra prod: Sentry test')
sentry_sdk.flush()"
```

## 6. Backups

**Nightly at 03:00 IST**: add one line with `crontab -e`:

```
30 21 * * * /opt/hr-mitra/ops/prod/backup.sh
```

Run it once by hand now and see the dump land:

```bash
ops/prod/backup.sh && gcloud storage ls gs://hrmitra-prod-backups
journalctl -t hr-mitra-backup    # one line per run, success or FAILED
```

**Try one restore before real HRs arrive** (a backup never restored is a
hope). This restores the newest dump into a scratch database next to the real
one, counts the accounts, and removes it:

```bash
compose() { docker compose -f compose.prod.yaml --env-file .env.prod "$@"; }
latest=$(gcloud storage ls gs://hrmitra-prod-backups | sort | tail -1)
compose exec -T db createdb -U hr_mitra restore_check
gcloud storage cp "$latest" - | compose exec -T db pg_restore -U hr_mitra -d restore_check --no-owner
compose exec -T db psql -U hr_mitra -d restore_check -c 'select count(*) from hr_users'
compose exec -T db dropdb -U hr_mitra restore_check
```

### Restoring for real

Only when the database is lost or damaged. It replaces everything since the
dump.

```bash
compose stop api worker scheduler
gcloud storage cp gs://hrmitra-prod-backups/<the dump> - \
    | compose exec -T db pg_restore -U hr_mitra -d hr_mitra --clean --if-exists --no-owner
compose start api worker scheduler
```

## 7. Knowing when it is down

- **Uptime check** (console, Monitoring, Uptime checks, Create): protocol
  HTTPS, host `hrmitra.online`, path `/api/health/ready`, every 5 minutes;
  alert by email to you. Free.
- **Sentry** emails you on each new error, as set up with the projects.

## Day to day

| Task | Command (on the VM, in `/opt/hr-mitra`) |
| --- | --- |
| Deploy the latest `main` | `ops/prod/deploy.sh` |
| What is running | `docker compose -f compose.prod.yaml --env-file .env.prod ps` |
| Logs of one service | `docker compose -f compose.prod.yaml --env-file .env.prod logs --tail 100 api` |
| Change a setting | edit `.env.prod`, then `ops/prod/deploy.sh` |
| Memory and disk | `free -h`, `df -h` |
| Roll back | `git checkout <previous commit>`, then run the build, migrate and up steps of `deploy.sh` by hand; a migration is rolled back only with `alembic downgrade` |
