# Publishing a dataset

Publishing makes a frozen copy of a dataset, a **release**, readable by a whole [collaboration](../collaboration.md#collaborations) or by every user of the hub. It works like [publishing a specification](../spec-builder/publishing.md), with one difference: the dataset itself is not consumed. You keep editing it, and publish again when the next state is ready.

Sharing and publishing answer different questions. [Sharing](../collaboration.md#sharing-and-roles) gives named people or a collaboration a role on the working dataset, so they can edit it with you. Publishing gives an audience a fixed state of it to read, cite and copy, while the working dataset stays private.

## Publishing

Click **Publish**, beside **Share** under the dataset's name in the sidebar: sharing decides who may work on the dataset, publishing who may read a frozen copy of it. Only an owner of the dataset can publish it. The dialog asks for:

- **Audience** — a collaboration you are in, or **Everyone**. As for specifications, the list offers the collaborations your identity provider reported at your last sign-in; a collaboration's individual groups are not offered.
- **Curators** — the people who prepared this release, each with a name and an optional ORCID iD. The list starts with the name on your [profile](../getting-started.md#your-profile); **+ Add curator** adds a row, as many as the release needs, **↑** and **↓** set the order, and **×** removes one. For a dataset authored in the hub the curators are its creators and are cited in this order; for an imported dataset or a copy the creators come from the source and the curators are cited after them (see [Who is credited](#who-is-credited)).
- **License** — the terms under which the audience may reuse the release; fixed for an imported dataset, see [License](#license).
- **Release note** — optional free text, for example what changed since the previous release.
- **Confirmation** — the dialog states how many people the audience reaches, for example *CropXR: 14 members* or *Everyone: 230 users*, and publishing requires ticking *I have checked that this release contains no personal data its audience should not see*. Contact names and addresses are common in metadata, and a release cannot be recalled from people who have copied it. For **Everyone** the dialog also states that the release's [public record](#public-record), with its title, description, keywords, creators, curators and license, can be read by anyone without signing in.

Publishing is refused, and nothing is written, when one of the following holds; the reason appears in the dialog above **Publish**, and the dialog stays open with what you entered:

- **The dataset has no entities.** There is nothing to release.
- **Validation reports errors.** A release is a state other people read and build on, so it must validate against its specification. Fix what **Validate** reports and publish again.
- **The audience could not open the specification.** A release is only readable together with the specification it follows. A dataset on a built-in profile or on a specification published to **Everyone** can be published to any audience; a dataset on a specification published to a collaboration can be published to that collaboration only; a dataset on a draft specification cannot be published until the specification is.
- **A curator's ORCID iD is not one.** Give it as `0000-0000-0000-0000`, or leave it empty.
- **The same content is already published.** A release whose content hash equals that of a release still published from this dataset is refused, and the message names that release. To show it to a different audience, [change its audience](#changing-the-audience) instead.

## License

A release states one license: an [SPDX](https://spdx.org/licenses/) identifier such as `CC-BY-4.0` or `CC0-1.0`, or, where the terms are not an SPDX license, a link to the terms. Without one, the audience has no stated right to reuse what they read.

| Dataset | License of a release |
|---|---|
| Imported from a public repository, with a license attached at import | That license, fixed |
| A copy of a release | The license of the release it was copied from, fixed |
| Imported from a repository whose importer attached none | Chosen by the publisher, starting from `CC-BY-4.0` |
| Any other dataset whose data names a license in a field of its profile | That license, which the publisher can change |
| Any other dataset | Chosen by the publisher, starting from `CC-BY-4.0` |


## Imported datasets

A dataset records where it came from when it is created, and the dataset overview shows it. An empty dataset later filled from a repository or from its profile's worked example takes that origin, because the fill replaces the whole dataset; importing a file into a dataset that already has an origin adds entities and leaves the origin as it was.

| Origin | Recorded |
|---|---|
| A public repository | The repository, the identifier, a link to the record, the license, the creators the record credits, and when it was retrieved |
| A file | The file name |
| A profile's worked example | The profile and version |
| A copied release | The dataset name, release number, content hash, license and creators of the release |
| Created empty in the web interface | Nothing further |
| Created through the REST API or by an agent | Nothing further: the client does not say where its data came from, so a dataset pushed from a local metaseed installation does not carry the origin of a local import |

Datasets created before origins were recorded show no origin and publish as **Any other dataset** above.

### The license attached at import

Data in a public repository is already published under that repository's terms, so an import attaches them automatically; nobody chooses a license for it. Each repository's importer decides which:

1. **The license the record names**, where the repository records one per dataset.
2. Otherwise **the repository's own terms**, which the importer declares once for every record it imports. ENA, for example, attaches no license per record: its data is distributed under the [INSDC policy](https://www.insdc.org/policy/), and an ENA import attaches a link to that policy.
3. Otherwise **none**. An importer that reads from servers anyone can run, such as a BrAPI server, has no terms to declare; a dataset imported through it without a license in its records publishes as one whose importer attached none.

The license is shown in the dataset overview from the moment of import, and is not editable there, because it states what the source granted, not what the hub dataset's owners decide.

### The creators recorded at import

The people or organisations a record credits with the data are its creators, and the import records them with the license, in the record's order:

| Repository | Creators |
|---|---|
| ENA | The study's submitting centre, an organisation: ENA records name no people |
| PRIDE | The project's submitters, then its lab heads |
| MetaboLights | The study's people |
| BrAPI | The contacts of every imported study |

The dataset overview shows them beside the license.

### Releasing an imported dataset

A release of a dataset imported from a public repository:

- names the source record on the release page and in its citation, as *Derived from ENA PRJEB1234*, linking the record;
- carries the license attached at import, which the publisher cannot change;
- is cited by the creators recorded at import, which the publisher cannot change either, and credits the curators separately as *Curated by*. A record that names no creators is cited by its repository, as *ENA*.

## Who is credited

A release records two lists of people:

| | Dataset authored in the hub | Imported dataset, or a copy of a release |
|---|---|---|
| **Creators**, who are cited | The curators | The source's creators: those recorded at import, or those of the release copied |
| **Curators**, who prepared the release | The curators the publisher names | The curators the publisher names, cited as *Curated by* |

Nobody becomes an author of someone else's data by importing, copying or publishing it.

## What a release records

| Field | Meaning |
|---|---|
| Release number | 1, 2, 3, … in order of publication within the dataset. A number is never reused, also when a release is unpublished. |
| Content hash | A `sha256:` digest of the release's data; see [Content hash](#content-hash). The number orders releases; the hash identifies the content. The first twelve digits appear on the release. |
| Dataset version | The version of the working dataset the release was taken from, for example `v12` (see [Versions and history](versions.md)). |
| Specification | The name, version and content hash of the specification the release validated against. The release keeps a copy of it, so it opens and reads the same way after that specification changes or is withdrawn. |
| Origin | Where the dataset came from; see [Imported datasets](#imported-datasets). |
| Audience | A collaboration, or **Everyone**. |
| Creators | Who is cited; see [Who is credited](#who-is-credited). |
| Curators | Who prepared the release. |
| License | See [License](#license). |
| Author | Whoever published it. |
| Account owner | The person whose account the dataset lives in. |
| Release note | What the publisher wrote, if anything. |
| Published | The date and time of publication. |

A release cannot be edited. Later edits to the working dataset do not reach it.

### Content hash

The hash is the SHA-256 digest of the release's entities serialized as canonical JSON: object keys sorted, no insignificant whitespace, UTF-8, with the identifiers and labels the hub assigns to entities internally left out; field values, dates entered in fields included, are content and are hashed. Two releases holding the same entities with the same field values therefore have the same hash, whenever and by whomever they were published. The hash covers the data only; the specification has its own [content hash](../spec-builder/publishing.md#content-hash).

## Who can see it

| Audience | Who sees it |
|---|---|
| **A collaboration** | Every member of that SRAM collaboration |
| **Everyone** | Every user signed in to this hub; anyone can read its [public record](#public-record) |

**Everyone** means signed-in users of the hub for the data: a release's entities, exports and comments have no anonymous access. What reaches the public internet is the description of a release published to **Everyone**, its public record. Members of the audience see the release under **Published Datasets** on the Datasets page. A release published to a collaboration is not visible at all to anyone outside it. As for specifications, the audience is read from the membership recorded at each person's last sign-in, so someone who has left a collaboration loses sight of its releases without anyone acting.

## Public record

A release published to **Everyone** has a public record: a description of the release that anyone can read without signing in, in the [DCAT](https://www.w3.org/TR/vocab-dcat-3/) vocabulary that data catalogues and FAIR assessment tools read. It lets the release be found outside the hub; the data itself stays behind the sign-in. A release published to a collaboration has no public record and is not mentioned anywhere public: to someone who is not signed in, its link answers like any page that needs signing in.

### What the record holds

| Property | Value |
|---|---|
| Identifier and landing page (`dct:identifier`, `dcat:landingPage`) | The release link, the one the citation ends with |
| Title (`dct:title`) | The dataset name and release number, as in the citation |
| Description, keywords, themes | The values of the fields the specification marks with the DCAT property `dct:description`, `dcat:keyword` and `dcat:theme` (see [DCAT property](../spec-builder/index.md#dcat-property)); absent when no field is marked |
| Version (`dcat:version`) | *Release 3* |
| Creators and curators (`dct:creator`, `dct:contributor`) | As on the release, in citation order: names and ORCID iDs |
| License (`dct:license`) | The release's license |
| Access rights (`dct:accessRights`) | Restricted: the data is available to signed-in users of the hub |
| Issued (`dct:issued`) | The date of publication |
| Modified (`dct:modified`) | The last change to the record: publication, a change of audience or unpublishing |
| Previous version (`dcat:previousVersion`) | The link of the previous release of the dataset that is still published to **Everyone** |
| Source (`dct:source`) | For an imported dataset, the record it was imported from; for a copy, the release it was copied from |
| Publisher and contact point (`dct:publisher`, `dcat:contactPoint`) | The organisation that runs the hub, as its administrator configured it (see [Administration](../administration.md#public-records)) |
| Status (`adms:status`) | *Withdrawn* once the release is unpublished |

The record holds nothing else: no entities and no other field values, no exports, no comments, and no e-mail address of a person. A contact field in the data does not become the record's contact point; the hub's operator is the contact.

### Reading the record

The record is read at the release link, so the link in a citation leads to it:

- **In a browser, not signed in**, the link shows the record as a page: the citation with **Copy**, the description, creators, curators, license, release number, content hash and publication date, and **Sign in to see the data**. Signed in, the same link shows the full release page.
- **As data**, the link answers content negotiation: a request with `Accept: text/turtle` returns the record in Turtle, and `Accept: application/ld+json` in JSON-LD, signed in or not. Both pages also embed the record as JSON-LD.
- **Signposting**: every response for the link carries `Link` headers naming the record in both serializations (`rel="describedby"`), the license (`rel="license"`) and the link itself (`rel="cite-as"`), which FAIR assessment tools follow.
- **As files**, with the exports in the release page's sidebar: **DCAT record (Turtle)** and **DCAT record (JSON-LD)**, each a single file, readable without signing in like the record itself.

After the release is unpublished, its link still returns the record, now with status *withdrawn*, and the page shows the date and the reason, so a catalogue that harvested it can update its entry.

### The catalogue

The hub lists the public records in a DCAT catalogue (`dcat:Catalog`), which catalogue software such as CKAN reads to harvest them all. **Catalogue** at the foot of every page and under **Published Datasets** opens it. It is readable without signing in, in Turtle by default and in JSON-LD on request (`Accept: application/ld+json`), and holds the record of every release published to **Everyone** and not unpublished, each release as its own `dcat:Dataset`.

The catalogue is served in pages of 100 records, so its size does not grow with the number of releases. Each page states the total number of records and links to the first page and to the next one, in the [Hydra](https://www.hydra-cg.com/spec/latest/core/) paging terms DCAT harvesters follow (`hydra:PartialCollectionView` with `hydra:totalItems`, `hydra:first` and `hydra:next`); the last page has no next link. Records are in order of publication, oldest first, and each next link continues after the last record of its page rather than counting an offset, so a harvester walking the pages neither skips nor repeats a record when releases are published or unpublished meanwhile.

Each record carries its last change as `dct:modified`, so a harvester can skip records it already holds. A release leaves the catalogue when it is unpublished or narrowed to a collaboration, and a harvester removes it from its own copy at its next full harvest; until then, the release link answers with the record and status *withdrawn*, or, after narrowing, like any page that needs signing in. A release enters the catalogue when it is published or widened to **Everyone**.

A release cannot change, so the part of its record taken from its data (title, description, keywords, themes, creators, curators, license, source) is computed once, when it is published, and kept with the release. A catalogue page reads those stored records and does not open any release's data.

## Finding releases

The **Published Datasets** section below the dataset list on the **Datasets** page lists every release you can see, one entry per dataset showing its latest release; expanding an entry lists the earlier ones. Each release shows its number, date, creators, profile and version, license, and an audience badge, with **View** and **Copy**.

Publishing, changing the audience and unpublishing are recorded as events in the working dataset's [timeline](versions.md#events), each linking to the release.

## Viewing a release

**View** opens the release read-only. The page shows:

- everything listed in [What a release records](#what-a-release-records);
- a **citation** with a **Copy** button, in the form *Creators (year). Dataset name, release 3 (sha256:4f1c2a9e07b3). Metaseed Hub.*; for an imported dataset or a copy, *Derived from …* and *Curated by …* follow the hash; the release page's own link completes it, and **Copy link** copies that link, which stays the same for as long as the release exists;
- a notice when a newer release of the same dataset is visible to you, linking to it;
- **Changes since release 2**: the entities and fields added, removed or changed relative to the previous release that is still published, in the same form as a [version diff](versions.md#comparing-versions); the first release shows none;
- its entities, each entity's fields, and the [Graph view](graph.md);
- **Export** in YAML and the other formats the dataset's profile offers (see [Exporting](import-export.md#exporting)), and **Canonical JSON**: the exact bytes the content hash is computed over, so anyone holding the file can check it against the hash with `sha256sum`. A release published to **Everyone** also offers its [public record](#public-record) as files.

An export of a release names the release: the YAML file begins with a comment block giving the dataset name, release number, content hash, license and release link, and the Excel workbook carries the same on a first sheet named *Release*, which a file import skips like the *Instructions* sheet. Formats a repository defines, such as ENA XML or MetaboLights ISA-Tab, are exported exactly as the format prescribes, without these additions.

A release has a **Comments** tab that works like a dataset's (see [Comments](../collaboration.md#comments)). Comments belong to one release: the next release starts with none, and copying a release does not carry them over.

The page is laid out like a dataset's, read-only. The sidebar holds the release's name, number, date, profile and audience, **Copy to my datasets** and the exports; its author and the owners of its dataset find [Change audience](#changing-the-audience) and [Unpublish](#unpublishing) under **Manage this release**, collapsed at the foot of the sidebar where a dataset keeps **Delete**, so the controls that change the release for everyone stay out of the way of reading it. The main pane has the tabs **Release** (the citation and the record), **Entities**, **Changes** when there are any, and **Comments**.

## Copying a release

**Copy** creates a new dataset in your account from the release. You name it, as when creating any dataset, and the [name rules](index.md#creating-a-dataset) apply. The copy is bound to the specification the release follows, is yours to edit, and is not linked to the original afterwards: neither later releases nor an unpublish reach it. Its origin is the release, including the release's license, which the copy keeps: reuse does not change the terms the data was given under. A release published from the copy carries that license and names the original release as its source, as an import names its record.

## Changing the audience

A release shows **Change audience** to its author and to the owners of its dataset. Widening (from a collaboration to **Everyone**) and narrowing (from **Everyone** to a collaboration) are both allowed, within the same specification rule as publishing, and widening asks for the personal-data confirmation again. Widening to **Everyone** gives the release a [public record](#public-record); narrowing removes it and takes the release out of the catalogue, though a catalogue that harvested the record before keeps its copy until it harvests again. Narrowing does not retract anything already copied: someone who copied the release while they could see it keeps their copy. Treat the audience as who may find the release from now on, not as a secret.

## Unpublishing

**Unpublish** withdraws a release. Its author and the owners of its dataset can unpublish it, and must give a reason, which is shown to the audience.

Unpublishing:

- Removes the release from **Published Datasets** and removes its data, exports and comments for everyone.
- Keeps its link working for the audience it had: the page then shows that the release was withdrawn, when, by whom and why, together with its citation, so a reference to it does not end in an error.
- Leaves the working dataset as it is; it was never changed by publishing.
- Leaves copies made from the release as they are.
- Does not delete the release permanently, so an administrator can still account for what was published and when it was withdrawn.

Content identical to a withdrawn release can be published again; it gets the next release number.

## Deleting a dataset that has releases

A dataset with a release still published cannot be deleted. **Delete** says so and names the releases; unpublish them first. Deleting through the REST API or the MCP tools is refused the same way. A release without its working dataset would have nobody left who may withdraw it.

## Notifications

Publishing a release to a collaboration notifies its members, and a comment on a release notifies its author, as described in [Notifications](../collaboration.md#notifications). Publishing to **Everyone** produces no notification.

## Interfaces

Publishing, viewing, copying and unpublishing a release are available in the web interface only. The REST API and the MCP tools do not list or return releases. The [public record](#public-record) and the catalogue are read without signing in, by browsers and by harvesters.
