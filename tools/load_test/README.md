# Load test

How much HR Mitra handles on the prod VM size, measured on a throwaway copy
of it. Results of a run go in `docs/load_test_<date>.md`.

**Never against prod.** Every script refuses `hrmitra.online`.

## The tool

[k6](https://k6.io) (Grafana Labs), run from a laptop: `brew install k6`.
Each virtual user is one HR, signing in with a seeded account.

| Script | What it measures |
| --- | --- |
| `screening.js` | `HRS` accounts each open an opening and upload `CVS_PER_HR` CVs (one batch, at most 100) at the same moment, then wait for every verdict. Upload time and time until the whole pile is screened, with the real model. |
| `browse.js` | HRs going round overview, openings, one opening, its candidates and one candidate, 1 to 3 seconds per page. Online HRs step up (`STEPS`, default `25,50,100,200`): a minute to ramp, two minutes held. Latency per screen, requests per second, errors. |
| `run.sh` | Runs one of them and keeps `k6.log` and `summary.json` in `results/` (ignored by git). |
| `up.sh` | On the VM: build, migrate, start, seed accounts. |
| `watch.sh` | On the VM during a run: CPU and memory of every container and of the VM, every 5 seconds, as CSV. |

The queue's own timings (time in the queue, time to screen) come from the
`task_runs` table on the VM.

## The VM

A copy of prod in its own project, so nothing can touch prod or its data:
`compose.prod.yaml` with `compose.loadtest.yaml` on top. The only change is
`APP_ENV=dev`, which lets emails go to the log and `python -m app.load_seed`
create confirmed accounts; no code branches on `APP_ENV`. Settings are
`.env.loadtest.example`, copied to `.env.prod` **on that VM only**.

```bash
P=hrmitra-loadtest; Z=asia-south1-a
gcloud projects create $P
gcloud billing projects link $P --billing-account=<billing account>
gcloud services enable compute.googleapis.com storage.googleapis.com --project=$P
gcloud storage buckets create gs://$P-files --project=$P --location=asia-south1 \
    --uniform-bucket-level-access --public-access-prevention
gcloud compute firewall-rules create allow-web --project=$P --network=default \
    --allow=tcp:80,tcp:443,udp:443 --target-tags=web
gcloud compute instances create hr-mitra-loadtest --project=$P --zone=$Z \
    --machine-type=e2-small --image-family=debian-12 --image-project=debian-cloud \
    --boot-disk-size=20GB --boot-disk-type=pd-balanced --scopes=cloud-platform --tags=web
```

Give the VM's default compute service account `roles/storage.objectAdmin` on
the bucket, set it up as in `docs/deploy-prod.md` step 4 (swap, Docker, log
caps), copy the code (`git archive HEAD`, then `gcloud compute scp`), and fill
`.env.prod` from `.env.loadtest.example`: the domain is `<VM IP>.sslip.io`,
and the OpenAI key comes from a **separate OpenAI project with a hard budget**.
Then, on the VM:

```bash
tools/load_test/up.sh 50
```

## Running

```bash
tools/load_test/run.sh screening https://<ip>.sslip.io HRS=5 CVS_PER_HR=100
tools/load_test/run.sh browse    https://<ip>.sslip.io ACCOUNTS=5
```

Run `screening` first: `browse` reads the openings and candidates it leaves,
so point `ACCOUNTS` at the accounts that uploaded. `browse` signs each
account in once in `setup()` and its VUs share that session: forty logins to
one account at once is what the login limit refuses (10 in progress per IP).
On the VM, alongside each run: `tools/load_test/watch.sh > /tmp/stats.csv`.

To try more CVs at once, change `--max-async-tasks` for the worker in
`compose.prod.yaml` on the VM and `docker compose ... up -d worker`.

## Afterwards

Delete the whole project, which takes the VM, disk, bucket and IP with it:

```bash
gcloud projects delete hrmitra-loadtest
```
