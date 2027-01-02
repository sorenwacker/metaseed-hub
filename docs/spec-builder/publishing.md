# Publishing and sharing

## Importing and exporting YAML

A specification can be exchanged as a YAML file, in metaseed's own format or as a LinkML schema.

- **Import** — on the Specs page or the **New Specification** screen, use **Import YAML** to create a draft from a file. Either format is read; a LinkML schema exported from metaseed or the hub comes back as the same specification. A LinkML schema written elsewhere, such as MIxS, cannot be imported yet. A file the installed metaseed refuses creates no draft; the page names each problem by entity and field, as metaseed's Spec Builder and Repair page do, for example *Agent.roles: a pattern applies to each item of a list of strings, but this list holds no item type*. The REST API's push and the MCP `spec_import_yaml` tool refuse such a file in the same words.
- **Export** — in the draft editor, click **Export** to download the specification as YAML, **LinkML** to download it as a LinkML schema for LinkML's own tools (`gen-shacl`, `gen-json-schema`), or **Preview** to view the YAML without downloading. The REST API and the MCP `spec_import_yaml` tool also accept either format.

## Publishing a draft

When a draft is ready, click **Publish** in the editor. Publishing creates an immutable **published specification**. Published specifications appear under **Published Specifications** on the Specs page and can be selected as the profile for new datasets.

A published specification cannot be edited in place — this keeps datasets that reference it stable.

Publishing consumes the draft: the draft is removed and the published specification takes its place. Use **Unpublish** to withdraw it and get the draft back.

### Who can see it

A specification has one of three audiences, and publishing is where you choose between the last two.

