# Administration

The admin dashboard provides aggregated usage statistics. It is available only to members of the SRAM group named by `ADMIN_ROLE`, matched exactly against the group URNs SRAM reports at sign-in; it does not appear in the navigation for other users. The development Keycloak defines such a group, `metaseed-admin`, and its `admin` user is a member.

Open it at `/hub/admin/`.

## What the dashboard shows

| Section | Contents |
|---------|----------|
| **System Overview** | Total active users and total datasets |
| **Active users (last 30 days)** | Users who signed in, and users who saved a dataset version, in the last 30 days |
| **MCP use (last 30 days)** | Users who called a tool on the MCP endpoint, tool calls per day, and tool calls per tool, in the last 30 days |
| **Users over time** | Registered users at the end of each month |
| **Specifications** | Built-in profiles, published specifications by audience, and drafts by sharing state |
| **Datasets** | Datasets by sharing state and by the kind of profile they are built on |
| **Sharing** | Shares with individuals and with collaborations, in total and per collaboration |
| **Activity (Last 30 Days)** | Daily counts of user registrations and dataset creations |
| **User Directory** | Registered users with email, display name, registration date, dataset count, specification count, shares received, last sign-in, and last MCP call |

The dashboard reports aggregated counts and directory information only; it does not expose the contents of users' datasets.

### Datasets per user

The **Datasets** column counts the datasets in that user's own account, excluding deleted ones. Every user gets a account of their own on first sign-in, and that account is what owns a dataset, so this is the count of datasets the user created rather than of datasets they can see. A dataset shared with them belongs to the account of whoever created it and is counted there.

### Specifications per user

The **Specs** column counts the published specifications that user **authored**, wherever they live. Authorship rather than account, because the two can differ: publishing a draft shared from another account puts the specification in that account while recording the publisher as its author.

Withdrawn and unpublished specifications are excluded, so the column reports what is actually published.

### Active users

The hub does not record each request, so it cannot say who used it in a period. The section reports two counts that it can measure and labels each for what it is. **Signed in** counts users whose last sign-in falls in the last 30 days; a user who has stayed signed in since an earlier sign-in is not counted. **Saved a dataset** counts the distinct users who saved at least one dataset version in the last 30 days. A user who only read content in that period appears in neither count.

### MCP use

The hub counts calls to the tools of its [MCP endpoint](mcp.md) (`/hub/mcp`). For each day it stores how many calls each tool received, and for each user the time of their last call. It stores nothing else about a call: not its arguments, the dataset or specification it touched, or its result. A call is counted once its credential is accepted, whether or not the tool then succeeds; a call with a missing or refused credential is not counted. The REST API is not counted here, although it accepts the same tokens.

| Figure | Counts |
|--------|--------|
| **Users** | Users whose last MCP call falls in the last 30 days. Every call updates the time, so this is every user who called a tool in that period. |
| **Calls per day** | Tool calls on each of the last 30 days, by the server's UTC date |
| **Calls per tool** | Tool calls per tool over the last 30 days, most called first |

Calls made before the hub version that added this count were not recorded. The **Last MCP call** column of the User Directory shows each user's last call, or *Never*.

### Users over time

For each month from the first registration to the current month, the number of users registered by the end of that month who have not been deleted. A deleted user is removed from every month, so the series describes today's users, not historical totals.

### Specifications

| Row | Counts |
|-----|--------|
| **Built-in** | Profile versions shipped with the metaseed library the hub runs. They are not stored in the hub's database. |
| **Published to everyone** | Published specifications without an audience restriction |
| **Published to a collaboration** | Published specifications visible only to the members of one collaboration or group |
| **Drafts** | Specification drafts, with subtotals for those shared with at least one individual and those granted to at least one collaboration. A draft in neither subtotal is visible only to its owner. |

Withdrawn, archived and deleted specifications are excluded.

### Datasets

Datasets are never public; each is private to its owner until shared. The section counts deleted datasets nowhere.

