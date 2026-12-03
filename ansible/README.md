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
ansible-playbook deploy.yml --ask-vault-pass
```

Run it from `ansible/`: `ansible.cfg` and the relative `known_hosts` are read from the directory Ansible starts in.

### Host keys

Ansible connects to `metaseed.ewi.tudelft.nl` by its full name, through the TU Delft bastion `linux-bastion-ex.tudelft.nl` (port 22 is closed from elsewhere), and accepts only the host keys in `ansible/known_hosts` (`StrictHostKeyChecking=yes`). The jump to the bastion uses your own ssh setup for it: your key, and the bastion's key in your `~/.ssh/known_hosts`. A server presenting another key is refused, so an impostor on the network path does not receive the secrets the playbook sends. When the server is rebuilt and its keys change, confirm the new keys with the server's administrators before replacing the file.

### Secrets

`ansible/secrets.yml` holds the database password, the OIDC client secret and the Matomo database password. It is not committed (`.gitignore`) and is encrypted with ansible-vault, so every run asks for the vault password (`--ask-vault-pass`). Keep that password in a password manager: without it the file cannot be read, and the three secrets have to be collected again. Edit the file with `ansible-vault edit secrets.yml`. `tests/test_secrets_are_encrypted.py` fails on a plaintext copy.

### uv

The role installs a pinned uv release (`uv_version` in `group_vars/all.yml`), checked against the SHA-256 the release publishes, and only where uv is absent. To move to a newer release, change `uv_version` and both `uv_sha256` values together.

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
