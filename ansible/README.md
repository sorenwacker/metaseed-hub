# Metaseed Hub Ansible Deployment

## How it works

```
┌─────────┐  push   ┌────────┐  CI passes  ┌─────────┐
│   Dev   │────────>│  main  │────────────>│ Release │
└─────────┘         └────────┘             └─────────┘
                                                │
                                           every 5 min
                                                v
                                           ┌─────────┐
                                           │ Server  │
                                           │ (pulls) │
                                           └─────────┘
```

1. Push to `main` → CI runs tests
2. Create release (tag `v1.0.0`) when ready
3. Server detects new release within 5 minutes
4. Auto-deploys: checkout tag → install deps → migrate → reload

## Workflow

```bash
# Development
git push origin main          # CI tests run

# Deploy to production
git tag v1.0.0
git push origin v1.0.0        # Server picks it up automatically
```

## Initial Setup

```bash
cd ansible
ansible-playbook deploy.yml
```

## Manual Deploy

Force immediate deploy on server:

```bash
ssh metaseed.ewi
sudo -u app /app/deploy.sh
```

## Users and privileges

Two accounts run the deployment. The web process, which answers requests from the internet, runs as `metaseed-hub`; the deploy, backup and container-update units run as `app`.

| Account | Runs | Docker | Writes to |
|---|---|---|---|
| `metaseed-hub` | `metaseed-hub.service` (uvicorn) | no | `/var/lib/metaseed-hub` only |
| `app` | `metaseed-deploy`, `metaseed-backup`, `metaseed-containers` | yes (`docker` group) | `/app`, `/opt/metaseed-docker`, `/var/backups/metaseed-hub` |

Membership of the `docker` group is equivalent to root on the host: a member can start a container that mounts `/`. Keeping the web process outside it means a code-execution flaw in the hub reaches what the hub's own account can reach — the database through its connection string, and `/var/lib/metaseed-hub` — and not the host, the backups, or the release checkout. `app` keeps Docker because the backup and container updates need it, and those units take no input from the internet.

`metaseed-hub` reads the release checkout in `/app` but does not own it, so it cannot change the code it runs. Its home, and so the metaseed library's data directory (`~/.local/share/metaseed`), is `/var/lib/metaseed-hub`. The unit adds systemd sandboxing: no new privileges, a read-only file system apart from that directory, no access to the Docker socket or the backup directory, and no capabilities.

`app` may run three commands as root through sudo, each with its exact arguments: `systemctl restart metaseed-hub`, `systemctl status metaseed-hub --no-pager` and `journalctl -u metaseed-hub -n 50 --no-pager`.

The playbook checks that `metaseed-hub` can import the application before it restarts the service, so a file it cannot read stops the run instead of the hub.

## Server Management

```bash
# View current version
cat /app/.deployed_version

# View logs
journalctl -u metaseed-hub -f      # App logs
journalctl -u metaseed-deploy -f   # Deploy logs

# Check timer
systemctl list-timers metaseed-deploy.timer
```