| Row | Counts |
|-----|--------|
| **Private** | Datasets shared with nobody |
| **Shared with individuals** | Datasets with at least one member other than an owner |
| **Shared with a collaboration** | Datasets granted to at least one collaboration |
| **On a built-in profile** | Datasets whose profile is a built-in one |
| **On a published specification** | Datasets built on a specification published on the hub |
| **On a draft** | Datasets built on a specification draft |

A dataset shared both with individuals and with a collaboration is counted in both sharing rows, so those rows do not add up to the total. The three profile rows do.

### Sharing

An **individual share** is one person holding the editor or viewer role on one dataset, specification or draft; owners are not counted. A **collaboration share** is one collaboration or group granted a role on one dataset, specification or draft. The section shows both totals and the collaboration shares per collaboration, labelled by collaboration and group. The **Shared with them** column of the user directory counts the individual shares a user holds.

### Last sign-in

The **Last sign-in** column records when the user last completed the sign-in flow, not their last request. It is written once per sign-in, so an active session that has run for days still shows the sign-in that started it, and a user who stays signed in shows an older date than their real activity.

Users who registered before this column existed show `Never` until their next sign-in. That is a gap in the record, not evidence that they have not used the hub.

## Errors

The **Errors** section lists unhandled server errors, newest first, with the time, the request that failed, the exception type and message, and the signed-in user who hit it. A per-day count above the list makes a spike visible without reading every row. The list fits the page: the time never wraps, a request path and a message wrap inside their columns, and a message longer than a few lines is folded to its first 200 characters with the rest a click away, so a database error carrying its SQL does not push the table off the screen.

These are recorded in the database rather than read from the host's journal, for two reasons: the application runs several worker processes that log separately, and the dashboard has no privilege to read the journal. A stored row also survives a restart.

Only the exception type and message are kept — never request bodies or headers — so the list does not accumulate a copy of users' data. Messages longer than 2000 characters are truncated. The user column is empty when the caller was not identified, and becomes empty if that account is later deleted; the error itself is kept.