| Audience | Who sees it |
|---|---|
| **Draft** | You, and anyone the draft is [shared](../collaboration.md#sharing-and-roles) with |
| **A collaboration** | Every member of that [SRAM collaboration](../collaboration.md#collaborations) |
| **Everyone** | Every user of this hub |

**Publish** asks which. The list offers the collaborations your identity provider reported at your last sign-in, plus **Everyone**. A collaboration's individual groups are not offered: sharing reaches a group, because a grant is about who may touch one thing, but a release belongs to the collaboration. Publishing to a collaboration is the middle ground a working group needs: the specification is immutable and version-gated like any release, and datasets can be built on it, but it is not announced to the whole hub.

Members of the collaboration see it under **Published Specifications**, can select it as the profile for their datasets, and can fork it into a draft of their own. Everyone else does not see it at all: it is absent from the specifications list, from the profile picker, from the explorer and from the REST and agent interfaces, exactly as if it did not exist.

The audience is read from the membership recorded at each person's last sign-in, and a record older than the configured limit is not trusted, so someone who has left the collaboration loses sight of it without anyone acting. See [Your collaborations](../collaboration.md#your-collaborations).

### Widening or narrowing the audience

A published specification shows **Change audience** to its owner. Moving from a collaboration to **Everyone** widens it; moving the other way narrows it, and a dataset already built on it by someone outside the new audience keeps working, because a dataset records the specification it was built on rather than asking each time who may see it.

Narrowing does not retract anything already copied: someone who forked the specification while they could see it keeps their fork. Treat the audience as who may find it from now on, not as a secret.

## The version bump gate

A profile version is `MAJOR.MINOR` or `MAJOR.MINOR.PATCH`, for example `1.2` or `1.2.1`. MAJOR means a dataset that validated under the previous version may fail under the new one; MINOR means every dataset valid under the previous version stays valid; PATCH means only descriptions, display names, labels or examples changed. `1.2` and `1.2.0` are the same version, so publishing one when the other is already published from your account is refused. Which changes are breaking is defined by metaseed — see [Profile versioning](https://sorenwacker.github.io/metaseed/api/schema-specs/#profile-versioning).

Publishing is the release event, so this is where the hub checks that the version you declared matches what actually changed. The gate is per account, whatever the audience: a name and version already published from your account is never replaced, whether it went to a collaboration or to everyone. When a draft's profile name matches a specification already published in the same account, the hub compares the draft against the **latest published version** of that name and works out the bump the content requires:

- **A sufficient bump is published unchanged.** Declaring 2.0 for a breaking change, 1.2 for a compatible one, or 1.1.1 for a change to wording only, publishes normally. Declaring a larger bump than required is allowed — a MAJOR bump for a purely compatible change is a judgement call, not an error.
- **An insufficient bump is refused.** Publishing stops, nothing is written, and the draft is left exactly as it was. The message lists the breaking changes it found (for example `Sample.tissue became required`) and names the version to declare instead.

A brand-new profile name has nothing to compare against, so it publishes at whatever version it declares. So does the first release after every earlier version of that name has been unpublished.

The gate only reads the version numbers and the content. It cannot tell whether the *meaning* of a field changed, so a rename that keeps the same shape still needs your judgement.

### What to do when publishing is refused

Change the draft's version to the one the message names — **Profile Settings** in the draft editor — and publish again. The alternative is to make the change non-breaking (leave the field optional, keep the removed field in place) and publish under the MINOR bump you originally declared.

## Versions the hub cannot read

A version has had to be numeric since metaseed 0.22, so a specification stored earlier may carry something else — `v1.0`, `1`, or `1.0-beta`. Opening one reports a fixable problem naming the stored value and the rule, instead of failing with a server error.

Existing rows were normalized in place when the hub upgraded: a leading `v` is stripped, a bare `1` becomes `1.0`, a pre-release or build suffix is dropped, and a third component was truncated (`1.2.3` became `1.2`), since PATCH was not yet allowed. A value with no leading number — `draft`, `latest` — is never guessed at; it is left as it is and reported when opened, so you can decide what it should have been. Fix it in **Profile Settings** and save.

## Content hash

Every published specification records a content hash: a `sha256:` digest of its canonical content. A version number says how a specification relates to its predecessor; it does not identify one. Two files can both declare `cinema 1.1` and hold different content, and the hash is what tells them apart.

The first twelve digits appear on the specification's page. Datasets record the hash of the specification they were authored against, which is what lets the hub report when the specification has since changed underneath them (see [Datasets](../datasets/index.md)).

## Viewing and forking published specifications

On a published specification you can:

- **View** — open it read-only to inspect its entities, fields, and rules.
- **Fork** — create a new editable draft from it. Forking is how you make a new version of a published specification: edit the fork, then publish it as a new release. The published specification stays in place. Forking the same specification again while you still hold the first fork at that name and version gives the new draft a suffixed name, as a second draft from a template does.

## Who a published specification belongs to

A published specification records two people, and they are not always the same:

- The **author** — whoever published it.
- The **account owner** — whose account it lives in.

They differ when a draft shared with you is published: the specification stays in the account it was shared from, and you are recorded as its author. Both names appear on the specification, each linking to an email address, so anyone can reach the author to report a problem or the owner about the account.

The Specs page lists every published specification, whoever published it. Forking one creates the copy in **your** account, not the original author's.

## Unpublishing

**Unpublish** withdraws a published specification from the tenant and returns it to you as a private draft. Use it when something was published that should have stayed private, or when a release was made by mistake.

Unpublishing:

- Removes the specification from **Published Specifications**, from the profile choices offered when creating a dataset, and from the Explorer.
- Removes it for anyone you shared it with.
- Returns the specification to you as your draft of that name and version, carrying the full specification. If you already hold a draft of that name and version, the withdrawn specification replaces its content, so you hold one draft, not a renamed copy beside it. You are taken straight to it.
- Is available to the person who published the specification and to tenant admins and owners — the same people who may edit it.

Unpublishing does not delete anything permanently: the specification is withdrawn rather than erased, so an administrator can still account for what existed and when it was withdrawn.

Datasets already created against the specification keep their own copy of it and continue to open and validate normally. What changes is that the specification can no longer be chosen for *new* datasets.

To publish again after fixing whatever was wrong, publish the draft as usual.

## Sharing a draft

Drafts and published specifications have the same **Share** button as datasets, with the same Owner / Editor / Viewer roles as datasets, so collaborators can work on a specification together. See [Collaboration](../collaboration.md#sharing-and-roles).
