# Getting Started

This page takes you from logging in to a first saved dataset.

## Logging in

Metaseed Hub uses OpenID Connect (OIDC) for authentication. The hosted instance authenticates through SURF SRAM; a local instance authenticates through Keycloak.

1. Open the hub. On the hosted instance this is [https://metaseed.ewi.tudelft.nl](https://metaseed.ewi.tudelft.nl); a local instance runs at `http://localhost:7001/hub/`.
2. Click **Login** in the top-right header.
3. Complete sign-in with your identity provider. Your first sign-in opens the **Welcome** page, which says where each thing lives and asks, for each collaboration you are in, whether to share your name and email with it (see [Collaborations](collaboration.md#collaborations)). Once you have a dataset or a specification, signing in opens your dataset list.

Your name and initials appear in the header. Click the avatar to open [Your Profile](#your-profile); click **Logout** to end the session. Logout ends the hub session even when the identity provider cannot be reached: the hub's own cookies are cleared either way, and the provider's session is ended too when it answers.

### When your session expires

A sign-in lasts as long as the identity provider keeps the session alive; after that the hub cannot act for you any more. The next thing you do — opening a page, following a link, editing a cell — takes you to the sign-in page instead. Signing in returns you to the page you were trying to reach, not to the dataset list.

Pages are never served from the browser's cache, so going back, or returning to a tab you left open, asks the hub again rather than redrawing what was on screen before. An expired session therefore shows the sign-in page, not a dataset list you can no longer open.

### Your profile

The profile page (avatar → **Your Profile**) shows the account information read from your OIDC token: name, email, subject ID, and any roles. The email shown under **Sharing** is the address collaborators use to share datasets with you, and they may type it in any capitalisation. See [how an email is resolved](collaboration.md#how-an-email-is-resolved). **Your collaborations** lists the SRAM collaborations and groups recorded at your last sign-in; see [Collaborations](collaboration.md#collaborations) for what the hub does with them. The API tokens you issued are listed there too; a token you revoked, or one whose expiry has passed, is not.

## Create your first dataset

1. From **Datasets**, click **+ New Dataset**.
2. On the **Standards** tab, find the standard on its card, for example MIAPPE, ISA, DiSSCo or Darwin Core. Click **Create v&lt;version&gt;** for an empty dataset, or **With Example** to start from the standard's worked example, where that version ships one. Earlier versions are under **Older versions**.
3. Type a name for the dataset and click **Create**. The dataset editor opens.

Alternatively, switch to the **Import File** tab to create a dataset from a JSON, YAML, or Excel file of a metaseed dataset. See [Importing and exporting](datasets/import-export.md).

## Add and save entities

1. In the editor, the left sidebar lists the entity types the profile allows. Click **+ &lt;Entity&gt;** (for example **+ Investigation**) to add one.
2. Fill in the required fields, marked with `*`.
3. Click **Save**. Saving records a new [version](datasets/versions.md) automatically.

Continue adding entities, then click **Validate** to check the dataset against the profile schema. See [Editing entities](datasets/entities.md) for the full editing workflow.

## Next steps

- [Create and manage datasets](datasets/index.md)
- [Share a dataset with collaborators](collaboration.md)
- [Design a custom specification](spec-builder/index.md)

!!! note "Running a local instance"
    Installing and running the hub on your own machine (`make dev`, containers, migrations) is covered in the [Developer](developer/architecture.md) section, not in this manual.
