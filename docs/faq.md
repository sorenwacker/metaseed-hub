# FAQ

Answers to questions users have asked about working with the hub. For connecting an agent, see the [MCP FAQ](mcp-faq.md).

## SEEK

**How do I get a new model of mine into SEEK?** A model reaches SEEK in three parts: ISA Templates for the sample tables, Extended Metadata Types for the fields of a Study or Assay, and the records a push creates. Only a SEEK administrator can install the first two.

1. In the [Spec Builder](spec-builder/index.md), give each entity its SEEK mapping (the *SEEK mapping* section of the entity). An entity that names an installed template writes the model version into the template title, for example `CropXR source (3.0.0)`: SEEK finds a template by its title alone, so titles without a version collide once a second version of the model is installed ([Template titles carry the version](datasets/seek.md)).
2. Publish the specification.
3. On the [SEEK page](datasets/seek.md), click **ISA templates** for a dataset of the model and pass the file to your SEEK administrator, who installs it. **Check SEEK** then shows whether every template is installed.
4. The Study and Assay types (Extended Metadata Types) must be installed on SEEK under the titles the specification names. The hub does not build their files yet; an administrator creates them in SEEK.
5. **Push to SEEK** creates the dataset's records in the chosen project.

**Can I push only some fields, for example the ones I just added to my model?** No. A push sends every record of the dataset with all its fields. A record that already exists on SEEK under the same title (Investigation, Study, Assay or sample) is reused as it is, not updated, so a field added to an existing record does not reach SEEK by pushing again. Adding fields to a model means a new model version, its templates and types installed on SEEK, and a push of the dataset on that version. Reusing a sample also does not yet compare its values with the record being pushed ([metaseed #536](https://github.com/sorenwacker/metaseed/issues/536)).

## Explorer

**How does the Explorer decide which entities and fields of two specifications are the same?** By name. Entities are matched by their name and fields by their name within the matched entity, ignoring upper and lower case. Ontology terms are not used for matching; a different ontology term on a matched entity or field shows as a difference. A matched field is compared on all its settings (type, required, allowed values and other constraints, description, ontology term); a difference in type, required or the type of items it holds is shown as a conflict, any other difference as modified. An entity named differently in the two specifications appears twice, once as removed and once as added.

## Spec Builder

**How can I add entities or fields from another specification to my draft?** The Spec Builder cannot do this yet ([#355](https://github.com/sorenwacker/metaseed-hub/issues/355)). What exists: start a new draft from a template, fork a whole published specification ([Viewing and forking published specifications](spec-builder/publishing.md)), or export both specifications as YAML, copy the entities or fields in a text editor, and import the result as a new draft ([Importing and exporting YAML](spec-builder/publishing.md)).

## Datasets

**Why do I get a text box where I expect a list of allowed values?** A field can hold its allowed values in two settings of the Spec Builder: *Allowed values* (one per line) and *Options* (comma-separated). The dataset table shows a dropdown for either, but the entity form shows one only for *Allowed values*, so a field whose values were entered under *Options* gets a text box in the form ([metaseed #535](https://github.com/sorenwacker/metaseed/issues/535)). Until that is fixed, enter the values under *Allowed values*. A field with neither setting is a free-text field by design.