Administrators are told of new errors through the [notification bell](collaboration.md#notifications). An error is notified when no error of the same exception type on the same path was recorded in the hour before it, so a failure that repeats produces one notification per hour rather than one per request; every occurrence is still listed here. An administrator is anyone whose collaboration membership, recorded at their last sign-in, includes the admin group, so someone who has not signed in since joining it, or whose reading has gone stale, is not notified until they sign in again. Clicking the notification opens the **Errors** tab.

Records are removed automatically 30 days after they occur. Recording never interferes with the error itself: the exception propagates unchanged, so the usual 500 response and the log line are exactly as before, and a failure to record is logged rather than raised.

## Specifications the installed metaseed refuses

A metaseed upgrade can add a rule to the specification format that a stored specification breaks, such as a pattern on a list field without an item type (refused since metaseed 0.69.0). Such a specification is not an error the hub can recover from on its own: its draft opens on a Repair page (see the Spec Builder's *A draft that no longer opens*), and datasets built on it cannot be opened until it is repaired. These pages answer normally rather than failing, so they do not reach the error list above. The section **Specifications that do not load** on the overview lists every stored draft and published specification that the running metaseed refuses, with its owner, the problems, and for a draft a link to its Repair page. Check it after every metaseed upgrade: it is the set of specifications the new rules made unusable, and their owners need to be told.

## Removing a dataset or specification

An administrator can remove a dataset or a published specification belonging to any user, for content published or created by mistake, or on request from the person who owns it.

Removal is **by identifier**, not by browsing. The dashboard reports aggregated counts and does not list other people's content, and a removal tool that showed every dataset in the deployment would undo that. An administrator acting on a report is given the identifier; paste it into the **Remove content** form on the dashboard and choose whether it names a dataset or a specification.

The identifier is the UUID in the URL of the item. For a dataset that is `/hub/datasets/<id>`; for a published specification, `/hub/spec-builder/spec/<id>`.

What removal does:

- The item is soft-deleted. It disappears from its owner's account, from the Explorer, and from the profile choices offered for new datasets, exactly as if the owner had deleted it.
- Nothing is erased. The row stays in the database with the time of removal, so an administrator can still account for what existed.
- The response names what was removed — the item's name and the email of the account that owned it — so a mistyped identifier is visible immediately rather than silently removing the wrong thing.

A removal can be undone with **Restore**, using the same identifier. This is the reason removal is a soft delete: an identifier is easy to get wrong, and an irreversible admin action on someone else's data is not. A specification cannot be restored while its owner has published the same name and version again since the removal; the response says so, and the newer publication stays.

Removing a specification does not affect datasets already created against it. Those carry their own copy and continue to open and validate; the specification simply can no longer be chosen for new datasets.

## Security warnings

Outside debug mode (`DEBUG` unset or false) the hub refuses to start, and the log names the setting, when:

- `SECRET_KEY` is the built-in development value or unset. The key encrypts the session cookie, which carries the person's identity and groups; with the published default, anyone could create a valid session for any account, an administrator's included.
- No sign-in provider is configured, so sign-in would fall back to the development Keycloak at `localhost`.
- `ADMIN_ROLE` is not a full group URN. A bare name such as `admin` matches the group of that name in every collaboration, so a member of any collaboration's `admin` group would be a hub administrator.

With `DEBUG=true`, as in development, the hub starts with these defaults, and the dashboard shows a warning banner while the development `SECRET_KEY` is in use. Generate a key with `openssl rand -base64 48`; the Ansible role generates one on the host.

## Repository integrations

The repository integrations are importing from and exporting to ENA, PRIDE, BrAPI and MetaboLights, and pushing to SEEK. Every signed-in user may use every integration. Each one is off until the user switches it on under **Integrations** on their profile page, and the user can switch it off again there. A switch is saved as soon as it is clicked, without reloading the page, so the page stays where it was. A note under the switches confirms the change and says that pages already open, including this page's header, show it after a reload. The choice is stored per user in the hub database (table `user_features`) and is deleted with the account. SRAM groups play no part: membership of a group named `ena` or `seek` neither switches an integration on nor is required for it.

An integration that is off is not shown: the repository's button on the **From a repository** tab, the import field of an empty dataset, the export button on a dataset, the **SEEK** entry in the header and everything under it. The server refuses the same requests with 403 and names the profile page, so a typed address does not get round the switch. A change takes effect on the next request. The switches do not change validation: the checks a plugin adds for its profile, such as PRIDE's submission rules, run for every dataset of that profile, so collaborators see the same report.

### Addresses the hub contacts

Two integrations take an address from the user: the SEEK instance on the **SEEK** page, and the server, trial or study address of **Import from BrAPI**. The hub's server makes those requests, from inside the hosting institution's network, so outside debug mode it contacts only public addresses over `https`:

- The scheme must be `https`. An `http` address is refused before anything is sent.
- The host name is resolved, and the request is refused if any address it resolves to is loopback (`127.0.0.0/8`, `::1`), private (`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`, `fc00::/7`), link-local (`169.254.0.0/16`, `fe80::/10`, which includes cloud metadata services), shared (`100.64.0.0/10`), multicast, reserved or unspecified.
- Redirects are not followed.
- A refused address is reported to the user as not reachable from the hub, with no detail about what is listening there.

For SEEK the check is part of the connection itself: the hub connects to the address it checked, so a name that resolves to a public address at the check and an internal one at the connection is still refused. For BrAPI the hub checks the address before the import starts; the importer then resolves the name again on its own, so that one window remains until metaseed's importers accept the hub's HTTP client (metaseed #495).

In debug mode none of this applies, so a development hub can reach a SEEK or BrAPI server on `localhost`.

## Sign-in provider

The hub signs people in through an OpenID Connect provider named by four settings: `OIDC_ISSUER` (the discovery document is read from `<issuer>/.well-known/openid-configuration`), `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET` and `OIDC_SCOPE`, plus `OIDC_USER_ID_CLAIM`, the claim that identifies a person (`sub` unless set). An account is keyed by the value of that claim, so changing the claim, or moving to a provider that sends other values in it, leaves every existing person facing a new, empty account unless the values match.

The hosted hub signs in through SRAM. SRAM is replacing its eduTEAMS proxy with SURFconext EngineBlock; the proxy stops accepting sign-ins on 270115. Behind EngineBlock the settings are:

| Setting | eduTEAMS proxy | SURFconext EngineBlock |
|---|---|---|
| `OIDC_ISSUER` | `https://proxy.sram.surf.nl` | `https://connect.surfconext.nl` |
| `OIDC_SCOPE` | `openid email profile eduperson_entitlement offline_access` | `openid`; EngineBlock releases the attributes the SRAM service is configured for, and refuses a sign-in that asks for scopes it does not know |
| `OIDC_USER_ID_CLAIM` | `sub` | `voperson_id`, the SRAM user identifier; EngineBlock's `sub` is a different value |
| `OIDC_CLIENT_SECRET` | the old secret | a new secret generated in SRAM |

Moving a deployment from one provider to the other changes the client secret as well as these settings, so the two are changed together, and the stored account keys are checked first: an account whose key does not have the form `<hex>@sram.surf.nl` needs a mapping before the switch.

SRAM application tokens are checked by SRAM's introspection endpoint, which does not change.

## Public records

The [public record](datasets/publishing.md#public-record) of a release published to **Everyone** names the organisation that runs the hub as its publisher and contact point, from three settings in the deployment environment: `PUBLISHER_NAME` (for example the institute's name), `PUBLISHER_URL` (its home page) and `CONTACT_EMAIL` (a role address that answers questions about the published records, never a person's own). The catalogue carries the same publisher. A setting left empty is left out of every record; DCAT-AP recommends both, and catalogues that check against it report their absence.

## Collaboration membership

The hub records each user's SRAM group membership at sign-in and trusts that record for `MEMBERSHIP_MAX_AGE_DAYS` (30 by default). A record older than that grants no access through a [collaboration grant](collaboration.md#collaborations) and lists nobody on **Collaborations** until the person signs in again. Lower it where membership changes often; raise it where people sign in rarely and rely on access tokens.

## SRAM application tokens

Members of the collaborations connected to the Metaseed Hub application in SRAM can create application tokens there and present them to the REST API and the MCP endpoint ([Connecting an agent](mcp.md#getting-a-token)). The hub checks each one against SRAM's introspection endpoint with a credential of its own.

To enable it: in SRAM, as application admin of the Metaseed Hub application, switch on **User token introspection** and create an introspection token; set it as `SRAM_INTROSPECTION_TOKEN` in the hub's environment. `SRAM_INTROSPECTION_URL` is the endpoint (`https://sram.surf.nl/api/tokens/introspect`; the acceptance instance for testing) and `SRAM_INTROSPECTION_CACHE_SECONDS` how long an answer is reused before SRAM is asked again (300 by default; a token SRAM has just revoked keeps working for at most that long). Without `SRAM_INTROSPECTION_TOKEN` the hub refuses SRAM tokens with a message saying they are not enabled, and hub personal access tokens are the non-interactive credential.

Each answer is handled by what SRAM says: a valid token acts as the account whose subject it names and refreshes that account's collaboration reading; `token-expired`, `token-unknown`, `user-suspended` and `token-not-connected` are refused with that reason; a SRAM that cannot be reached, answers with a server error, or asks the hub to slow down (429) is reported as *not checked* (503), never as a refusal. An introspection token SRAM no longer accepts is the administrator's problem, not the user's: it is recorded as an error on this page and the request is answered 503 with a message to that effect.

