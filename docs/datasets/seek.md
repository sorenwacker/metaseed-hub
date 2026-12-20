# Pushing to FAIRDOM-SEEK

A dataset whose profile describes an ISA structure can be pushed to a FAIRDOM-SEEK instance. The hub creates the profile's Sample Types and controlled vocabularies on the instance, then creates the dataset's records in one SEEK project.

## The SEEK page

**SEEK** in the header opens the page that holds everything described here, in the order it has to happen:

1. **Connection** shows whether your SEEK account is connected, and holds the form to connect it.
2. **Project** shows the SEEK project your pushes go to, and lets you change it.
3. **Datasets** lists every dataset you can open whose specification can be pushed, each with **ISA templates**, **Check SEEK** and **Push to SEEK**. The result of a check or a push appears in the dataset's row.

A step that is not done yet says what is missing. Until a connection is stored and working, the dataset actions that need it are disabled and say so; **ISA templates** needs no connection and is always available.

Below the list, the page states how many of your datasets cannot be pushed because their specification has no Investigation entity.

The same three actions are in the sidebar of each dataset that can be pushed, together with a **SEEK** link to this page.

## Which datasets can be pushed

The dataset sidebar shows the SEEK controls when the dataset's specification has an entity with the SEEK role `Investigation`. SEEK attaches every record to an Investigation, so a specification without that role has no structure to map onto; ENA, PRIDE and MIAPPE datasets therefore show no SEEK controls.

The hub reads the roles from the specification the dataset is bound to, wherever it is stored: a built-in profile, one of your drafts, or a published specification. A dataset created from a draft uses the draft as it is now.

## Connecting your SEEK account

The connection is set in the **Connection** step of the SEEK page. Your profile page shows its standing and links there.

1. Enter the base URL of the instance and an API key. A key is created in SEEK under your profile, **API tokens**.
2. Click **Save and check**. The hub asks the instance for your projects and records the result.
3. Choose the **Project** that pushes go to. The choice is saved when you make it.

The instance must be reachable from the hub server. When the check fails, the message names the cause: a name the server cannot resolve, nothing answering, a rejected key, an address that is not a SEEK API, or an instance that is down or busy (a server error or HTTP 429), which needs no change on your side. The key is stored encrypted and is never shown again; leaving the key field blank keeps the stored one. Records are created as the person the key belongs to, which is why each user has their own connection.

## Installing the ISA Templates

SEEK's ISA-JSON export reads an ISA Template for each Sample Type. Templates cannot be installed over the API: a SEEK administrator installs them once per specification and version.

1. Click **ISA templates** for the dataset, on the SEEK page or in the dataset sidebar. The hub builds the templates from the dataset's specification and downloads them as one JSON file.
2. A SEEK administrator uploads the file under **Server admin**, **Enable/disable features**, **Add default Templates**. The upload runs as a background job, and uploading again keeps the templates that exist.

The **Add default Templates** button appears only while *Compliance with ISA-JSON schemas* is enabled on that page, which requires *Single page*, *ISA* and *Samples*.

### Template titles carry the version

SEEK finds a template by its title: its API returns neither the template's group nor its version, and an installed template cannot be deleted. Every version of a specification is installed next to the earlier ones, so each title must name its version, or the push finds several templates of one title and stops before sending anything, naming the title and the template ids. Templates the hub generates are titled `<specification> <level> (<version>)`. A specification that names installed templates itself, as the CropXR specifications do (`seek: {template: ...}`), must write the version into each title too, for example `CropXR source (3.0.0)`. The Spec Builder warns about a template title that names the specification without its version.

The download is refused for a specification that cannot be pushed, and for one with no entities that describe samples, since there is no material chain to build templates from.

## Checking the instance

**Check SEEK** reports which of the specification's ISA Templates are installed, and names the missing ones. The templates it looks for are the ones in the file the **ISA templates** button downloads, found as the push finds them: by the title in the file, or, for a template the hub generates, by that title without the version, which is how templates installed from a download made before titles carried the version are named. A title several installed templates carry is reported with their ids, since the push refuses it rather than choose one; rename all but one in SEEK. A connection that does not answer is reported as such, with the cause. Until hub #350 the check compared titles exactly, so it called such older templates missing and a doubled title installed.

## Pushing

**Push to SEEK** first runs the same check. If a template is missing or its title is carried by several templates, nothing is sent: the panel names the missing templates and what to do, where a push used to create the Investigation and Studies and then fail on every sample table. With the templates in place, it provisions the specification on the instance and creates the dataset's records in the chosen project. Provisioning creates the specification's Sample Types and controlled vocabularies that the instance does not hold yet. A vocabulary term gets the IRI of the ontology term whose label matches it exactly, as found by the hub's configured term sources in the field's ontology; when no term matches, or the term sources do not answer, the term is created with its label only and the push goes on. A push reuses a vocabulary the instance already holds under the same title, so a vocabulary created label-only stays label-only on that instance until a SEEK administrator deletes it. Before anything is sent, the hub asks you to confirm the dataset, the project and the instance, since a push cannot be undone from the hub. The panel reports what was created, or why the push failed.

SEEK builds a Study or an Assay together with its Sample Types, which can take half a minute or more on a small instance; the hub waits up to three minutes for each request. A record SEEK already holds is found by its title and left as it is, so a push that stopped on an error is continued by pushing again: what was created stays, and the rest is added. The panel says so whenever it reports an error.

Tick **downloadable in SEEK** to give the records SEEK's *download* sharing level, which the ISA-JSON export requires. Unticked, the records stay private to your SEEK account.

The hub does not import from SEEK.
